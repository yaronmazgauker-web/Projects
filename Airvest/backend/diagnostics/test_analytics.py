import json

from app.database import SessionLocal

from app.analytics.periods import (
    full_year,
    year_to_date,
    trailing_months,
    get_latest_common_month,
    get_latest_complete_year,
    get_common_available_months,
    validate_period_coverage,
)

from app.analytics.traffic import (
    get_airport_traffic,
)


with SessionLocal() as db:

    latest = get_latest_common_month(db)

    complete_year = get_latest_complete_year(db)

    available = get_common_available_months(db)

    print("Latest common month:", latest)

    print("Latest complete year:", complete_year)

    periods = {
        "full_year": full_year(complete_year),
        "ytd": year_to_date(latest.year, latest.month),
        "ttm": trailing_months(latest),
    }

    for name, period in periods.items():

        print(f"\n{name.upper()}")

        print(period.to_dict())

        print(
            validate_period_coverage(
                period,
                available,
            )
        )

    for code in ["SFO", "LAX", "SNA", "ANC"]:

        result = get_airport_traffic(
            db=db,
            airport_code=code,
            period=full_year(complete_year),
        )

        print(f"\n{'=' * 60}")
        print(code)
        print("=" * 60)

        print(
            json.dumps(
                result,
                indent=4,
            )
        )