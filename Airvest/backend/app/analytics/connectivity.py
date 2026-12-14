from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.airport_route_monthly import (
    AirportRouteMonthly,
)

from app.analytics.periods import (
    Period,
    YearMonth,
    period_filter,
    validate_period_coverage,
)

from app.analytics.traffic import (
    safe_percentage,
    optional_int,
)


SHORT_HAUL_MAX_MILES = 1000
LONG_HAUL_THRESHOLD_MILES = 2500

PASSENGER_SERVICE_CLASSES = ("F", "G")


def calculate_hhi(
    volumes: list[int],
) -> float | None:

    total = sum(volumes)

    if total <= 0:
        return None

    return round(
        sum(
            (100 * volume / total) ** 2
            for volume in volumes
        ),
        2,
    )


def get_passenger_conditions(
    airport_code: str,
    period: Period,
) -> tuple:

    route = AirportRouteMonthly

    return (
        route.origin_airport == airport_code,
        route.service_class.in_(
            PASSENGER_SERVICE_CLASSES
        ),
        route.departures_performed > 0,
        period_filter(
            route.year,
            route.month,
            period,
        ),
    )


def get_connectivity_coverage(
    db: Session,
    conditions: tuple,
    period: Period,
) -> dict:

    route = AirportRouteMonthly

    stmt = (
        select(route.year, route.month)
        .where(*conditions)
        .distinct()
    )

    available_months = {
        YearMonth(year, month)
        for year, month in db.execute(stmt).all()
    }

    return {
        **validate_period_coverage(
            period,
            available_months,
        ),
        "has_data": bool(available_months),
    }


def get_airport_routes(
    db: Session,
    airport_code: str,
    period: Period,
) -> list[dict]:

    airport_code = airport_code.strip().upper()

    route = AirportRouteMonthly

    conditions = get_passenger_conditions(
        airport_code,
        period,
    )

    stmt = (
        select(
            route.destination_airport_id,
            func.max(
                route.destination_airport
            ).label("destination_airport"),

            route.segment_type,

            func.sum(
                route.passengers
            ).label("passengers"),

            func.sum(
                route.available_seats
            ).label("available_seats"),

            func.sum(
                route.departures_performed
            ).label("departures"),

            func.sum(
                route.distance
                * route.departures_performed
            ).filter(
                route.distance > 0
            ).label("weighted_distance"),

            func.sum(
                route.departures_performed
            ).filter(
                route.distance > 0
            ).label("valid_distance_departures"),

            func.count(
                func.distinct(route.airline_id)
            ).label("airline_count"),
        )
        .where(
            *conditions,
            route.origin_airport_id
            != route.destination_airport_id,
        )
        .group_by(
            route.destination_airport_id,
            route.segment_type,
        )
        .order_by(
            func.sum(route.passengers).desc(),
            route.destination_airport_id,
            route.segment_type,
        )
    )

    rows = db.execute(stmt).mappings().all()

    results = []

    for row in rows:

        passengers = int(row["passengers"])
        seats = int(row["available_seats"])
        departures = int(row["departures"])

        valid_departures = (
            row["valid_distance_departures"] or 0
        )

        average_distance = (
            round(
                float(row["weighted_distance"])
                / valid_departures,
                2,
            )
            if valid_departures > 0
            else None
        )

        results.append({
            "destination_airport_id":
                row["destination_airport_id"],

            "destination_airport":
                row["destination_airport"],

            "segment_type":
                row["segment_type"],

            "passengers": passengers,

            "available_seats": seats,

            "departures": departures,

            "average_distance_miles":
                average_distance,

            "airline_count":
                row["airline_count"],

            "seat_load_factor_pct":
                safe_percentage(
                    passengers,
                    seats,
                ),
        })

    return results


def get_airport_airlines(
    db: Session,
    airport_code: str,
    period: Period,
) -> list[dict]:

    airport_code = airport_code.strip().upper()

    route = AirportRouteMonthly

    conditions = get_passenger_conditions(
        airport_code,
        period,
    )

    stmt = (
        select(
            route.airline_id,

            func.max(
                route.carrier
            ).label("carrier"),

            func.max(
                route.carrier_name
            ).label("carrier_name"),

            func.sum(
                route.passengers
            ).label("passengers"),

            func.sum(
                route.available_seats
            ).label("available_seats"),

            func.sum(
                route.departures_performed
            ).label("departures"),

            func.count(
                func.distinct(
                    route.destination_airport_id
                )
            ).label("destination_count"),
        )
        .where(
            *conditions,
            route.origin_airport_id
            != route.destination_airport_id,
        )
        .group_by(route.airline_id)
        .order_by(
            func.sum(route.passengers).desc(),
            route.airline_id,
        )
    )

    rows = db.execute(stmt).mappings().all()

    total_passengers = sum(
        row["passengers"]
        for row in rows
    )

    return [
        {
            "airline_id": row["airline_id"],
            "carrier": row["carrier"],
            "carrier_name": row["carrier_name"],

            "passengers": int(row["passengers"]),

            "available_seats":
                int(row["available_seats"]),

            "departures": int(row["departures"]),

            "destination_count":
                row["destination_count"],

            "passenger_market_share_pct":
                safe_percentage(
                    row["passengers"],
                    total_passengers,
                ),

            "seat_load_factor_pct":
                safe_percentage(
                    row["passengers"],
                    row["available_seats"],
                ),
        }

        for row in rows
    ]


