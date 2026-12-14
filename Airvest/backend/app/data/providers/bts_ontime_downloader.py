
import argparse
import shutil
import tempfile
import time
import zipfile

from datetime import date
from pathlib import Path
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
import httpx
import pandas as pd

from app.data.providers.bts_ontime import (
    RAW_DATA_DIR,
    COLUMN_MAPPING,
)


# Configuration

BASE_URL = "https://transtats.bts.gov/PREZIP"

MAX_RETRIES = 3

DOWNLOAD_CHUNK_SIZE = 1024 * 1024

VALIDATION_CHUNK_SIZE = 100_000

HEADERS = {
    "User-Agent": "Mozilla/5.0 AirportInvestmentAgent/1.0"
}


# Period generation

def generate_periods(
    start_year: int,
    start_month: int,
    end_year: int,
    end_month: int,
) -> Iterator[tuple[int, int]]:

    current = date(start_year, start_month, 1)
    end = date(end_year, end_month, 1)

    if current > end:
        raise ValueError(
            "Start period must not be after end period"
        )

    while current <= end:

        yield current.year, current.month

        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(
                current.year,
                current.month + 1,
                1,
            )


# Download URL

def build_download_url(
    year: int,
    month: int,
) -> str:

    filename = (
        "On_Time_Reporting_Carrier_"
        "On_Time_Performance_1987_present_"
        f"{year}_{month}.zip"
    )

    return f"{BASE_URL}/{filename}"


# ZIP download

def download_archive(
    url: str,
    output_path: Path,
) -> None:

    print(f"Downloading: {url}")

    timeout = httpx.Timeout(
        300.0,
        connect=30.0,
    )

    downloaded_bytes = 0

    with httpx.Client(
        headers=HEADERS,
        follow_redirects=True,
        timeout=timeout,
    ) as client:

        with client.stream("GET", url) as response:

            response.raise_for_status()

            with output_path.open("wb") as file:

                for chunk in response.iter_bytes(
                    chunk_size=DOWNLOAD_CHUNK_SIZE
                ):

                    file.write(chunk)
                    downloaded_bytes += len(chunk)

    if not zipfile.is_zipfile(output_path):
        raise ValueError(
            "Downloaded file is not a valid ZIP archive"
        )

    print(
        f"Downloaded: "
        f"{downloaded_bytes / 1024**2:.2f} MB"
    )


# ZIP extraction

def extract_csv(
    archive_path: Path,
    output_path: Path,
) -> None:

    with zipfile.ZipFile(archive_path, "r") as archive:

        print("Archive contents:")

        for name in archive.namelist():
            print(f"  {name}")

        csv_files = [
            member
            for member in archive.infolist()
            if not member.is_dir()
            and member.filename.lower().endswith(".csv")
        ]

        if len(csv_files) != 1:
            raise ValueError(
                f"Expected exactly one CSV file, "
                f"found {len(csv_files)}"
            )

        csv_member = csv_files[0]

        print(f"Extracting: {csv_member.filename}")

        with archive.open(csv_member) as source:

            with output_path.open("wb") as destination:

                shutil.copyfileobj(
                    source,
                    destination,
                )

    print(
        f"Extracted CSV size: "
        f"{output_path.stat().st_size / 1024**2:.2f} MB"
    )


# CSV validation

