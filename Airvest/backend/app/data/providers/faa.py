
import io
import re

import httpx
import pandas as pd

from app.data.providers.state_codes import STATE_CODES


NPIAS_URL = (
    "https://www.faa.gov/sites/faa.gov/files/airports/"
    "planning_capacity/npias/current/"
    "ARP-NPIAS-2025-2029-AppendixA.xlsx"
)


# --------------------------------------------------
# Data Cleaning
# --------------------------------------------------

def normalize_column(value: str) -> str:
    """Normalize column names for reliable matching."""
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def clean_string(value):
    """Convert a pandas value to a clean string or None."""
    if pd.isna(value):
        return None

    value = str(value).strip()

    return value if value else None


def clean_integer(value):
    """Convert numeric values, including comma-separated values, to int."""
    if pd.isna(value):
        return None

    cleaned = str(value).replace(",", "").strip()

    if not cleaned:
        return None

    return int(float(cleaned))


# --------------------------------------------------
# Column Detection
# --------------------------------------------------

def find_column(columns, *aliases):
    """Find a required column using possible column names."""

    normalized = {
        normalize_column(column): column
        for column in columns
    }

    for alias in aliases:
        key = normalize_column(alias)

        if key in normalized:
            return normalized[key]

    raise ValueError(
        f"Missing required column. Expected one of: {aliases}. "
        f"Available columns: {list(columns)}"
    )


def find_optional_column(columns, *aliases):
    """Find an optional column. Return None if not found."""

    normalized = {
        normalize_column(column): column
        for column in columns
    }

    for alias in aliases:
        key = normalize_column(alias)

        if key in normalized:
            return normalized[key]

    return None


# --------------------------------------------------
# Excel Sheet Detection
# --------------------------------------------------

def find_data_sheet(excel_file):
    """
    Locate the worksheet and header row containing the airport table.
    Avoid assuming that headers are always on the first row.
    """

    for sheet_name in excel_file.sheet_names:

        preview = pd.read_excel(
            excel_file,
            sheet_name=sheet_name,
            header=None,
            nrows=30
        )

        for row_index, row in preview.iterrows():

            values = {
                normalize_column(value)
                for value in row
                if pd.notna(value)
            }

            has_locid = "locid" in values
            has_airport = "airport" in values
            has_service_level = any(
                value.startswith("svclvl")
                for value in values
            )

            if has_locid and has_airport and has_service_level:
                return sheet_name, row_index

    raise ValueError(
        "Could not locate the airport table in FAA workbook"
    )


# --------------------------------------------------
# Airport Data Extraction
# --------------------------------------------------

def download_airports() -> list[dict]:
    """
    Download FAA NPIAS workbook and return public commercial-service
    airports (Primary and Nonprimary).

    Supported service levels:
        P  - Commercial Service Primary
        CS - Commercial Service Nonprimary
    """

    print("Downloading FAA NPIAS workbook...")

    response = httpx.get(
        NPIAS_URL,
        timeout=60,
        follow_redirects=True
    )

    response.raise_for_status()

    excel_file = pd.ExcelFile(
        io.BytesIO(response.content)
    )

    # Find airport worksheet and header row
    sheet_name, header_row = find_data_sheet(excel_file)

    print(f"Found airport table in sheet: {sheet_name}")
    print(f"Header row: {header_row}")

    df = pd.read_excel(
        excel_file,
        sheet_name=sheet_name,
        header=header_row,
        keep_default_na=False,
    )

    # --------------------------------------------------
    # Map source columns to internal fields
    # --------------------------------------------------

    columns = {
        "code": find_column(df.columns, "LocID"),
        "name": find_column(df.columns, "Airport"),
        "city": find_column(df.columns, "City"),
        "state": find_column(df.columns, "State"),
        "ownership": find_column(df.columns, "Ownership"),

        "service_level": find_column(
            df.columns,
            "Svc Lvl (FY25)",
            "Svc Lvl"
        ),

        "hub_type": find_optional_column(
            df.columns,
            "Hub (FY25)",
            "Hub"
        ),

        "role": find_optional_column(
            df.columns,
            "Role (FY25)",
            "Role"
        ),

        "enplanements": find_optional_column(
            df.columns,
            "Enplaned (CY23/FY25)",
            "Enplaned"
        ),

        "based_aircraft": find_optional_column(
            df.columns,
            "Based Aircraft (FY25)",
            "Based Aircraft"
        ),

        "development_estimate": find_optional_column(
            df.columns,
            "Development Estimate 2025-2029",
            "Development Estimate"
        ),
    }

    airports = []

    skipped_unknown_states = set()

    # --------------------------------------------------
    # Process airport rows
    # --------------------------------------------------

    for _, row in df.iterrows():

        # Airport identifier
        code = clean_string(row[columns["code"]])

        if not code:
            continue

        code = code.upper()

        if len(code) > 3:
            continue

        # Airport name
        name = clean_string(row[columns["name"]])

        if not name:
            continue

        # Ownership
        ownership = clean_string(
            row[columns["ownership"]]
        )

        if ownership:
            ownership = ownership.upper()

        # Service level
        service_level = clean_string(
            row[columns["service_level"]]
        )

        if service_level:
            service_level = service_level.upper()

        if service_level not in ("P", "CS"):
            continue

        # State / Territory
        state_name = clean_string(
            row[columns["state"]]
        )

        state_code = STATE_CODES.get(state_name)

        if not state_code:
            skipped_unknown_states.add(state_name)
            continue

        # Optional fields
        hub_type = (
            clean_string(row[columns["hub_type"]])
            if columns["hub_type"]
            else None
        )

        role = (
            clean_string(row[columns["role"]])
            if columns["role"]
            else None
        )

        enplanements = (
            clean_integer(row[columns["enplanements"]])
            if columns["enplanements"]
            else None
        )

        based_aircraft = (
            clean_integer(row[columns["based_aircraft"]])
            if columns["based_aircraft"]
            else None
        )

        development_estimate = (
            clean_integer(row[columns["development_estimate"]])
            if columns["development_estimate"]
            else None
        )

        airports.append({
            "airport_code": code,
            "name": name,
            "city": clean_string(row[columns["city"]]),
            "state_name": state_name,
            "state_code": state_code,
            "service_level": service_level,
            "hub_type": hub_type,
            "role": role,
            "enplanements": enplanements,
            "based_aircraft": based_aircraft,
            "development_estimate": development_estimate,
            "ownership": ownership,
        })

    # --------------------------------------------------
    # Remove duplicate airport identifiers
    # --------------------------------------------------

    unique_airports = {
        airport["airport_code"]: airport
        for airport in airports
    }

    result = list(unique_airports.values())

    # --------------------------------------------------
    # Report
    # --------------------------------------------------

    print("------------------------------------")
    print("FAA ingestion extraction summary")
    print("------------------------------------")
    print(f"Total rows in workbook: {len(df)}")
    print(f"Commercial airports: {len(result)}")

    if skipped_unknown_states:
        print("Unknown states/territories:")
        for state in sorted(skipped_unknown_states):
            print(f" - {state}")

    print("------------------------------------")

    return result
