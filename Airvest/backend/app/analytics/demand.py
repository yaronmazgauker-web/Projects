from sqlalchemy.orm import Session

from app.analytics.periods import Period

from app.analytics.traffic import (
    get_airport_traffic,
    safe_percentage,
)

from app.analytics.growth import (
    get_airport_growth,
    percentage_growth,
    percentage_point_change,
)

from app.analytics.connectivity import (
    get_airport_routes,
)


HIGH_LOAD_THRESHOLD = 85.0

VERY_HIGH_LOAD_THRESHOLD = 90.0

MIN_ANNUAL_ROUTE_SEATS = 10_000


def classify_load_factor(
    load_factor: float | None,
) -> str | None:

    if load_factor is None:
        return None

    if not 0 <= load_factor <= 100:
        return None

    if load_factor >= VERY_HIGH_LOAD_THRESHOLD:
        return "very_high"

    if load_factor >= HIGH_LOAD_THRESHOLD:
        return "high"

    if load_factor >= 70:
        return "moderate"

    return "low"


def calculate_unused_seats(
    passengers: int | None,
    seats: int | None,
) -> int | None:

    if passengers is None or seats is None:
        return None

    if passengers < 0 or seats < passengers:
        return None

    return seats - passengers


def route_key(route: dict) -> tuple:

    return (
        route["destination_airport_id"],
        route["segment_type"],
    )


def get_route_demand_analysis(
    db: Session,
    airport_code: str,
    period: Period,
    comparable: bool,
    min_route_seats: int,
) -> list[dict]:

    current_routes = get_airport_routes(
        db,
        airport_code,
        period,
    )

    previous_routes = get_airport_routes(
        db,
        airport_code,
        period.previous_year(),
    )

    previous_lookup = {
        route_key(route): route
        for route in previous_routes
    }

    results = []

    for route in current_routes:

        passengers = route["passengers"]
        seats = route["available_seats"]

        if seats < min_route_seats:
            continue

        if not 0 <= passengers <= seats:
            continue

        load_factor = route[
            "seat_load_factor_pct"
        ]

        previous = previous_lookup.get(
            route_key(route)
        )

        passenger_growth = None
        seat_growth = None
        load_factor_change = None

        if comparable and previous:

            previous_valid = (
                0 <= previous["passengers"]
                <= previous["available_seats"]
            )

            if previous_valid:

                passenger_growth = percentage_growth(
                    passengers,
                    previous["passengers"],
                )

                seat_growth = percentage_growth(
                    seats,
                    previous["available_seats"],
                )

                load_factor_change = (
                    percentage_point_change(
                        load_factor,
                        previous[
                            "seat_load_factor_pct"
                        ],
                    )
                )

        growth_gap = percentage_point_change(
            passenger_growth,
            seat_growth,
        )

        pressure_type = None

        if (
            load_factor >= HIGH_LOAD_THRESHOLD
            and growth_gap is not None
            and growth_gap > 0
            and passenger_growth is not None
        ):
            if passenger_growth > 0:
                pressure_type = "demand_growth"

            elif seat_growth is not None and seat_growth < 0:
                pressure_type = "supply_contraction"

        indicators = []

        if load_factor >= VERY_HIGH_LOAD_THRESHOLD:
            indicators.append(
                "very_high_seat_utilization"
            )

        elif load_factor >= HIGH_LOAD_THRESHOLD:
            indicators.append(
                "high_seat_utilization"
            )

        if growth_gap is not None and growth_gap > 0:
            indicators.append(
                "passenger_growth_exceeds_seat_growth"
            )

        if (
            load_factor_change is not None
            and load_factor_change > 0
        ):
            indicators.append(
                "increasing_seat_utilization"
            )

        if previous is None and comparable:
            indicators.append(
                "no_matching_route_in_baseline"
            )

        results.append({
            **route,

            "load_factor_category":
                classify_load_factor(load_factor),

            "unused_seats":
                calculate_unused_seats(
                    passengers,
                    seats,
                ),

            "passenger_growth_pct":
                passenger_growth,

            "seat_growth_pct":
                seat_growth,

            "demand_supply_growth_gap_pp":
                growth_gap,

            "load_factor_change_pp":
                load_factor_change,

            "pressure_indicators":
                indicators,
                
            "pressure_type":
                pressure_type,
        })

    return results


