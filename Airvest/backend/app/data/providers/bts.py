
from pathlib import Path
from typing import Literal
from collections.abc import Iterator
import pandas as pd


SegmentType = Literal["domestic", "international"]

CHUNK_SIZE = 10_000

RAW_DATA_DIR = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "raw"
    / "bts"
)


COLUMN_MAPPING = {
    # Reporting period
    "YEAR": "year",
    "MONTH": "month",

    # Airports
    "ORIGIN_AIRPORT_ID": "origin_airport_id",
    "DEST_AIRPORT_ID": "destination_airport_id",
    "ORIGIN": "origin_airport",
    "DEST": "destination_airport",

    # Airline
    "AIRLINE_ID": "airline_id",
    "UNIQUE_CARRIER": "carrier",
    "UNIQUE_CARRIER_ENTITY": "carrier_entity",
    "UNIQUE_CARRIER_NAME": "carrier_name",

    # Aircraft and service
    "AIRCRAFT_TYPE": "aircraft_type",
    "AIRCRAFT_CONFIG": "aircraft_config",
    "CLASS": "service_class",

    # Passenger traffic
    "PASSENGERS": "passengers",
    "SEATS": "available_seats",

    # Flight operations
    "DEPARTURES_SCHEDULED": "departures_scheduled",
    "DEPARTURES_PERFORMED": "departures_performed",
    "DISTANCE": "distance",

    # Cargo
    "PAYLOAD": "payload",
    "FREIGHT": "freight",
    "MAIL": "mail",

    # Flight duration
    "RAMP_TO_RAMP": "ramp_to_ramp",
    "AIR_TIME": "air_time",
}


REQUIRED_INTEGER_COLUMNS = [
    "year",
    "month",
    "origin_airport_id",
    "destination_airport_id",
    "airline_id",
    "aircraft_type",
    "aircraft_config",
    "passengers",
    "available_seats",
    "departures_scheduled",
    "departures_performed",
]


OPTIONAL_INTEGER_COLUMNS = [
    "payload",
    "freight",
    "mail",
    "ramp_to_ramp",
    "air_time",
]


REQUIRED_STRING_COLUMNS = [
    "origin_airport",
    "destination_airport",
    "carrier",
    "carrier_entity",
    "service_class",
]


UNIQUE_KEY = [
    "segment_type",
    "year",
    "month",
    "origin_airport_id",
    "destination_airport_id",
    "airline_id",
    "carrier_entity",
    "aircraft_type",
    "aircraft_config",
    "service_class",
]

def process_bts_chunk(
    df: pd.DataFrame,
    segment_type: SegmentType,
) -> pd.DataFrame:

    df.columns = df.columns.str.strip().str.upper()

    validate_source(df, segment_type)

    df = df[list(COLUMN_MAPPING)].rename(
        columns=COLUMN_MAPPING
    ).copy()

    df["segment_type"] = segment_type

    # Required numeric fields
    for column in REQUIRED_INTEGER_COLUMNS:
        df[column] = clean_integer(df[column])

    # Optional numeric fields
    for column in OPTIONAL_INTEGER_COLUMNS:
        df[column] = clean_integer(
            df[column],
            nullable=True,
        )

    # Distance
    df["distance"] = pd.to_numeric(
        df["distance"],
        errors="raise",
    )

    # String normalization
    for column in REQUIRED_STRING_COLUMNS:
        df[column] = df[column].str.strip().str.upper()

    df["carrier_name"] = df["carrier_name"].str.strip()

    validate_records(df)

    return df

def validate_source(
    df: pd.DataFrame,
    segment_type: SegmentType,
) -> None:

    if segment_type == "domestic":
        expected_columns = {
            "ORIGIN_STATE_ABR",
            "DEST_STATE_ABR",
        }

    elif segment_type == "international":
        expected_columns = {
            "ORIGIN_COUNTRY",
            "DEST_COUNTRY",
        }

    else:
        raise ValueError(
            f"Invalid segment type: {segment_type}"
        )

    missing = expected_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Invalid {segment_type} file. "
            f"Missing source columns: {sorted(missing)}"
        )

    missing = set(COLUMN_MAPPING) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )


def clean_integer(
    series: pd.Series,
    nullable: bool = False,
) -> pd.Series:

    numeric = pd.to_numeric(series, errors="raise")

    if not nullable and numeric.isna().any():
        raise ValueError(
            f"Missing values in column: {series.name}"
        )

    valid = numeric.dropna()

    if (valid % 1 != 0).any():
        raise ValueError(
            f"Non-integer values in column: {series.name}"
        )

    if (valid < 0).any():
        raise ValueError(
            f"Negative values in column: {series.name}"
        )

    return numeric.astype("Int64")


