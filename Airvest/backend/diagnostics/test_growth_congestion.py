import json

from app.database import SessionLocal

from app.analytics.periods import (
    full_year,
    year_to_date,
    trailing_months,
    get_latest_common_month,
    get_latest_complete_year,
)

from app.analytics.growth import (
    get_airport_growth,
    get_airport_historical_growth,
)

from app.analytics.congestion import (
    get_airport_congestion,
    compare_airport_congestion,
)


def print_result(title: str, result: dict):

    print("\n" + "=" * 70)

    print(title)

    print("=" * 70)

    print(
        json.dumps(
            result,
            indent=4,
        )
    )


with SessionLocal() as db:

    latest = get_latest_common_month(db)

    complete_year = get_latest_complete_year(db)

    annual_period = full_year(complete_year)

    ytd_period = year_to_date(
        latest.year,
        latest.month,
    )

    ttm_period = trailing_months(latest)

    # 1. Annual growth

    for code in ["SFO", "LAX", "SNA", "ANC"]:

        print_result(

            f"{code} - Annual Growth",

            get_airport_growth(
                db,
                code,
                annual_period,
            ),
        )

    # 2. Matched YTD growth

    print_result(

        "SFO - Matched YTD Growth",

        get_airport_growth(
            db,
            "SFO",
            ytd_period,
        ),
    )

    # 3. Trailing 12 months growth

    print_result(

        "SFO - TTM Growth",

        get_airport_growth(
            db,
            "SFO",
            ttm_period,
        ),
    )

    # 4. Historical growth and CAGR

    print_result(

        "SFO - Historical Growth",

        get_airport_historical_growth(
            db,
            "SFO",
            start_year=2023,
            end_year=complete_year,
        ),
    )

    # 5. Congestion analysis

    for code in ["SFO", "LAX", "SNA", "ANC"]:

        print_result(

            f"{code} - Congestion",

            get_airport_congestion(
                db,
                code,
                annual_period,
            ),
        )

    # 6. Assignment question:
    # Compare LA and Santa Ana congestion levels.

    print_result(

        "LAX vs SNA - Congestion Comparison",

        compare_airport_congestion(
            db,
            ["LAX", "SNA"],
            annual_period,
        ),
    )

    # 7. Missing airport data

    print_result(

        "Invalid Airport - Congestion",

        get_airport_congestion(
            db,
            "ZZZZ",
            annual_period,
        ),
    )

    print_result(

        "Invalid Airport - Growth",

        get_airport_growth(
            db,
            "ZZZZ",
            annual_period,
        ),
    )

    # 8. Incomplete year

    print_result(

        "SFO - Incomplete Year Growth",

        get_airport_growth(
            db,
            "SFO",
            full_year(latest.year),
        ),
    )