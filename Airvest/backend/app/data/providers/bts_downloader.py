import argparse
import shutil
import tempfile
import time
import zipfile

from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.data.providers.bts import (
    RAW_DATA_DIR,
    read_bts_file,
)


DOWNLOAD_URLS = {
    "domestic": (
        "https://transtats.bts.gov/DL_SelectFields.aspx"
        "?QO_fu146_anzr=Nv4+Pn44vr45&gnoyr_VQ=GEE"
    ),
    "international": (
        "https://transtats.bts.gov/DL_SelectFields.aspx"
        "?QO_fu146_anzr=Nv4+Pn44vr45&gnoyr_VQ=FJE"
    ),
}

MAX_RETRIES = 1
DOWNLOAD_CHUNK_SIZE = 1024 * 1024

HEADERS = {
    "User-Agent": "Mozilla/5.0 AirportInvestmentAgent/1.0",
}


def normalize(value: str) -> str:
    return " ".join(value.lower().split())


def build_form_payload(
    html: str,
    page_url: str,
    year: int,
) -> tuple[str, dict]:

    soup = BeautifulSoup(html, "html.parser")

    form = soup.find("form", id="form1")

    if form is None:
        raise RuntimeError("BTS download form not found")

    action = urljoin(
        page_url,
        form.get("action") or page_url,
    )

    payload = {}

    # Preserve ASP.NET hidden fields
    for field in form.find_all("input", type="hidden"):

        name = field.get("name")

        if name:
            payload[name] = field.get("value", "")

    # Validate available years
    year_select = form.find(
        "select",
        attrs={"name": "cboYear"},
    )

    if year_select is None:
        raise RuntimeError("BTS year selector not found")

    available_years = {
        option.get("value")
        for option in year_select.find_all("option")
    }

    if str(year) not in available_years:
        raise ValueError(
            f"Year {year} is not available"
        )

    # Download filters
    payload["cboYear"] = str(year)
    payload["cboPeriod"] = "All"
    payload["cboGeography"] = "All"

    # Download options
    payload["chkDownloadZip"] = "on"
    payload["txtSearch"] = ""

    # Select all dataset columns
    selected_columns = []

    for field in form.find_all("input", type="checkbox"):

        name = field.get("name", "")

        if field.has_attr("disabled"):
            continue

        # Dataset columns use uppercase names.
        # Exclude UI checkboxes such as chkAllVars.
        if name and name.isupper():

            payload[name] = field.get("value", "on")
            selected_columns.append(name)

    if not selected_columns:
        raise RuntimeError("No BTS dataset columns found")

    # Submit download request
    payload["btnDownload"] = "Download"

    print(f"Selected year: {year}")
    print("Selected period: All Months")
    print("Selected geography: All")
    print(f"Selected columns: {len(selected_columns)}")
    print(f"POST URL: {action}")

    return action, payload

def download_archive(
    segment_type: str,
    year: int,
    archive_path: Path,
) -> None:

    url = DOWNLOAD_URLS[segment_type]

    with httpx.Client(
        headers=HEADERS,
        follow_redirects=True,
        timeout=httpx.Timeout(
            300.0,
            connect=30.0,
        ),
    ) as client:

        print("Fetching BTS download form...")

        response = client.get(url)
        response.raise_for_status()

        action, payload = build_form_payload(
            html=response.text,
            page_url=str(response.url),
            year=year,
        )

        print("Requesting BTS data...")

        with client.stream(
            "POST",
            action,
            data=payload,
            headers={
                "Referer": str(response.url),
            },
        ) as response:

            response.raise_for_status()

            print(
                f"Content-Type: "
                f"{response.headers.get('content-type')}"
            )

            print(
                f"Content-Disposition: "
                f"{response.headers.get('content-disposition')}"
            )

            downloaded_bytes = 0

            with archive_path.open("wb") as file:

                for chunk in response.iter_bytes(
                    chunk_size=DOWNLOAD_CHUNK_SIZE,
                ):

                    file.write(chunk)
                    downloaded_bytes += len(chunk)

            print(
                f"Downloaded: "
                f"{downloaded_bytes / 1024**2:.2f} MB"
            )

    if not zipfile.is_zipfile(archive_path):

        debug_path = Path("bts_post_debug.html")

        shutil.copyfile(
            archive_path,
            debug_path,
        )

        raise RuntimeError(
            "BTS did not return a valid ZIP archive. "
            f"Response saved to {debug_path}"
        )