def validate_records(df: pd.DataFrame) -> None:

    if df.empty:
        raise ValueError("BTS file contains no records")

    # Validate reporting period
    if not df["month"].between(1, 12).all():
        raise ValueError("Invalid month values")

    if not df["year"].between(1990, 2100).all():
        raise ValueError("Invalid year values")

    # Validate required string fields
    for column in REQUIRED_STRING_COLUMNS:
        if df[column].isna().any():
            raise ValueError(
                f"Missing values in column: {column}"
            )

        if df[column].eq("").any():
            raise ValueError(
                f"Empty values in column: {column}"
            )

    # Validate service classes
    valid_classes = {"F", "G", "L", "P"}

    invalid_classes = (
        set(df["service_class"]) - valid_classes
    )

    if invalid_classes:
        raise ValueError(
            f"Unexpected service classes: {invalid_classes}"
        )

    # Validate distance
    if (df["distance"].dropna() < 0).any():
        raise ValueError("Negative distance values")

    # Validate unique records
    duplicate_mask = df.duplicated(
        subset=UNIQUE_KEY,
        keep=False,
    )

    if duplicate_mask.any():
        raise ValueError(
            f"Found {duplicate_mask.sum()} rows "
            "with duplicate unique keys"
        )


def read_bts_file(
    file_path: str | Path,
    segment_type: SegmentType,
    chunk_size: int = CHUNK_SIZE,
) -> Iterator[pd.DataFrame]:

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    print(f"Reading BTS file: {file_path.name}")
    print(f"Segment type: {segment_type}")
    print(f"Chunk size: {chunk_size:,}")

    total_records = 0

    # Track unique keys across all chunks
    seen_keys = set()

    with pd.read_csv(
        file_path,
        dtype="string",
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8-sig",
        chunksize=chunk_size,
    ) as reader:

        for chunk_number, raw_chunk in enumerate(
            reader,
            start=1,
        ):

            chunk = process_bts_chunk(
                raw_chunk,
                segment_type,
            )

            # Detect duplicates across chunks
            current_keys = set(
                chunk[UNIQUE_KEY].itertuples(
                    index=False,
                    name=None,
                )
            )

            duplicates = seen_keys.intersection(
                current_keys
            )

            if duplicates:
                raise ValueError(
                    f"Found {len(duplicates):,} duplicate "
                    f"keys across chunks in {file_path.name}"
                )

            seen_keys.update(current_keys)

            total_records += len(chunk)

            print(
                f"Validated chunk {chunk_number}: "
                f"{len(chunk):,} records"
            )

            yield chunk

    if total_records == 0:
        raise ValueError("BTS file contains no records")

    print(f"Total validated records: {total_records:,}")


def load_bts_records(
    file_path: str | Path,
    segment_type: SegmentType,
    chunk_size: int = CHUNK_SIZE,
) -> Iterator[list[dict]]:

    for chunk in read_bts_file(
        file_path=file_path,
        segment_type=segment_type,
        chunk_size=chunk_size,
    ):

        chunk = chunk.astype(object).where(
            pd.notna(chunk),
            None,
        )

        yield chunk.to_dict(orient="records")

def discover_bts_files(
    segment_type: SegmentType,
) -> list[Path]:

    if segment_type not in {
        "domestic",
        "international",
    }:
        raise ValueError(
            f"Invalid segment type: {segment_type}"
        )

    directory = RAW_DATA_DIR / segment_type

    if not directory.is_dir():
        raise FileNotFoundError(directory)

    return sorted(directory.glob("*.csv"))


if __name__ == "__main__":

    for segment_type in ["domestic", "international"]:

        files = discover_bts_files(segment_type)

        for file_path in files:

            total_records = 0
            total_passengers = 0
            total_seats = 0
            total_departures = 0

            periods = set()

            for chunk in read_bts_file(
                file_path,
                segment_type,
            ):

                total_records += len(chunk)

                total_passengers += int(
                    chunk["passengers"].sum()
                )

                total_seats += int(
                    chunk["available_seats"].sum()
                )

                total_departures += int(
                    chunk["departures_performed"].sum()
                )

                periods.update(
                    chunk[["year", "month"]].itertuples(
                        index=False,
                        name=None,
                    )
                )

            print("\nFile summary:")
            print(f"Records: {total_records:,}")
            print(f"Passengers: {total_passengers:,}")
            print(f"Seats: {total_seats:,}")
            print(f"Departures: {total_departures:,}")

            print("\nReporting periods:")

            for year, month in sorted(periods):
                print(f"{year}-{month:02d}")

            print("-" * 50)