from pathlib import Path
from collections.abc import Iterator

import pandas as pd


RAW_DATA_DIR = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "raw"
    / "bts"
    / "ontime"
)

CHUNK_SIZE = 100_000


COLUMN_MAPPING = {
    "Year": "year",
    "Quarter": "quarter",
    "Month": "month",
    "FlightDate": "flight_date",

    "OriginAirportID": "origin_airport_id",
    "Origin": "origin_airport",

    "DestAirportID": "destination_airport_id",
    "Dest": "destination_airport",

    "Flights": "flights",

    "Cancelled": "cancelled",
    "CancellationCode": "cancellation_code",

    "Diverted": "diverted",
    "DivReachedDest": "div_reached_dest",

    "WheelsOff": "wheels_off",
    "WheelsOn": "wheels_on",

    "DepDelayMinutes": "departure_delay",
    "DepDel15": "departure_delayed",

    "ArrDelayMinutes": "arrival_delay",
    "ArrDel15": "arrival_delayed",

    "TaxiOut": "taxi_out",
    "TaxiIn": "taxi_in",

    "CarrierDelay": "carrier_delay",
    "WeatherDelay": "weather_delay",
    "NASDelay": "nas_delay",
    "SecurityDelay": "security_delay",
    "LateAircraftDelay": "late_aircraft_delay",
}


REQUIRED_INTEGER_COLUMNS = [
    "year",
    "quarter",
    "month",
    "origin_airport_id",
    "destination_airport_id",
    "flights",
    "cancelled",
    "diverted",
]


OPTIONAL_INTEGER_COLUMNS = [
    "div_reached_dest",
    "departure_delay",
    "departure_delayed",
    "arrival_delay",
    "arrival_delayed",
    "taxi_out",
    "taxi_in",
    "carrier_delay",
    "weather_delay",
    "nas_delay",
    "security_delay",
    "late_aircraft_delay",
]


DELAY_CAUSE_COLUMNS = [
    "carrier_delay",
    "weather_delay",
    "nas_delay",
    "security_delay",
    "late_aircraft_delay",
]


GROUP_KEYS = [
    "airport_id",
    "airport_code",
    "year",
    "month",
]

def clean_integer(
    series: pd.Series,
    nullable: bool = False,
) -> pd.Series:

    values = pd.to_numeric(
        series,
        errors="raise",
    )

    if not nullable and values.isna().any():
        raise ValueError(
            f"Missing required values in {series.name}"
        )

    valid = values.dropna()

    if (valid % 1 != 0).any():
        raise ValueError(
            f"Non-integer values in {series.name}"
        )

    if (valid < 0).any():
        raise ValueError(
            f"Negative values in {series.name}"
        )

    return values.astype("Int64")


def clean_chunk(df: pd.DataFrame) -> pd.DataFrame:

    df = df.rename(columns=COLUMN_MAPPING).copy()

    for column in REQUIRED_INTEGER_COLUMNS:
        df[column] = clean_integer(df[column])

    for column in OPTIONAL_INTEGER_COLUMNS:
        df[column] = clean_integer(
            df[column],
            nullable=True,
        )

    string_columns = [
        "origin_airport",
        "destination_airport",
        "cancellation_code",
        "wheels_off",
        "wheels_on",
    ]

    for column in string_columns:
        df[column] = (
            df[column]
            .str.strip()
            .str.upper()
            .replace("", pd.NA)
        )

    df["flight_date"] = pd.to_datetime(
        df["flight_date"],
        format="%Y-%m-%d",
        errors="raise",
    )

    return df

def validate_records(df: pd.DataFrame) -> None:

    if df.empty:
        raise ValueError("Empty data chunk")

    if not df["year"].between(1987, 2100).all():
        raise ValueError("Invalid year")

    if not df["month"].between(1, 12).all():
        raise ValueError("Invalid month")

    expected_quarter = (df["month"] - 1) // 3 + 1

    if (df["quarter"] != expected_quarter).any():
        raise ValueError("Quarter does not match month")

    if df["flight_date"].isna().any():
        raise ValueError("Missing flight date")

    if (
        df["flight_date"].dt.year != df["year"]
    ).any():
        raise ValueError("Flight date year mismatch")

    if (
        df["flight_date"].dt.month != df["month"]
    ).any():
        raise ValueError("Flight date month mismatch")

    for column in [
        "origin_airport_id",
        "destination_airport_id",
    ]:
        if (df[column] <= 0).any():
            raise ValueError(f"Invalid airport ID: {column}")

    for column in [
        "origin_airport",
        "destination_airport",
    ]:
        if df[column].isna().any():
            raise ValueError(f"Missing airport code: {column}")

        if not df[column].str.fullmatch(
            r"[A-Z0-9]{3,4}"
        ).all():
            raise ValueError(f"Invalid airport code: {column}")

    if not (df["flights"] == 1).all():
        raise ValueError("Expected one flight per record")

    binary_columns = [
        "cancelled",
        "diverted",
        "div_reached_dest",
        "departure_delayed",
        "arrival_delayed",
    ]

    for column in binary_columns:

        valid = df[column].dropna()

        if not valid.isin([0, 1]).all():
            raise ValueError(
                f"Invalid binary indicator: {column}"
            )

    for column in ["wheels_off", "wheels_on"]:

        values = df[column].dropna()

        valid = values.str.fullmatch(
            r"(?:[01]\d|2[0-3])[0-5]\d|2400"
        )

        if not valid.all():
            raise ValueError(
                f"Invalid time format: {column}"
            )

