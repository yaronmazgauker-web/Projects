from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.airport_monthly_performance import (
    AirportMonthlyPerformance,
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


SUM_FIELDS = (

    "scheduled_departures",
    "performed_departures",
    "cancelled_departures",
    "diverted_departures",

    "scheduled_arrivals",
    "performed_arrivals",
    "cancelled_arrivals",
    "diverted_arrivals",

    "delayed_departures",
    "departure_delay_minutes",
    "departure_delay_count",
    "departure_delay_indicator_count",

    "delayed_arrivals",
    "arrival_delay_minutes",
    "arrival_delay_count",
    "arrival_delay_indicator_count",

    "taxi_out_minutes",
    "taxi_out_count",
    "taxi_in_minutes",
    "taxi_in_count",

    "carrier_delay_minutes",
    "weather_delay_minutes",
    "nas_delay_minutes",
    "security_delay_minutes",
    "late_aircraft_delay_minutes",
    "delay_cause_count",

    "carrier_cancellations",
    "weather_cancellations",
    "nas_cancellations",
    "security_cancellations",
    "unknown_cancellations",
)


def safe_average(
    numerator: int | float | None,
    denominator: int | float | None,
) -> float | None:

    if numerator is None or denominator is None:
        return None

    if denominator <= 0:
        return None

    return round(numerator / denominator, 2)


def calculate_distribution(
    values: dict,
) -> dict:

    if any(value is None for value in values.values()):

        return {
            name: {
                "value": value,
                "share_pct": None,
            }
            for name, value in values.items()
        }

    total = sum(values.values())

    return {

        name: {

            "value": value,

            "share_pct": safe_percentage(
                value,
                total,
            ),
        }

        for name, value in values.items()
    }


def get_airport_congestion(
    db: Session,
    airport_code: str,
    period: Period,
) -> dict:

    airport_code = airport_code.strip().upper()

    performance = AirportMonthlyPerformance

    conditions = (

        performance.airport_code == airport_code,

        period_filter(
            performance.year,
            performance.month,
            period,
        ),
    )

    stmt = select(

        func.count().label("records"),

        *[
            func.sum(
                getattr(performance, field)
            ).label(field)

            for field in SUM_FIELDS
        ],

    ).where(*conditions)

    row = db.execute(stmt).mappings().one()

    totals = {

        field: optional_int(row[field])

        for field in SUM_FIELDS
    }

    coverage_stmt = (

        select(
            performance.year,
            performance.month,
        )

        .where(*conditions)

        .distinct()
    )

    available_months = {

        YearMonth(year, month)

        for year, month in db.execute(
            coverage_stmt
        ).all()
    }

    coverage = validate_period_coverage(
        period,
        available_months,
    )

    delay_causes = {

        "carrier": totals["carrier_delay_minutes"],

        "weather": totals["weather_delay_minutes"],

        "nas": totals["nas_delay_minutes"],

        "security": totals["security_delay_minutes"],

        "late_aircraft":
            totals["late_aircraft_delay_minutes"],
    }

    cancellation_causes = {

        "carrier": totals["carrier_cancellations"],

        "weather": totals["weather_cancellations"],

        "nas": totals["nas_cancellations"],

        "security": totals["security_cancellations"],

        "unknown": totals["unknown_cancellations"],
    }

    return {

        "airport_code": airport_code,

        "period": period.to_dict(),

        "departures": {

            "scheduled":
                totals["scheduled_departures"],

            "performed":
                totals["performed_departures"],

            "cancelled":
                totals["cancelled_departures"],

            "diverted":
                totals["diverted_departures"],

            "delayed":
                totals["delayed_departures"],

            "delay_rate_pct": safe_percentage(

                totals["delayed_departures"],

                totals["departure_delay_indicator_count"],
            ),

            "cancellation_rate_pct": safe_percentage(

                totals["cancelled_departures"],

                totals["scheduled_departures"],
            ),

            "diversion_rate_pct": safe_percentage(

                totals["diverted_departures"],

                totals["scheduled_departures"],
            ),

            "average_delay_minutes": safe_average(

                totals["departure_delay_minutes"],

                totals["departure_delay_count"],
            ),

            "average_taxi_out_minutes": safe_average(

                totals["taxi_out_minutes"],

                totals["taxi_out_count"],
            ),
        },

        "arrivals": {

            "scheduled":
                totals["scheduled_arrivals"],

            "performed":
                totals["performed_arrivals"],

            "cancelled":
                totals["cancelled_arrivals"],

            "diverted":
                totals["diverted_arrivals"],

            "delayed":
                totals["delayed_arrivals"],

            "delay_rate_pct": safe_percentage(

                totals["delayed_arrivals"],

                totals["arrival_delay_indicator_count"],
            ),

            "cancellation_rate_pct": safe_percentage(

                totals["cancelled_arrivals"],

                totals["scheduled_arrivals"],
            ),

            "diversion_rate_pct": safe_percentage(

                totals["diverted_arrivals"],

                totals["scheduled_arrivals"],
            ),

            "average_delay_minutes": safe_average(

                totals["arrival_delay_minutes"],

                totals["arrival_delay_count"],
            ),

            "average_taxi_in_minutes": safe_average(

                totals["taxi_in_minutes"],

                totals["taxi_in_count"],
            ),
        },

        "delay_causes": {

            "unit": "minutes",

            "scope": "arrivals",

            "distribution": calculate_distribution(
                delay_causes
            ),
        },

        "cancellation_causes": {

            "unit": "flights",

            "scope": "departures",

            "distribution": calculate_distribution(
                cancellation_causes
            ),
        },

        "data_quality": {

            **coverage,

            "records": row["records"],

            "has_data": row["records"] > 0,

            "departure_delay_coverage_pct":
                safe_percentage(

                    totals[
                        "departure_delay_indicator_count"
                    ],

                    totals["performed_departures"],
                ),

            "arrival_delay_coverage_pct":
                safe_percentage(

                    totals[
                        "arrival_delay_indicator_count"
                    ],

                    totals["performed_arrivals"],
                ),

            "taxi_out_coverage_pct":
                safe_percentage(

                    totals["taxi_out_count"],

                    totals["performed_departures"],
                ),

            "taxi_in_coverage_pct":
                safe_percentage(

                    totals["taxi_in_count"],

                    totals["performed_arrivals"],
                ),

            "delay_cause_coverage_pct":
                safe_percentage(

                    totals["delay_cause_count"],

                    totals["delayed_arrivals"],
                ),
        },

        "source": "BTS On-Time Performance",

        "limitations": [

            "Covers reporting domestic carriers, "
            "not all airport operations.",

            "A delayed flight is defined as a flight "
            "at least 15 minutes late.",

            "Average delay uses non-negative delay "
            "minutes across valid observations.",

            "Arrival delay metrics exclude diverted "
            "flights under the ingestion methodology.",

            "Arrival counts refer to the scheduled "
            "destination, not alternate airports.",

            "Delay cause shares refer to classified "
            "delay minutes, not numbers of flights.",

            "Taxi times and delays are congestion proxies, "
            "not direct runway capacity measurements.",

            "NAS delays do not necessarily indicate "
            "airport infrastructure constraints.",

            "Airport matching uses direct airport codes.",
        ],
    }


def compare_airport_congestion(
    db: Session,
    airport_codes: list[str],
    period: Period,
) -> dict:

    codes = list(dict.fromkeys(

        code.strip().upper()

        for code in airport_codes

        if code.strip()
    ))

    if len(codes) < 2:

        raise ValueError(
            "At least two distinct airports are required"
        )

    results = [

        get_airport_congestion(
            db,
            code,
            period,
        )

        for code in codes
    ]

    comparable = all(

        result["data_quality"]["is_complete"]

        and result["data_quality"]["has_data"]

        for result in results
    )

    return {

        "period": period.to_dict(),

        "airport_count": len(results),

        "airports": results,

        "data_quality": {

            "comparable": comparable,
        },

        "limitations": [

            "Airports are compared over the same period.",

            "Differences may reflect carrier mix, weather, "
            "traffic patterns and reporting coverage.",

            "Higher delays do not necessarily imply "
            "insufficient infrastructure capacity.",
        ],
    }