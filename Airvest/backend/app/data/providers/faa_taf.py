from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import warnings

import pandas as pd


RAW_DATA_DIR = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "raw"
    / "faa"
    / "taf"
)

FORECAST_VERSION = 2025
START_YEAR = 2023
END_YEAR = 2055

DEFAULT_FILE = (
    RAW_DATA_DIR / "APO100_TAF_Final_2025.zip"
)

KEY_COLUMNS = [
    "airport_code",
    "scenario",
    "fiscal_year",
]

UNIQUE_KEY = [
    "airport_code",
    "forecast_version",
    "fiscal_year",
    "scenario",
]

COMMON_MAPPING = {
    "locid": "airport_code",
    "scenario": "scenario",
    "ayear": "fiscal_year",
}

ENPLANEMENTS_MAPPING = {
    **COMMON_MAPPING,
    "aac": "air_carrier_enplanements",
    "aat": "air_taxi_enplanements",
    "commuter": "commuter_enplanements",
    "us_flag": "us_flag_enplanements",
    "frgn_flag": "foreign_flag_enplanements",
}

OPERATIONS_MAPPING = {
    **COMMON_MAPPING,
    "itn_ac": "air_carrier_operations",
    "itn_at": "air_taxi_operations",
    "itn_ga": "general_aviation_itinerant_operations",
    "itn_mil": "military_itinerant_operations",
    "loc_ga": "general_aviation_local_operations",
    "loc_mil": "military_local_operations",
    "tot_overs": "overflights",
}


def read_taf_excel(
    archive: ZipFile,
    filename: str,
) -> pd.DataFrame:

    matches = [
        name
        for name in archive.namelist()
        if Path(name).name.lower() == filename.lower()
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Expected one {filename}, "
            f"found {len(matches)}"
        )

    with warnings.catch_warnings():

        warnings.filterwarnings(
            "ignore",
            message="Workbook contains no default style",
        )

        df = pd.read_excel(
            BytesIO(archive.read(matches[0])),
            engine="openpyxl",
            keep_default_na=False,
            dtype={"locid": str},
        )

    df.columns = df.columns.str.strip().str.lower()

    print(f"Loaded {filename}: {len(df):,} rows")

    return df


def clean_integer(
    series: pd.Series,
    nullable: bool = True,
) -> pd.Series:

    series = series.replace(
        r"^\s*$",
        pd.NA,
        regex=True,
    )

    numeric = pd.to_numeric(
        series,
        errors="raise",
    )

    if not nullable and numeric.isna().any():
        raise ValueError(
            f"Missing required values in {series.name}"
        )

    valid = numeric.dropna()

    if valid.lt(0).any():
        raise ValueError(
            f"Negative values in {series.name}"
        )

    if valid.mod(1).ne(0).any():
        raise ValueError(
            f"Fractional values in {series.name}"
        )

    return numeric.astype("Int64")


def normalize_airport_codes(
    series: pd.Series,
) -> pd.Series:

    return (
        series.astype("string")
        .str.replace("\u00a0", " ", regex=False)
        .str.replace("\u200b", "", regex=False)
        .str.replace("\ufeff", "", regex=False)
        .str.strip()
        .str.upper()
    )


def validate_records(
    df: pd.DataFrame,
) -> None:

    if df.empty:
        raise ValueError("Empty TAF dataset")

    if df[KEY_COLUMNS].isna().any().any():
        raise ValueError("Missing TAF key values")

    if df["airport_code"].eq("").any():
        raise ValueError("Empty airport codes")

    if not df["scenario"].isin([0, 1]).all():
        raise ValueError("Invalid scenario values")

    if not df["fiscal_year"].between(
        START_YEAR,
        END_YEAR,
    ).all():
        raise ValueError("Invalid fiscal years")

    invalid_historical = (
        df["scenario"].eq(0)
        & df["fiscal_year"].ge(2025)
    )

    invalid_forecast = (
        df["scenario"].eq(1)
        & df["fiscal_year"].lt(2025)
    )

    if invalid_historical.any() or invalid_forecast.any():
        raise ValueError(
            "Invalid scenario and fiscal year combination"
        )

    duplicates = df.duplicated(
        subset=KEY_COLUMNS,
        keep=False,
    )

    if duplicates.any():

        print(
            df.loc[duplicates, KEY_COLUMNS]
            .head(20)
            .to_string(index=False)
        )

        raise ValueError("Duplicate TAF keys")