def get_airport_demand(
    db: Session,
    airport_code: str,
    period: Period,
    top_n: int = 10,
) -> dict:

    if not 1 <= top_n <= 100:
        raise ValueError(
            "top_n must be between 1 and 100"
        )

    airport_code = airport_code.strip().upper()

    traffic = get_airport_traffic(
        db,
        airport_code,
        period,
    )

    growth = get_airport_growth(
        db,
        airport_code,
        period,
    )

    passengers = traffic[
        "passengers"
    ]["enplanements"]

    seats = traffic[
        "seats"
    ]["outbound_available_seats"]

    load_factor = traffic[
        "seats"
    ]["seat_load_factor_pct"]

    passenger_growth = growth[
        "growth"
    ]["enplanements"]["growth_pct"]

    seat_growth = growth[
        "growth"
    ]["available_seats"]["growth_pct"]

    growth_gap = growth[
        "demand_supply_growth_gap_pp"
    ]

    comparable = growth[
        "data_quality"
    ]["comparable"]

    min_route_seats = max(
        1,
        round(
            MIN_ANNUAL_ROUTE_SEATS
            * traffic["period"]["month_count"]
            / 12
        ),
    )

    routes = get_route_demand_analysis(
        db,
        airport_code,
        period,
        comparable,
        min_route_seats,
    )

    high_load_routes = [
        route
        for route in routes
        if route["seat_load_factor_pct"]
        >= HIGH_LOAD_THRESHOLD
    ]

    very_high_load_routes = [
        route
        for route in routes
        if route["seat_load_factor_pct"]
        >= VERY_HIGH_LOAD_THRESHOLD
    ]

    high_load_passengers = sum(
        route["passengers"]
        for route in high_load_routes
    )

    high_load_seats = sum(
        route["available_seats"]
        for route in high_load_routes
    )

    analyzed_passengers = sum(
        route["passengers"]
        for route in routes
    )

    analyzed_seats = sum(
        route["available_seats"]
        for route in routes
    )

    pressure_routes = [
        route
        for route in high_load_routes
        if route["demand_supply_growth_gap_pp"]
        is not None
        and route["demand_supply_growth_gap_pp"] > 0
    ]

    pressure_routes.sort(
        key=lambda route: (
            route["passengers"],
            route["seat_load_factor_pct"],
        ),
        reverse=True,
    )

    high_load_routes.sort(
        key=lambda route: (
            route["passengers"],
            route["seat_load_factor_pct"],
        ),
        reverse=True,
    )

    indicators = []

    if load_factor is not None:

        if HIGH_LOAD_THRESHOLD <= load_factor <= 100:

            indicators.append({
                "indicator": "high_airport_load_factor",
                "value": load_factor,
                "unit": "percent",
            })

    if growth_gap is not None:

        if growth_gap > 0:

            indicators.append({
                "indicator":
                    "passenger_growth_exceeds_supply",

                "value": growth_gap,

                "unit": "percentage_points",
            })

        elif growth_gap < 0:

            indicators.append({
                "indicator":
                    "supply_growth_exceeds_passenger_growth",

                "value": abs(growth_gap),

                "unit": "percentage_points",
            })

    if high_load_routes:

        indicators.append({
            "indicator": "high_load_routes",

            "value": len(high_load_routes),

            "unit": "routes",
        })

    if pressure_routes:

        indicators.append({
            "indicator":
                "high_load_routes_with_positive_growth_gap",

            "value": len(pressure_routes),

            "unit": "routes",
        })

    has_data = traffic[
        "data_quality"
    ]["has_data"]

    return {
        "airport_code": airport_code,

        "period": period.to_dict(),

        "observed_demand": {
            "passengers": passengers,

            "available_seats": seats,

            "seat_load_factor_pct": load_factor,

            "load_factor_category":
                classify_load_factor(load_factor),

            "unused_seats":
                calculate_unused_seats(
                    passengers,
                    seats,
                ),

            "unused_seats_pct":
                safe_percentage(
                    calculate_unused_seats(
                        passengers,
                        seats,
                    ),
                    seats,
                ),
        },

        "growth": {
            "passenger_growth_pct":
                passenger_growth,

            "seat_supply_growth_pct":
                seat_growth,

            "demand_supply_growth_gap_pp":
                growth_gap,

            "load_factor_change_pp":
                growth["load_factor"]["change_pp"],
        },

        "route_pressure": {
            "minimum_route_seats":
                min_route_seats,

            "high_load_threshold_pct":
                HIGH_LOAD_THRESHOLD,

            "very_high_load_threshold_pct":
                VERY_HIGH_LOAD_THRESHOLD,

            "analyzed_routes": (
                len(routes)
                if has_data else None
            ),

            "high_load_route_count": (
                len(high_load_routes)
                if has_data else None
            ),

            "very_high_load_route_count": (
                len(very_high_load_routes)
                if has_data else None
            ),

            "high_load_passengers": (
                high_load_passengers
                if has_data else None
            ),

            "high_load_passenger_share_pct":
                safe_percentage(
                    high_load_passengers,
                    passengers,
                ),

            "high_load_seat_share_pct":
                safe_percentage(
                    high_load_seats,
                    seats,
                ),

            "high_load_routes_with_positive_gap": (
                len(pressure_routes)
                if comparable else None
            ),

            "top_high_load_routes":
                high_load_routes[:top_n],

            "top_pressure_routes":
                pressure_routes[:top_n],
        },

        "unmet_demand": {
            "directly_measurable": False,

            "estimated_unserved_passengers": None,

            "estimated_unserved_flights": None,

            "pressure_indicators": indicators,

            "explanation": (
                "Available data measures observed "
                "passenger traffic and seat supply. "
                "True unmet demand cannot be "
                "quantified directly."
            ),
        },

        "data_quality": {
            **traffic["data_quality"],

            "growth_comparable": comparable,

            "route_analysis_passenger_coverage_pct":
                safe_percentage(
                    analyzed_passengers,
                    passengers,
                ),

            "route_analysis_seat_coverage_pct":
                safe_percentage(
                    analyzed_seats,
                    seats,
                ),
        },

        "source": "BTS T-100 Segment",

        "limitations": [
            "Observed passenger traffic is not "
            "equivalent to total market demand.",

            "Unused seats represent an aggregate "
            "seat balance, not verified bookable "
            "inventory or spare terminal capacity.",

            "High load factors do not prove "
            "unmet demand.",

            "Low airport-wide load factors can "
            "coexist with constrained individual "
            "routes or peak periods.",

            "Route-level monthly aggregates cannot "
            "identify individual sold-out flights.",

            "Routes below the minimum seat threshold "
            "are excluded from route pressure analysis.",

            "Routes with invalid passenger-to-seat "
            "relationships are excluded.",

            "Growth comparisons require complete "
            "airport-level monthly coverage.",

            "Thresholds are configurable analytical "
            "assumptions, not industry standards.",

            "Airport matching uses direct airport codes.",
        ],
    }