def aggregate_departures(
    df: pd.DataFrame,
) -> pd.DataFrame:

    cancelled = df["cancelled"].eq(1)
    diverted = df["diverted"].eq(1)

    performed = df["wheels_off"].notna()

    delay = df["departure_delay"].where(performed)

    delayed = df["departure_delayed"].where(performed)

    taxi_out = df["taxi_out"].where(performed)

    cancellation_code = df["cancellation_code"]

    result = pd.DataFrame({
        "airport_id": df["origin_airport_id"],
        "airport_code": df["origin_airport"],
        "year": df["year"],
        "month": df["month"],

        "scheduled_departures": 1,
        "performed_departures": performed.astype(int),
        "cancelled_departures": cancelled.astype(int),
        "diverted_departures": diverted.astype(int),

        "delayed_departures": (
            delayed.eq(1).fillna(False).astype(int)
        ),

        "departure_delay_minutes": delay.fillna(0),

        "departure_delay_count": (
            delay.notna().astype(int)
        ),

        "departure_delay_indicator_count": (
            delayed.notna().astype(int)
        ),

        "taxi_out_minutes": taxi_out.fillna(0),

        "taxi_out_count": (
            taxi_out.notna().astype(int)
        ),
    })

    cancellation_types = {
        "A": "carrier_cancellations",
        "B": "weather_cancellations",
        "C": "nas_cancellations",
        "D": "security_cancellations",
    }

    for code, column in cancellation_types.items():

        result[column] = (
            cancelled
            & cancellation_code.eq(code).fillna(False)
        ).astype(int)

    result["unknown_cancellations"] = (
        cancelled
        & ~cancellation_code.isin(
            cancellation_types.keys()
        )
    ).astype(int)

    return (
        result
        .groupby(GROUP_KEYS, as_index=False)
        .sum()
    )

def aggregate_arrivals(
    df: pd.DataFrame,
) -> pd.DataFrame:

    cancelled = df["cancelled"].eq(1)
    diverted = df["diverted"].eq(1)

    reached_destination = (
        diverted
        & df["div_reached_dest"].eq(1).fillna(False)
    )

    not_reached_destination = (
        diverted
        & df["div_reached_dest"].eq(0).fillna(False)
    )

    unknown_destination = (
        diverted
        & df["div_reached_dest"].isna()
    )

    regular_arrival = (
        ~cancelled
        & ~diverted
        & df["wheels_on"].notna()
    )

    performed = (
        regular_arrival | reached_destination
    )

    delay = df["arrival_delay"].where(
        regular_arrival
    )

    delayed = df["arrival_delayed"].where(
        regular_arrival
    )

    taxi_in = df["taxi_in"].where(
        regular_arrival
    )

    delay_causes = df[DELAY_CAUSE_COLUMNS].where(
        regular_arrival,
        axis=0,
    )

    # Include only complete delay-cause reports.
    complete_causes = (
        delay_causes.notna().all(axis=1)
    )

    result = pd.DataFrame({
        "airport_id": df["destination_airport_id"],
        "airport_code": df["destination_airport"],
        "year": df["year"],
        "month": df["month"],

        "scheduled_arrivals": 1,
        "performed_arrivals": performed.astype(int),
        "cancelled_arrivals": cancelled.astype(int),
        "diverted_arrivals": diverted.astype(int),

        "diverted_arrivals_reached_destination": (
            reached_destination.astype(int)
        ),

        "diverted_arrivals_not_reached_destination": (
            not_reached_destination.astype(int)
        ),

        "diverted_arrivals_unknown_destination": (
            unknown_destination.astype(int)
        ),

        "delayed_arrivals": (
            delayed.eq(1).fillna(False).astype(int)
        ),

        "arrival_delay_minutes": delay.fillna(0),

        "arrival_delay_count": (
            delay.notna().astype(int)
        ),

        "arrival_delay_indicator_count": (
            delayed.notna().astype(int)
        ),

        "taxi_in_minutes": taxi_in.fillna(0),

        "taxi_in_count": (
            taxi_in.notna().astype(int)
        ),

        "delay_cause_count": (
            complete_causes.astype(int)
        ),
    })

    for column in DELAY_CAUSE_COLUMNS:

        result[f"{column}_minutes"] = (
            delay_causes[column]
            .where(complete_causes)
            .fillna(0)
        )

    return (
        result
        .groupby(GROUP_KEYS, as_index=False)
        .sum()
    )

