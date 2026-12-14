
import argparse

from sqlalchemy.dialects.postgresql import insert

from app.database import Base, engine, SessionLocal

from app.models.airport import Airport
from app.models.airport_route_monthly import AirportRouteMonthly

from app.data.providers.faa import download_airports
from app.data.providers.bts import (
    discover_bts_files,
    load_bts_records,
    UNIQUE_KEY,
)
import re
import time

from pathlib import Path

from sqlalchemy import delete, select, func

from app.models.airport_monthly_performance import (
    AirportMonthlyPerformance,
)
from app.models.airport_forecast import AirportForecast

from app.data.providers.faa_taf import (
    load_taf_records,
    FORECAST_VERSION,
    UNIQUE_KEY as TAF_UNIQUE_KEY,
)
from app.data.providers.bts_ontime import (
    RAW_DATA_DIR as ONTIME_RAW_DATA_DIR,
    discover_ontime_files,
    load_ontime_records,
)

BATCH_SIZE = 1000

ONTIME_START_YEAR = 2023
ONTIME_START_MONTH = 1

ONTIME_END_YEAR = 2026
ONTIME_END_MONTH = 9

def ingest_airports() -> None:

    print("Starting FAA airport ingestion...")

    airports = download_airports()

    if not airports:
        raise ValueError("No FAA airports received")

    print(f"Airports received: {len(airports):,}")

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:

        try:

            stmt = insert(Airport).values(airports)

            stmt = stmt.on_conflict_do_update(
                index_elements=["airport_code"],
                set_={
                    "name": stmt.excluded.name,
                    "city": stmt.excluded.city,
                    "state_name": stmt.excluded.state_name,
                    "state_code": stmt.excluded.state_code,
                    "ownership": stmt.excluded.ownership,
                    "service_level": stmt.excluded.service_level,
                    "hub_type": stmt.excluded.hub_type,
                    "role": stmt.excluded.role,
                    "enplanements": stmt.excluded.enplanements,
                    "based_aircraft": stmt.excluded.based_aircraft,
                    "development_estimate":
                        stmt.excluded.development_estimate,
                },
            )

            db.execute(stmt)

            db.commit()

        except Exception:

            db.rollback()

            print("FAA ingestion failed")

            raise

    print("FAA ingestion completed successfully!")
    print(f"Airports processed: {len(airports):,}")

def upsert_bts_records(db, records: list[dict]) -> int:

    total = len(records)

    for start in range(0, total, BATCH_SIZE):

        batch = records[start:start + BATCH_SIZE]

        stmt = insert(AirportRouteMonthly).values(batch)

        update_fields = {
            column.name: stmt.excluded[column.name]
            for column in AirportRouteMonthly.__table__.columns
            if column.name not in UNIQUE_KEY
            and column.name != "id"
        }

        stmt = stmt.on_conflict_do_update(
            constraint="uq_airport_route_monthly",
            set_=update_fields,
        )

        db.execute(stmt)

    return total


def ingest_bts(
    segment_type: str | None = None,
):

    print("Starting BTS ingestion...")

    Base.metadata.create_all(bind=engine)

    segment_types = (
        [segment_type]
        if segment_type
        else ["domestic", "international"]
    )

    total_records = 0

    for current_type in segment_types:

        files = discover_bts_files(current_type)

        print(f"\nSegment type: {current_type}")
        print(f"Found {len(files)} files")

        for file_path in files:

            print(f"\nLoading file: {file_path.name}")

            file_records = 0

            with SessionLocal() as db:

                try:

                    for chunk_number, records in enumerate(
                        load_bts_records(
                            file_path=file_path,
                            segment_type=current_type,
                        ),
                        start=1,
                    ):

                        processed = upsert_bts_records(
                            db,
                            records,
                        )

                        file_records += processed

                        print(
                            f"Processed chunk {chunk_number}: "
                            f"{processed:,} records | "
                            f"Total: {file_records:,}"
                        )

                    db.commit()

                    total_records += file_records

                    print(
                        f"Successfully loaded: "
                        f"{file_path.name}"
                    )

                    print(
                        f"File records: {file_records:,}"
                    )

                except Exception:

                    db.rollback()

                    print(
                        f"Failed to load: {file_path.name}"
                    )

                    raise

    print("\nBTS ingestion completed!")
    print(f"Total records processed: {total_records:,}")


def generate_expected_ontime_periods() -> set[tuple[int, int]]:

    periods = set()

    year = ONTIME_START_YEAR
    month = ONTIME_START_MONTH

    while (year, month) <= (
        ONTIME_END_YEAR,
        ONTIME_END_MONTH,
    ):

        periods.add((year, month))

        month += 1

        if month > 12:
            month = 1
            year += 1

    return periods