def get_flight_distance_distribution(
    db: Session,
    airport_code: str,
    period: Period,
    long_haul_threshold: float = (
        LONG_HAUL_THRESHOLD_MILES
    ),
) -> dict:

    if long_haul_threshold <= SHORT_HAUL_MAX_MILES:
        raise ValueError(
            "Long-haul threshold must exceed "
            "the short-haul threshold"
        )

    airport_code = airport_code.strip().upper()

    route = AirportRouteMonthly

    conditions = get_passenger_conditions(
        airport_code,
        period,
    )

    valid_distance = route.distance > 0

    short_haul = (
        valid_distance
        & (route.distance <= SHORT_HAUL_MAX_MILES)
    )

    medium_haul = (
        (route.distance > SHORT_HAUL_MAX_MILES)
        & (route.distance <= long_haul_threshold)
    )

    long_haul = (
        route.distance > long_haul_threshold
    )

    stmt = select(

        func.sum(
            route.departures_performed
        ).label("total_departures"),

        func.sum(
            route.departures_performed
        ).filter(
            valid_distance
        ).label("valid_departures"),

        func.sum(
            route.departures_performed
        ).filter(
            short_haul
        ).label("short_haul"),

        func.sum(
            route.departures_performed
        ).filter(
            medium_haul
        ).label("medium_haul"),

        func.sum(
            route.departures_performed
        ).filter(
            long_haul
        ).label("long_haul"),

        func.sum(
            route.distance
            * route.departures_performed
        ).filter(
            valid_distance
        ).label("weighted_distance"),

    ).where(*conditions)

    row = db.execute(stmt).mappings().one()

    total = optional_int(row["total_departures"])

    valid = optional_int(row["valid_departures"])

    if total is not None:
        valid = valid or 0

    distribution = {}

    for category in (
        "short_haul",
        "medium_haul",
        "long_haul",
    ):

        count = (
            int(row[category] or 0)
            if total is not None
            else None
        )

        distribution[category] = {
            "departures": count,

            "share_pct": safe_percentage(
                count,
                valid,
            ),
        }

    return {
        "airport_code": airport_code,

        "period": period.to_dict(),

        "distance_unit": "miles",

        "short_haul_max_miles":
            SHORT_HAUL_MAX_MILES,

        "long_haul_threshold_miles":
            long_haul_threshold,

        "total_passenger_departures": total,

        "valid_distance_departures": valid,

        "excluded_departures": (
            total - valid
            if total is not None
            and valid is not None
            else None
        ),

        "average_distance_miles": (
            round(
                float(row["weighted_distance"])
                / valid,
                2,
            )
            if valid
            else None
        ),

        "distribution": distribution,

        "long_haul_percentage":
            distribution["long_haul"]["share_pct"],

        "data_quality": {
            **get_connectivity_coverage(
                db,
                conditions,
                period,
            ),

            "distance_coverage_pct":
                safe_percentage(valid, total),
        },

        "source": "BTS T-100 Segment",

        "limitations": [
            "Includes scheduled and non-scheduled "
            "passenger services (F and G).",

            "Excludes cargo services.",

            "Flights with missing or non-positive "
            "distances are excluded from distance "
            "percentages.",

            "Long-haul means strictly greater than "
            "the selected distance threshold.",

            "Distance is weighted by performed "
            "departures, not passenger counts.",
        ],
    }


def get_airport_connectivity(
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

    routes = get_airport_routes(
        db,
        airport_code,
        period,
    )

    airlines = get_airport_airlines(
        db,
        airport_code,
        period,
    )

    distances = get_flight_distance_distribution(
        db,
        airport_code,
        period,
    )

    destination_volumes = {}

    for route in routes:

        destination_id = route[
            "destination_airport_id"
        ]

        destination_volumes[destination_id] = (
            destination_volumes.get(
                destination_id, 0
            )
            + route["passengers"]
        )

    domestic_destinations = {
        route["destination_airport_id"]
        for route in routes
        if route["segment_type"] == "domestic"
    }

    international_destinations = {
        route["destination_airport_id"]
        for route in routes
        if route["segment_type"] == "international"
    }

    airline_hhi = calculate_hhi([
        airline["passengers"]
        for airline in airlines
    ])

    destination_hhi = calculate_hhi(
        list(destination_volumes.values())
    )

    has_data = distances[
        "data_quality"
    ]["has_data"]

    return {
        "airport_code": airport_code,

        "period": period.to_dict(),

        "network": {
            "unique_destinations": (
                len(destination_volumes)
                if has_data else None
            ),

            "domestic_destinations": (
                len(domestic_destinations)
                if has_data else None
            ),

            "international_destinations": (
                len(international_destinations)
                if has_data else None
            ),

            "unique_airlines": (
                len(airlines)
                if has_data else None
            ),
        },

        "concentration": {
            "airline_hhi": airline_hhi,

            "destination_hhi": destination_hhi,

            "largest_airline_share_pct": (
                airlines[0][
                    "passenger_market_share_pct"
                ]
                if airlines
                else None
            ),
        },

        "flight_distances": distances,

        "top_routes": routes[:top_n],

        "top_airlines": airlines[:top_n],

        "data_quality": distances["data_quality"],

        "source": "BTS T-100 Segment",

        "limitations": [
            "Connectivity includes observed direct "
            "passenger flight segments.",

            "Self-loop routes are excluded from "
            "network and concentration metrics.",

            "Airlines and destinations are grouped "
            "using BTS identifiers.",

            "Displayed codes use a representative "
            "code when multiple codes exist.",

            "HHI is weighted by passenger volume.",

            "Direct segments do not represent "
            "complete passenger itineraries.",

            "Airport matching uses direct "
            "airport codes.",
        ],
    }