def extract_csv(
    archive_path: Path,
    csv_path: Path,
    segment_type: str,
) -> None:

    expected_filenames = {
        "domestic": "T_T100D_SEGMENT_ALL_CARRIER.csv",
        "international": "T_T100I_SEGMENT_ALL_CARRIER.csv",
    }

    expected_filename = expected_filenames[segment_type]

    with zipfile.ZipFile(archive_path) as archive:

        print("ZIP contents:")

        for item in archive.infolist():
            print(
                f"  {item.filename} | "
                f"{item.file_size / 1024**2:.2f} MB"
            )

        matching_files = [
            name
            for name in archive.namelist()
            if Path(name).name.lower()
            == expected_filename.lower()
        ]

        if len(matching_files) != 1:
            raise RuntimeError(
                f"Expected exactly one {expected_filename}, "
                f"found {len(matching_files)}"
            )

        selected_file = matching_files[0]

        print(f"Extracting: {selected_file}")

        with archive.open(selected_file) as source:
            with csv_path.open("wb") as destination:
                shutil.copyfileobj(source, destination)

        print(
            f"Extracted CSV size: "
            f"{csv_path.stat().st_size / 1024**2:.2f} MB"
        )


def validate_download(
    csv_path: Path,
    segment_type: str,
    expected_year: int,
) -> None:

    total_records = 0
    years = set()
    months = set()

    # Reuse the existing chunk-based BTS provider
    for chunk in read_bts_file(
        file_path=csv_path,
        segment_type=segment_type,
    ):

        total_records += len(chunk)

        years.update(
            chunk["year"].unique().tolist()
        )

        months.update(
            chunk["month"].unique().tolist()
        )

    if total_records == 0:
        raise ValueError("Downloaded CSV is empty")

    if years != {expected_year}:

        raise ValueError(
            f"Expected year {expected_year}, "
            f"received {years}"
        )

    if expected_year < date.today().year:

        expected_months = set(range(1, 13))

    else:

        expected_months = set(
            range(1, max(months) + 1)
        )

    missing_months = expected_months - months

    if missing_months:

        raise ValueError(
            f"Missing months: {sorted(missing_months)}"
        )

    print(f"Validated records: {total_records:,}")
    print(f"Year: {expected_year}")
    print(f"Months: {sorted(months)}")


def download_bts_year(
    segment_type: str,
    year: int,
    force: bool = False,
) -> Path:

    output_dir = RAW_DATA_DIR / segment_type

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = output_dir / f"{year}.csv"

    if output_path.exists() and not force:

        print(f"Skipping existing file: {output_path}")

        return output_path

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            print(
                f"\nDownloading {segment_type} {year}"
                f" | Attempt {attempt}/{MAX_RETRIES}"
            )

            # Temporary files on the same filesystem
            with tempfile.TemporaryDirectory(
                dir=output_dir
            ) as temp_dir:

                temp_dir = Path(temp_dir)

                archive_path = temp_dir / "download.zip"
                csv_path = temp_dir / "download.csv"

                download_archive(
                    segment_type,
                    year,
                    archive_path,
                )

                extract_csv(
                    archive_path=archive_path,
                    csv_path=csv_path,
                    segment_type=segment_type,
                )

                validate_download(
                    csv_path,
                    segment_type,
                    year,
                )

                # Replace only after successful validation
                csv_path.replace(output_path)

            print(f"Saved: {output_path}")

            return output_path

        except Exception as error:

            print(f"Download failed: {error}")

            if attempt == MAX_RETRIES:
                raise

            wait_seconds = 2 ** attempt

            print(
                f"Retrying in {wait_seconds} seconds..."
            )

            time.sleep(wait_seconds)

    raise RuntimeError("Download failed")


def main():

    parser = argparse.ArgumentParser(
        description="Download BTS T-100 data"
    )

    parser.add_argument(
        "--start-year",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--end-year",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--segment",
        choices=[
            "domestic",
            "international",
            "all",
        ],
        default="all",
    )

    parser.add_argument(
        "--force",
        action="store_true",
    )

    args = parser.parse_args()

    if not (
        1990
        <= args.start_year
        <= args.end_year
        <= date.today().year
    ):

        parser.error("Invalid year range")

    segment_types = (
        ["domestic", "international"]
        if args.segment == "all"
        else [args.segment]
    )

    completed_files = []

    for segment_type in segment_types:

        for year in range(
            args.start_year,
            args.end_year + 1,
        ):

            path = download_bts_year(
                segment_type=segment_type,
                year=year,
                force=args.force,
            )

            completed_files.append(path)

    print("\nBTS download completed!")

    for path in completed_files:
        print(path)


if __name__ == "__main__":
    main()