def ingest_taf() -> None:

    print("\nStarting FAA TAF ingestion...")

    Base.metadata.create_all(bind=engine)

    # Load the existing research population.

    with SessionLocal() as db:

        airport_codes = set(
            db.scalars(
                select(Airport.airport_code)
            ).all()
        )

    if not airport_codes:
        raise ValueError(
            "No airports found. Run FAA ingestion first."
        )

    print(
        f"Loaded {len(airport_codes):,} "
        f"research airports"
    )

    # Process the source files before writing to the DB.

    records = load_taf_records(
        airport_codes=airport_codes,
    )

    with SessionLocal() as db:

        try:

            total = upsert_taf_records(
                db,
                records,
            )

            stored_records = db.scalar(
                select(func.count())
                .select_from(AirportForecast)
                .where(
                    AirportForecast.forecast_version
                    == FORECAST_VERSION
                )
            )

            db.commit()

            print("\nTAF ingestion completed!")
            print(f"Records processed: {total:,}")
            print(f"Stored version records: {stored_records:,}")

        except Exception:

            db.rollback()

            print("\nTAF ingestion failed. Rolled back.")

            raise

def get_ontime_file_period(
    file_path: Path,
) -> tuple[int, int]:

    match = re.fullmatch(
        r"(\d{4})_(\d{2})",
        file_path.stem,
    )

    if match is None:
        raise ValueError(
            f"Invalid On-Time filename: {file_path.name}"
        )

    year, month = map(int, match.groups())

    if not 1 <= month <= 12:
        raise ValueError(
            f"Invalid month in filename: {file_path.name}"
        )

    return year, month

def upsert_taf_records(
    db,
    records: list[dict],
) -> int:

    if not records:
        raise ValueError("No TAF records to ingest")

    total = 0

    for start in range(
        0,
        len(records),
        BATCH_SIZE,
    ):

        batch = records[
            start:start + BATCH_SIZE
        ]

        stmt = insert(
            AirportForecast
        ).values(batch)

        update_columns = {
            column.name: getattr(
                stmt.excluded,
                column.name,
            )
            for column in AirportForecast.__table__.columns
            if column.name != "id"
            and column.name not in TAF_UNIQUE_KEY
        }

        stmt = stmt.on_conflict_do_update(
            constraint="uq_airport_forecast",
            set_=update_columns,
        )

        db.execute(stmt)

        total += len(batch)

        print(
            f"TAF records processed: "
            f"{total:,}/{len(records):,}"
        )

    return total

def validate_ontime_coverage(
    files: list[Path],
    require_complete: bool = False,
) -> None:

    expected = generate_expected_ontime_periods()

    available = {
        get_ontime_file_period(file_path)
        for file_path in files
    }

    missing = expected - available
    extra = available - expected

    print("\nOn-Time data coverage:")

    print(f"Expected periods: {len(expected)}")
    print(f"Available periods: {len(available)}")
    print(f"Covered periods: {len(expected & available)}")
    print(f"Missing periods: {len(missing)}")
    print(f"Extra periods: {len(extra)}")

    coverage = len(expected & available) / len(expected)

    print(f"Coverage: {coverage:.2%}")

    if missing:

        print("\nMissing months:")

        for year, month in sorted(missing):
            print(f"  {year}-{month:02d}")

    if extra:

        print("\nPeriods outside research scope:")

        for year, month in sorted(extra):
            print(f"  {year}-{month:02d}")

    if require_complete and missing:
        raise ValueError(
            "Incomplete On-Time data coverage"
        )

def replace_ontime_month(
    db,
    records: list[dict],
    year: int,
    month: int,
) -> int:

    if not records:
        raise ValueError(
            f"No records for {year}-{month:02d}"
        )

    for record in records:

        if (
            record["year"] != year
            or record["month"] != month
        ):
            raise ValueError(
                "Record period does not match "
                "requested ingestion period"
            )

    expected_fields = {
        column.name
        for column in
        AirportMonthlyPerformance.__table__.columns
        if column.name != "id"
    }

    for record in records:

        actual_fields = set(record)

        missing = expected_fields - actual_fields
        extra = actual_fields - expected_fields

        if missing or extra:
            raise ValueError(
                f"Schema mismatch. "
                f"Missing: {missing}, Extra: {extra}"
            )

    # Delete the previous monthly snapshot.
    delete_stmt = delete(
        AirportMonthlyPerformance
    ).where(
        AirportMonthlyPerformance.year == year,
        AirportMonthlyPerformance.month == month,
    )

    result = db.execute(delete_stmt)

    print(
        f"Previous records deleted: "
        f"{result.rowcount:,}"
    )

    # Insert the new monthly snapshot.
    for start in range(0, len(records), BATCH_SIZE):

        batch = records[start:start + BATCH_SIZE]

        stmt = insert(
            AirportMonthlyPerformance
        ).values(batch)

        db.execute(stmt)

    # Verify the inserted record count before commit.
    count_stmt = select(
        func.count()
    ).select_from(
        AirportMonthlyPerformance
    ).where(
        AirportMonthlyPerformance.year == year,
        AirportMonthlyPerformance.month == month,
    )

    stored_records = db.execute(
        count_stmt
    ).scalar_one()

    if stored_records != len(records):
        raise ValueError(
            f"Database record count mismatch. "
            f"Expected: {len(records)}, "
            f"Actual: {stored_records}"
        )

    return stored_records