def process_dataset(
    raw_df: pd.DataFrame,
    column_mapping: dict[str, str],
    airport_codes: set[str],
) -> pd.DataFrame:

    missing = set(column_mapping) - set(raw_df.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    df = (
        raw_df[list(column_mapping)]
        .rename(columns=column_mapping)
        .copy()
    )

    df["airport_code"] = normalize_airport_codes(
        df["airport_code"]
    )

    df["fiscal_year"] = clean_integer(
        df["fiscal_year"],
        nullable=False,
    )

    df["scenario"] = clean_integer(
        df["scenario"],
        nullable=False,
    )

    # Filter the required analysis period.

    df = df[
        df["fiscal_year"].between(
            START_YEAR,
            END_YEAR,
        )
    ].copy()

    # Keep only airports in the research population.

    df = df[
        df["airport_code"].isin(airport_codes)
    ].copy()

    metric_columns = [
        column
        for column in df.columns
        if column not in KEY_COLUMNS
    ]

    for column in metric_columns:

        df[column] = clean_integer(
            df[column],
            nullable=True,
        )

    validate_records(df)

    print(f"Filtered records: {len(df):,}")
    print(
        f"Matched airports: "
        f"{df['airport_code'].nunique():,}"
    )

    return df


def load_taf_dataframe(
    airport_codes: set[str],
    file_path: Path = DEFAULT_FILE,
) -> pd.DataFrame:

    if not file_path.exists():
        raise FileNotFoundError(
            f"TAF file not found: {file_path}"
        )

    if not airport_codes:
        raise ValueError("Airport population is empty")

    airport_codes = {
        code.strip().upper()
        for code in airport_codes
    }

    with ZipFile(file_path) as archive:

        print("\nProcessing TAF enplanements...")

        enplanements = process_dataset(
            read_taf_excel(
                archive,
                "Enplanements.xlsx",
            ),
            ENPLANEMENTS_MAPPING,
            airport_codes,
        )

        print("\nProcessing TAF operations...")

        operations = process_dataset(
            read_taf_excel(
                archive,
                "AirportsOperations.xlsx",
            ),
            OPERATIONS_MAPPING,
            airport_codes,
        )

    print("\nMerging TAF datasets...")

    merged = enplanements.merge(
        operations,
        on=KEY_COLUMNS,
        how="outer",
        validate="one_to_one",
        indicator=True,
    )

    print("\nMerge coverage:")

    print(
        merged["_merge"]
        .value_counts()
        .to_string()
    )

    merged = merged.drop(columns="_merge")

    merged["forecast_version"] = FORECAST_VERSION

    validate_records(merged)

    matched_airports = set(
        merged["airport_code"].unique()
    )

    unmatched_airports = (
        airport_codes - matched_airports
    )

    coverage = (
        len(matched_airports)
        / len(airport_codes)
        * 100
    )

    print("\nTAF coverage summary:")
    print(f"Research airports: {len(airport_codes):,}")
    print(f"Matched airports: {len(matched_airports):,}")
    print(f"Unmatched airports: {len(unmatched_airports):,}")
    print(f"Airport coverage: {coverage:.2f}%")
    print(f"Total records: {len(merged):,}")

    if unmatched_airports:

        print("\nUnmatched airport codes:")
        print(sorted(unmatched_airports))

    print("\nMissing values by column:")
    print(merged.isna().sum().to_string())

    return merged.sort_values(
        ["airport_code", "fiscal_year", "scenario"]
    ).reset_index(drop=True)


def load_taf_records(
    airport_codes: set[str],
    file_path: Path = DEFAULT_FILE,
) -> list[dict]:

    df = load_taf_dataframe(
        airport_codes=airport_codes,
        file_path=file_path,
    )

    # Convert pandas missing values to SQL NULL.

    df = df.astype(object).where(
        pd.notna(df),
        None,
    )

    return df.to_dict(orient="records")