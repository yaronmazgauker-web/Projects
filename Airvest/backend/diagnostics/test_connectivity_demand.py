import json
from decimal import Decimal
from app.analytics.traffic import safe_percentage
from app.database import SessionLocal

from app.analytics.periods import (
    full_year,
    year_to_date,
    trailing_months,
    get_latest_common_month,
    get_latest_complete_year,
)

from app.analytics.connectivity import (
    get_airport_connectivity,
    get_flight_distance_distribution,
    calculate_hhi,
)

from app.analytics.demand import (
    get_airport_demand,
    classify_load_factor,
    calculate_unused_seats,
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


def run_unit_tests():

    assert calculate_hhi([80, 10, 10]) == 6600

    assert calculate_hhi(
        [25, 25, 25, 25]
    ) == 2500

    assert calculate_hhi([]) is None

    assert calculate_hhi([100]) == 10000

    assert classify_load_factor(95) == "very_high"

    assert classify_load_factor(87) == "high"

    assert classify_load_factor(80) == "moderate"

    assert classify_load_factor(60) == "low"

    assert classify_load_factor(105) is None

    assert classify_load_factor(None) is None

    assert calculate_unused_seats(
        80, 100
    ) == 20

    assert calculate_unused_seats(
        110, 100
    ) is None

    assert calculate_unused_seats(
        None, 100
    ) is None
    result = safe_percentage(
    Decimal("80"),
    Decimal("100"),
    )

    assert result == 80.0

    assert isinstance(result, float)

    assert safe_percentage(10, 0) is None

    assert safe_percentage(None, 100) is None

    assert safe_percentage(0, 100) == 0.0

    assert json.dumps(result) == "80.0"
    

    print("Unit tests passed!")


run_unit_tests()


with SessionLocal() as db:

    latest = get_latest_common_month(db)

    complete_year = get_latest_complete_year(db)

    annual_period = full_year(complete_year)

    ytd_period = year_to_date(
        latest.year,
        latest.month,
    )

    ttm_period = trailing_months(latest)

    # 1. Airport connectivity

    for code in ["SFO", "LAX", "SNA", "ANC"]:

        print_result(
            f"{code} - Connectivity",

            get_airport_connectivity(
                db,
                code,
                annual_period,
                top_n=5,
            ),
        )

    # 2. Assignment question:
    # Long-haul percentage from Anchorage

    anc_distance = get_flight_distance_distribution(
        db,
        "ANC",
        annual_period,
    )

    print_result(
        "ANC - Long Haul Distribution",
        anc_distance,
    )

    # Regression check against previous SQL result

    if complete_year == 2025:

        assert anc_distance[
            "valid_distance_departures"
        ] == 70696

        assert anc_distance[
            "distribution"
        ]["long_haul"]["departures"] == 24843

        assert anc_distance[
            "long_haul_percentage"
        ] == 35.14

    # 3. Custom long-haul threshold

    print_result(
        "ANC - Long Haul Above 3000 Miles",

        get_flight_distance_distribution(
            db,
            "ANC",
            annual_period,
            long_haul_threshold=3000,
        ),
    )

    # 4. Airport demand

    for code in ["SFO", "LAX", "SNA", "ANC"]:

        print_result(
            f"{code} - Demand Analysis",

            get_airport_demand(
                db,
                code,
                annual_period,
                top_n=5,
            ),
        )

    # 5. Matched YTD demand

    print_result(
        "SFO - YTD Demand",

        get_airport_demand(
            db,
            "SFO",
            ytd_period,
            top_n=5,
        ),
    )

    # 6. TTM demand

    print_result(
        "SFO - TTM Demand",

        get_airport_demand(
            db,
            "SFO",
            ttm_period,
            top_n=5,
        ),
    )

    # 7. Missing airport

    print_result(
        "Invalid Airport - Connectivity",

        get_airport_connectivity(
            db,
            "ZZZZ",
            annual_period,
        ),
    )

    print_result(
        "Invalid Airport - Demand",

        get_airport_demand(
            db,
            "ZZZZ",
            annual_period,
        ),
    )

    # 8. Incomplete period

    print_result(
        "SFO - Incomplete Year Demand",

        get_airport_demand(
            db,
            "SFO",
            full_year(latest.year),
        ),
    )

    print("\nAll integration checks completed!")