def ingest_ontime_file(
    file_path: Path,
) -> int:

    started_at = time.perf_counter()

    year, month = get_ontime_file_period(
        file_path
    )

    print("\n" + "=" * 60)
    print(f"Ingesting On-Time: {year}-{month:02d}")
    print("=" * 60)

    # Read, validate and aggregate before opening
    # the database transaction.
    records = load_ontime_records(
        file_path=file_path
    )

    print(
        f"Aggregated airport records: "
        f"{len(records):,}"
    )

    with SessionLocal() as db:

        try:

            inserted = replace_ontime_month(
                db=db,
                records=records,
                year=year,
                month=month,
            )

            db.commit()

        except Exception:

            db.rollback()

            print(
                f"Transaction rolled back: "
                f"{year}-{month:02d}"
            )

            raise

    elapsed = time.perf_counter() - started_at

    print(f"Successfully ingested: {file_path.name}")
    print(f"Records stored: {inserted:,}")
    print(f"Elapsed time: {elapsed:.2f} seconds")

    return inserted

def ingest_ontime(
    year: int | None = None,
    month: int | None = None,
    require_complete: bool = False,
) -> None:

    started_at = time.perf_counter()

    print("Starting BTS On-Time ingestion...")

    Base.metadata.create_all(bind=engine)

    if month is not None and year is None:
        raise ValueError(
            "Month requires a year"
        )

    if month is not None and not 1 <= month <= 12:
        raise ValueError("Invalid month")

    if year is not None and month is not None:

        file_path = (
            ONTIME_RAW_DATA_DIR
            / f"{year}_{month:02d}.csv"
        )

        if not file_path.is_file():
            raise FileNotFoundError(file_path)

        files = [file_path]

    else:

        files = discover_ontime_files()

        if year is not None:

            files = [
                file_path
                for file_path in files
                if get_ontime_file_period(file_path)[0]
                == year
            ]

        else:

            validate_ontime_coverage(
                files=files,
                require_complete=require_complete,
            )

            expected = generate_expected_ontime_periods()

            files = [
                file_path
                for file_path in files
                if get_ontime_file_period(file_path)
                in expected
            ]

    if not files:
        raise ValueError(
            "No matching On-Time files found"
        )

    files = sorted(files)

    total_records = 0
    successful = 0
    failed = []

    print(f"\nFiles selected: {len(files)}")

    for index, file_path in enumerate(
        files,
        start=1,
    ):

        print(
            f"\nProgress: {index}/{len(files)}"
        )

        try:

            inserted = ingest_ontime_file(
                file_path
            )

            total_records += inserted
            successful += 1

        except Exception as exc:

            failed.append(
                (file_path.name, str(exc))
            )

            print(f"Failed: {file_path.name}")
            print(f"Reason: {exc}")

    elapsed = time.perf_counter() - started_at

    print("\n" + "=" * 60)
    print("ON-TIME INGESTION SUMMARY")
    print("=" * 60)

    print(f"Requested files: {len(files)}")
    print(f"Successful: {successful}")
    print(f"Failed: {len(failed)}")
    print(f"Total records inserted: {total_records:,}")
    print(f"Total time: {elapsed:.2f} seconds")

    if failed:

        print("\nFailed files:")

        for filename, error in failed:
            print(f"  {filename}: {error}")

        raise RuntimeError(
            f"On-Time ingestion failed for "
            f"{len(failed)} files"
        )

    print("\nOn-Time ingestion completed successfully!")

def main() -> None:

    parser = argparse.ArgumentParser(
        description="Airvest data ingestion"
    )

    parser.add_argument(
        "source",
        choices=[
    "faa",
    "bts",
    "ontime",
    "taf",
    "all",
],
        help="Data source to ingest",
    )

    parser.add_argument(
        "--segment",
        choices=[
            "domestic",
            "international",
        ],
        default=None,
    )

    parser.add_argument(
        "--year",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--month",
        type=int,
        choices=range(1, 13),
        default=None,
    )

    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="Require all expected On-Time periods",
    )

    args = parser.parse_args()

    # Argument validation

    if args.segment and args.source != "bts":
        parser.error(
            "--segment is only supported with bts"
        )

    if (
        args.year is not None
        or args.month is not None
    ) and args.source != "ontime":

        parser.error(
            "--year and --month are only "
            "supported with ontime"
        )

    if args.month is not None and args.year is None:
        parser.error(
            "--month requires --year"
        )

    if args.require_complete:

        if args.source not in ("ontime", "all"):
            parser.error(
                "--require-complete is only "
                "supported with ontime or all"
            )

        if args.year is not None:
            parser.error(
                "--require-complete cannot be "
                "combined with a year filter"
            )

    # Source dispatch

    if args.source == "faa":

        ingest_airports()

    elif args.source == "bts":

        ingest_bts(
            segment_type=args.segment
        )

    elif args.source == "ontime":

        ingest_ontime(
            year=args.year,
            month=args.month,
            require_complete=args.require_complete,
        )

    elif args.source == "taf":

        ingest_taf()
        
    elif args.source == "all":

        ingest_airports()

        ingest_bts()

        ingest_ontime(
            require_complete=args.require_complete
        )

        ingest_taf()


if __name__ == "__main__":
    main()