def process_ontime_chunk(
    raw_chunk: pd.DataFrame,
) -> pd.DataFrame:

    df = clean_chunk(raw_chunk)

    validate_records(df)

    departures = aggregate_departures(df)

    arrivals = aggregate_arrivals(df)

    combined = departures.merge(
        arrivals,
        on=GROUP_KEYS,
        how="outer",
        validate="one_to_one",
    )

    metric_columns = [
        column
        for column in combined.columns
        if column not in GROUP_KEYS
    ]

    combined[metric_columns] = (
        combined[metric_columns]
        .fillna(0)
        .astype("int64")
    )

    return combined

def read_ontime_file(
    file_path: str | Path,
    chunk_size: int = CHUNK_SIZE,
) -> Iterator[pd.DataFrame]:

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    if chunk_size <= 0:
        raise ValueError("Invalid chunk size")

    expected_year, expected_month = map(
        int,
        file_path.stem.split("_"),
    )

    print(f"Reading On-Time file: {file_path.name}")
    print(f"Chunk size: {chunk_size:,}")

    total_records = 0

    with pd.read_csv(
        file_path,
        usecols=list(COLUMN_MAPPING),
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

            aggregated = process_ontime_chunk(
                raw_chunk
            )

            if not aggregated["year"].eq(
                expected_year
            ).all():
                raise ValueError("File year mismatch")

            if not aggregated["month"].eq(
                expected_month
            ).all():
                raise ValueError("File month mismatch")

            total_records += len(raw_chunk)

            print(
                f"Chunk {chunk_number}: "
                f"{len(raw_chunk):,} flights | "
                f"{len(aggregated):,} airport records"
            )

            yield aggregated

    if total_records == 0:
        raise ValueError("Empty On-Time file")

    print(f"Total flights processed: {total_records:,}")

def aggregate_ontime_file(
    file_path: str | Path,
    chunk_size: int = CHUNK_SIZE,
) -> pd.DataFrame:

    chunks = list(
        read_ontime_file(
            file_path=file_path,
            chunk_size=chunk_size,
        )
    )

    combined = pd.concat(
        chunks,
        ignore_index=True,
    )

    monthly = (
        combined
        .groupby(GROUP_KEYS, as_index=False)
        .sum()
    )

    validate_aggregation(monthly)

    return monthly

def validate_aggregation(
    df: pd.DataFrame,
) -> None:

    if df.empty:
        raise ValueError("Empty monthly aggregation")

    unique_key = [
        "airport_id",
        "year",
        "month",
    ]

    if df.duplicated(unique_key).any():
        raise ValueError(
            "Duplicate airport-period keys. "
            "Check airport code consistency."
        )

    metric_columns = [
        column
        for column in df.columns
        if column not in GROUP_KEYS
    ]

    if df[metric_columns].isna().any().any():
        raise ValueError("Missing aggregated metrics")

    if (df[metric_columns] < 0).any().any():
        raise ValueError("Negative aggregated metrics")

    paired_metrics = [
        ("scheduled_departures", "scheduled_arrivals"),
        ("cancelled_departures", "cancelled_arrivals"),
        ("diverted_departures", "diverted_arrivals"),
    ]

    for departure, arrival in paired_metrics:

        if df[departure].sum() != df[arrival].sum():
            raise ValueError(
                f"Aggregation mismatch: "
                f"{departure} vs {arrival}"
            )

    count_limits = [
        ("performed_departures", "scheduled_departures"),
        ("performed_arrivals", "scheduled_arrivals"),
        ("cancelled_departures", "scheduled_departures"),
        ("cancelled_arrivals", "scheduled_arrivals"),
        ("diverted_departures", "scheduled_departures"),
        ("diverted_arrivals", "scheduled_arrivals"),
        ("delayed_departures", "departure_delay_indicator_count"),
        ("delayed_arrivals", "arrival_delay_indicator_count"),
        ("departure_delay_count", "performed_departures"),
        ("arrival_delay_count", "performed_arrivals"),
        ("departure_delay_indicator_count", "performed_departures"),
        ("arrival_delay_indicator_count", "performed_arrivals"),
        ("taxi_out_count", "performed_departures"),
        ("taxi_in_count", "performed_arrivals"),
        ("delay_cause_count", "performed_arrivals"),
    ]

    for numerator, denominator in count_limits:

        if (df[numerator] > df[denominator]).any():
            raise ValueError(
                f"{numerator} exceeds {denominator}"
            )

    diversion_total = (
        df["diverted_arrivals_reached_destination"]
        + df["diverted_arrivals_not_reached_destination"]
        + df["diverted_arrivals_unknown_destination"]
    )

    if (
        diversion_total != df["diverted_arrivals"]
    ).any():
        raise ValueError("Diversion count mismatch")

    cancellation_total = (
        df["carrier_cancellations"]
        + df["weather_cancellations"]
        + df["nas_cancellations"]
        + df["security_cancellations"]
        + df["unknown_cancellations"]
    )

    if (
        cancellation_total != df["cancelled_departures"]
    ).any():
        raise ValueError("Cancellation count mismatch")

def discover_ontime_files() -> list[Path]:

    if not RAW_DATA_DIR.is_dir():
        raise FileNotFoundError(RAW_DATA_DIR)

    files = sorted(
        RAW_DATA_DIR.glob("*.csv")
    )

    if not files:
        raise FileNotFoundError(
            "No On-Time CSV files found"
        )

    return files


def load_ontime_records(
    file_path: str | Path,
    chunk_size: int = CHUNK_SIZE,
) -> list[dict]:

    monthly = aggregate_ontime_file(
        file_path=file_path,
        chunk_size=chunk_size,
    )

    return monthly.to_dict(orient="records")

def print_summary(df: pd.DataFrame) -> None:

    print("\n" + "=" * 60)
    print("BTS ON-TIME PERFORMANCE SUMMARY")
    print("=" * 60)

    print(f"Airport records: {len(df):,}")

    print(
        f"Unique airports: "
        f"{df['airport_id'].nunique():,}"
    )

    metrics = [
        "scheduled_departures",
        "performed_departures",
        "cancelled_departures",
        "diverted_departures",
        "scheduled_arrivals",
        "performed_arrivals",
        "cancelled_arrivals",
        "diverted_arrivals",
        "diverted_arrivals_reached_destination",
        "diverted_arrivals_not_reached_destination",
        "diverted_arrivals_unknown_destination",
        "delayed_departures",
        "delayed_arrivals",
        "departure_delay_count",
        "arrival_delay_count",
        "departure_delay_indicator_count",
        "arrival_delay_indicator_count",
        "taxi_out_count",
        "taxi_in_count",
        "delay_cause_count",
    ]

    for metric in metrics:
        print(f"{metric}: {df[metric].sum():,}")

    ratios = {
        "Departure delay rate": (
            "delayed_departures",
            "departure_delay_indicator_count",
            100,
        ),
        "Arrival delay rate": (
            "delayed_arrivals",
            "arrival_delay_indicator_count",
            100,
        ),
        "Cancellation rate": (
            "cancelled_departures",
            "scheduled_departures",
            100,
        ),
        "Diversion rate": (
            "diverted_departures",
            "performed_departures",
            100,
        ),
        "Average departure delay": (
            "departure_delay_minutes",
            "departure_delay_count",
            1,
        ),
        "Average arrival delay": (
            "arrival_delay_minutes",
            "arrival_delay_count",
            1,
        ),
        "Average taxi-out": (
            "taxi_out_minutes",
            "taxi_out_count",
            1,
        ),
        "Average taxi-in": (
            "taxi_in_minutes",
            "taxi_in_count",
            1,
        ),
    }

    print("\nCalculated KPIs:")

    for name, (numerator, denominator, scale) in ratios.items():

        total = df[denominator].sum()

        if total == 0:
            print(f"{name}: N/A")
            continue

        value = df[numerator].sum() / total * scale

        unit = "%" if scale == 100 else " min"

        print(f"{name}: {value:.2f}{unit}")

    print("\nSelected airports:")

    selected = df[
        df["airport_code"].isin([
            "LAX",
            "SNA",
            "SFO",
            "ANC",
            "ATL",
            "MCO",
        ])
    ]

    columns = [
        "airport_code",
        "year",
        "month",
        "scheduled_departures",
        "performed_departures",
        "cancelled_departures",
        "diverted_departures",
        "delayed_departures",
        "delayed_arrivals",
    ]

    print(
        selected[columns].to_string(index=False)
    )


if __name__ == "__main__":

    file_path = RAW_DATA_DIR / "2026_09.csv"

    monthly = aggregate_ontime_file(file_path)

    print_summary(monthly)