def validate_download(
    file_path: Path,
    expected_year: int,
    expected_month: int,
) -> int:

    print("Validating downloaded CSV...")

    header = pd.read_csv(
        file_path,
        nrows=0,
        encoding="utf-8-sig",
    )

    required_columns = set(COLUMN_MAPPING)

    missing_columns = (
        required_columns - set(header.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Missing required columns: "
            f"{sorted(missing_columns)}"
        )

    total_records = 0

    validation_columns = [
        "Year",
        "Quarter",
        "Month",
        "FlightDate",
        "Flights",
    ]

    with pd.read_csv(
        file_path,
        usecols=validation_columns,
        dtype="string",
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8-sig",
        chunksize=VALIDATION_CHUNK_SIZE,
    ) as reader:

        for chunk in reader:

            years = pd.to_numeric(
                chunk["Year"],
                errors="raise",
            )

            months = pd.to_numeric(
                chunk["Month"],
                errors="raise",
            )

            quarters = pd.to_numeric(
                chunk["Quarter"],
                errors="raise",
            )

            flights = pd.to_numeric(
                chunk["Flights"],
                errors="raise",
            )

            dates = pd.to_datetime(
                chunk["FlightDate"],
                format="%Y-%m-%d",
                errors="raise",
            )

            if chunk.isna().any().any():
                raise ValueError(
                    "Missing required validation values"
                )

            if not years.eq(expected_year).all():
                raise ValueError("Year mismatch")

            if not months.eq(expected_month).all():
                raise ValueError("Month mismatch")

            expected_quarter = (
                (expected_month - 1) // 3 + 1
            )

            if not quarters.eq(expected_quarter).all():
                raise ValueError("Quarter mismatch")

            if dates.isna().any():
                raise ValueError("Missing flight date")

            if not dates.dt.year.eq(expected_year).all():
                raise ValueError("Flight date year mismatch")

            if not dates.dt.month.eq(expected_month).all():
                raise ValueError("Flight date month mismatch")

            if not flights.eq(1).all():
                raise ValueError(
                    "Expected one flight per record"
                )

            total_records += len(chunk)

    if total_records == 0:
        raise ValueError("Downloaded CSV is empty")

    print(
        f"Validation successful: "
        f"{total_records:,} flight records"
    )

    return total_records


# Single month download

def download_ontime_month(
    year: int,
    month: int,
    force: bool = False,
) -> str:

    date(year, month, 1)

    RAW_DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    period = f"{year}_{month:02d}"

    output_path = RAW_DATA_DIR / f"{period}.csv"

    print("\n" + "=" * 60)
    print(f"BTS On-Time Performance: {period}")
    print("=" * 60)

    if output_path.exists() and not force:

        try:
            validate_download(
                output_path,
                expected_year=year,
                expected_month=month,
            )

            print("Existing file is valid. Skipping.")

            return "skipped"

        except Exception as exc:

            print(
                f"Existing file failed validation: {exc}"
            )

            print("Downloading a replacement...")

    url = build_download_url(year, month)

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            print(
                f"Attempt {attempt}/{MAX_RETRIES}"
            )

            with tempfile.TemporaryDirectory(
                dir=RAW_DATA_DIR,
            ) as temporary_directory:

                temp_dir = Path(temporary_directory)

                archive_path = temp_dir / "download.zip"

                csv_path = temp_dir / f"{period}.csv"

                download_archive(
                    url=url,
                    output_path=archive_path,
                )

                extract_csv(
                    archive_path=archive_path,
                    output_path=csv_path,
                )

                validate_download(
                    file_path=csv_path,
                    expected_year=year,
                    expected_month=month,
                )

                csv_path.replace(output_path)

            print(f"Successfully saved: {output_path}")

            return "downloaded"

        except httpx.HTTPStatusError as exc:

            status_code = exc.response.status_code

            print(f"HTTP error: {status_code}")

            # Permanent client errors should not be retried.
            if (
                400 <= status_code < 500
                and status_code not in (408, 429)
            ):
                raise

            if attempt == MAX_RETRIES:
                raise

        except Exception as exc:

            print(f"Download failed: {exc}")

            if attempt == MAX_RETRIES:
                raise

        wait_seconds = 2 ** attempt

        print(
            f"Retrying in {wait_seconds} seconds..."
        )

        time.sleep(wait_seconds)

    raise RuntimeError(
        f"Failed to download period {period}"
    )


# Download multiple months

def download_ontime_period(
    start_year: int,
    start_month: int,
    end_year: int,
    end_month: int,
    force: bool = False,
    max_workers: int = 4,
) -> None:

    periods = list(
        generate_periods(
            start_year,
            start_month,
            end_year,
            end_month,
        )
    )

    downloaded = 0
    skipped = 0
    failed = []

    print("Starting parallel BTS On-Time download")
    print(f"Requested months: {len(periods)}")
    print(f"Workers: {max_workers}")

    with ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        futures = {
            executor.submit(
                download_ontime_month,
                year=year,
                month=month,
                force=force,
            ): (year, month)
            for year, month in periods
        }

        for index, future in enumerate(
            as_completed(futures),
            start=1,
        ):

            year, month = futures[future]

            try:
                result = future.result()

                if result == "downloaded":
                    downloaded += 1

                elif result == "skipped":
                    skipped += 1

            except Exception as exc:
                failed.append(
                    (year, month, str(exc))
                )

                print(f"Failed: {year}-{month:02d}")
                print(f"Reason: {exc}")

            print(
                f"Progress: {index}/{len(periods)} | "
                f"Downloaded: {downloaded} | "
                f"Skipped: {skipped} | "
                f"Failed: {len(failed)}"
            )

    print("\n" + "=" * 60)
    print("DOWNLOAD SUMMARY")
    print("=" * 60)

    print(f"Requested: {len(periods)}")
    print(f"Downloaded: {downloaded}")
    print(f"Skipped: {skipped}")
    print(f"Failed: {len(failed)}")

    if failed:
        for year, month, error in failed:
            print(f"{year}-{month:02d}: {error}")

        raise SystemExit(1)

# CLI

def main() -> None:

    parser = argparse.ArgumentParser(
        description="Download BTS On-Time Performance data"
    )

    parser.add_argument(
        "--start-year",
        type=int,
        default=2023,
    )

    parser.add_argument(
        "--start-month",
        type=int,
        default=1,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        default=2026,
    )

    parser.add_argument(
        "--end-month",
        type=int,
        default=9,
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Download again even if the CSV exists",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=4,
    )
    args = parser.parse_args()

    download_ontime_period(
        start_year=args.start_year,
        start_month=args.start_month,
        end_year=args.end_year,
        end_month=args.end_month,
        force=args.force,
        max_workers=args.workers,
    )


if __name__ == "__main__":
    main()
