from sqlalchemy import func, select
from sqlalchemy.orm import Session
from decimal import Decimal
from app.models.airport_route_monthly import (
    AirportRouteMonthly,
)

from app.analytics.periods import (
    Period,
    YearMonth,
    period_filter,
    validate_period_coverage,
)


PASSENGER_CLASSES = ("F", "G")
CARGO_CLASSES = ("L", "P")


def safe_percentage(
    numerator: int | float | Decimal | None,
    denominator: int | float | Decimal | None,
) -> float | None:

    if numerator is None or denominator is None:
        return None

    if denominator <= 0:
        return None

    return round(
        float(numerator) / float(denominator) * 100,
        2,
    )


def optional_int(value) -> int | None:

    return int(value) if value is not None else None


def optional_sum(*values) -> int | None:

    if any(value is None for value in values):
        return None

    return sum(values)


def get_airport_traffic(
    db: Session,
    airport_code: str,
    period: Period,
) -> dict:

    airport_code = airport_code.strip().upper()

    route = AirportRouteMonthly

    period_condition = period_filter(
        route.year,
        route.month,
        period,
    )

    passenger_condition = route.service_class.in_(
        PASSENGER_CLASSES
    )

    cargo_condition = route.service_class.in_(
        CARGO_CLASSES
    )

    # Outbound traffic

    outbound_stmt = select(

        func.count().label("records"),

        func.sum(route.passengers)
        .filter(passenger_condition)
        .label("enplanements"),

        func.sum(route.available_seats)
        .filter(passenger_condition)
        .label("available_seats"),

        func.sum(route.departures_performed)
        .filter(passenger_condition)
        .label("passenger_departures"),

        func.sum(route.departures_performed)
        .filter(cargo_condition)
        .label("cargo_departures"),

        func.sum(route.departures_performed)
        .label("total_departures"),

        func.sum(route.passengers)
        .filter(
            passenger_condition,
            route.segment_type == "domestic",
        )
        .label("domestic_enplanements"),

        func.sum(route.passengers)
        .filter(
            passenger_condition,
            route.segment_type == "international",
        )
        .label("international_enplanements"),

    ).where(
        route.origin_airport == airport_code,
        period_condition,
    )

    outbound = (
        db.execute(outbound_stmt)
        .mappings()
        .one()
    )

    # Inbound traffic

    inbound_stmt = select(

        func.count().label("records"),

        func.sum(route.passengers)
        .filter(passenger_condition)
        .label("arriving_passengers"),

        func.sum(route.departures_performed)
        .filter(passenger_condition)
        .label("passenger_arrivals"),

        func.sum(route.departures_performed)
        .filter(cargo_condition)
        .label("cargo_arrivals"),

        func.sum(route.departures_performed)
        .label("total_arrivals"),

    ).where(
        route.destination_airport == airport_code,
        period_condition,
    )

    inbound = (
        db.execute(inbound_stmt)
        .mappings()
        .one()
    )

    # Observed monthly coverage by direction and service class.
    def observed_months(*conditions):
        statement = select(route.year, route.month).where(
            period_condition, *conditions
        ).distinct()
        return {YearMonth(y, m) for y, m in db.execute(statement).all()}

    origin = route.origin_airport == airport_code
    destination = route.destination_airport == airport_code
    outbound_months = observed_months(origin)
    inbound_months = observed_months(destination)
    passenger_months = observed_months(origin, passenger_condition)
    arriving_months = observed_months(destination, passenger_condition)

    def cover(months):
        return validate_period_coverage(period, months)

    coverage = cover(outbound_months | inbound_months)
    passenger_coverage = cover(passenger_months)
    arriving_passenger_coverage = cover(arriving_months)
    operations_coverage = cover(outbound_months & inbound_months)
    outbound_coverage = cover(outbound_months)

    enplanements = optional_int(
        outbound["enplanements"]
    )

    available_seats = optional_int(
        outbound["available_seats"]
    )

    arriving_passengers = optional_int(
        inbound["arriving_passengers"]
    )

    total_departures = optional_int(
        outbound["total_departures"]
    )

    total_arrivals = optional_int(
        inbound["total_arrivals"]
    )

    passenger_departures = optional_int(
        outbound["passenger_departures"]
    )

    return {

        "airport_code": airport_code,

        "period": period.to_dict(),

        "passengers": {

            "enplanements": enplanements,

            "arriving_passengers": arriving_passengers,

            "total_passenger_movements": optional_sum(
                enplanements,
                arriving_passengers,
            ),

            "domestic_enplanements": optional_int(
                outbound["domestic_enplanements"]
            ),

            "international_enplanements": optional_int(
                outbound["international_enplanements"]
            ),
        },

        "seats": {

            "outbound_available_seats": available_seats,

            "seat_load_factor_pct": safe_percentage(
                enplanements,
                available_seats,
            ),
        },

        "operations": {

            "total_departures": total_departures,

            "total_arrivals": total_arrivals,

            "total_operations": optional_sum(
                total_departures,
                total_arrivals,
            ),

            "passenger_departures": passenger_departures,

            "passenger_arrivals": optional_int(
                inbound["passenger_arrivals"]
            ),

            "cargo_departures": optional_int(
                outbound["cargo_departures"]
            ),

            "cargo_arrivals": optional_int(
                inbound["cargo_arrivals"]
            ),
        },

        "data_quality": {

            **coverage,
            "passenger_coverage": passenger_coverage,
            "arriving_passenger_coverage": arriving_passenger_coverage,
            "operations_coverage": operations_coverage,
            "outbound_coverage": outbound_coverage,

            "outbound_records": outbound["records"],

            "inbound_records": inbound["records"],

            "has_data": bool(
                outbound["records"]
                or inbound["records"]
            ),
        },

        "source": "BTS T-100 Segment",

        "limitations": [

            "Airport matching uses direct airport codes.",

            "Passenger metrics include service classes F and G.",

            "Passenger movements are segment counts, "
            "not unique travelers.",

            "Operations represent reported T-100 flights, "
            "not all airport activity.",

            "Monthly coverage indicates observed records, "
            "not verified reporting completeness.",

            "Seat load factor is not distance-weighted.",

            "T-100 scheduled departure counts are not used "
            "for reliability metrics due to reporting "
            "inconsistencies across service classes and "
            "domestic/international segments. "
            "Reliability metrics are derived from BTS On-Time.",
        ],
    }