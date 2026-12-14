from sqlalchemy.orm import Session

from app.analytics.periods import Period, full_year
from app.analytics.traffic import get_airport_traffic


def percentage_growth(
    current: int | float | None,
    previous: int | float | None,
) -> float | None:

    if current is None or previous is None:
        return None

    if previous <= 0:
        return None

    return round(
        (current - previous) / previous * 100,
        2,
    )


def percentage_point_change(
    current: float | None,
    previous: float | None,
) -> float | None:

    if current is None or previous is None:
        return None

    return round(current - previous, 2)


def calculate_cagr(
    start_value: int | float | None,
    end_value: int | float | None,
    years: int,
) -> float | None:

    if start_value is None or end_value is None:
        return None

    if start_value <= 0 or end_value < 0:
        return None

    if years <= 0:
        return None

    return round(
        ((end_value / start_value) ** (1 / years) - 1)
        * 100,
        2,
    )


def extract_growth_metrics(traffic: dict) -> dict:

    return {
        "enplanements":
            traffic["passengers"]["enplanements"],

        "arriving_passengers":
            traffic["passengers"]["arriving_passengers"],

        "total_passenger_movements":
            traffic["passengers"]["total_passenger_movements"],

        "domestic_enplanements":
            traffic["passengers"]["domestic_enplanements"],

        "international_enplanements":
            traffic["passengers"]["international_enplanements"],

        "available_seats":
            traffic["seats"]["outbound_available_seats"],

        "total_operations":
            traffic["operations"]["total_operations"],

        "passenger_departures":
            traffic["operations"]["passenger_departures"],

        "cargo_departures":
            traffic["operations"]["cargo_departures"],
    }


METRIC_COVERAGE = {
    "enplanements": ("passenger_coverage",),
    "available_seats": ("passenger_coverage",),
    "domestic_enplanements": ("passenger_coverage",),
    "international_enplanements": ("passenger_coverage",),
    "arriving_passengers": ("arriving_passenger_coverage",),
    "total_passenger_movements": (
        "passenger_coverage", "arriving_passenger_coverage",
    ),
    "total_operations": ("operations_coverage",),
    "passenger_departures": ("passenger_coverage",),
    "cargo_departures": ("outbound_coverage",),
}


def metric_complete(quality, metric):
    return all(
        quality[key]["is_complete"]
        for key in METRIC_COVERAGE[metric]
    )


def get_airport_growth(
    db: Session,
    airport_code: str,
    period: Period,
) -> dict:

    airport_code = airport_code.strip().upper()

    previous_period = period.previous_year()

    current = get_airport_traffic(
        db,
        airport_code,
        period,
    )

    previous = get_airport_traffic(
        db,
        airport_code,
        previous_period,
    )

    current_metrics = extract_growth_metrics(current)

    previous_metrics = extract_growth_metrics(previous)

    comparable = (
        current["data_quality"]["is_complete"]
        and previous["data_quality"]["is_complete"]
        and current["data_quality"]["has_data"]
        and previous["data_quality"]["has_data"]
    )

    metric_comparability = {
        metric: all(metric_complete(t["data_quality"], metric)
                    for t in (current, previous))
        for metric in current_metrics
    }
    passenger_comparable = metric_comparability["enplanements"]
    growth = {}

    for metric in current_metrics:

        current_value = current_metrics[metric]
        previous_value = previous_metrics[metric]

        growth[metric] = {

            "current": current_value,

            "previous": previous_value,

            "absolute_change": (
                current_value - previous_value
                if metric_comparability[metric]
                and current_value is not None
                and previous_value is not None
                else None
            ),

            "growth_pct": (
                percentage_growth(
                    current_value,
                    previous_value,
                )
                if metric_comparability[metric]
                else None
            ),
        }

    current_load_factor = (
        current["seats"]["seat_load_factor_pct"]
    )

    previous_load_factor = (
        previous["seats"]["seat_load_factor_pct"]
    )

    passenger_growth = growth[
        "enplanements"
    ]["growth_pct"]

    seat_growth = growth[
        "available_seats"
    ]["growth_pct"]

    demand_supply_gap = percentage_point_change(
        passenger_growth,
        seat_growth,
    )

    return {

        "airport_code": airport_code,

        "current_period": period.to_dict(),

        "previous_period": previous_period.to_dict(),

        "growth": growth,

        "load_factor": {

            "current_pct": current_load_factor,

            "previous_pct": previous_load_factor,

            "change_pp": (
                percentage_point_change(
                    current_load_factor,
                    previous_load_factor,
                )
                if passenger_comparable
                else None
            ),
        },

        "demand_supply_growth_gap_pp": (
            demand_supply_gap
        ),

        "data_quality": {

            "comparable": passenger_comparable,
            "traffic_comparable": comparable,
            "metric_comparability": metric_comparability,

            "current": current["data_quality"],

            "previous": previous["data_quality"],
        },

        "source": "BTS T-100 Segment",

        "limitations": [

            "Growth compares equivalent calendar months.",

            "Growth is unavailable when the baseline "
            "is zero or missing.",

            "Growth is suppressed when observed monthly "
            "coverage is incomplete.",

            "Passenger growth measures observed traffic, "
            "not total latent demand.",

            "Demand-supply growth gap is a proxy, "
            "not a direct measure of unmet demand.",

            "Airport matching uses direct airport codes.",
        ],
    }


def get_airport_historical_growth(
    db: Session,
    airport_code: str,
    start_year: int,
    end_year: int,
) -> dict:

    if start_year >= end_year:
        raise ValueError(
            "Start year must precede end year"
        )

    airport_code = airport_code.strip().upper()

    history = []

    for year in range(start_year, end_year + 1):

        traffic = get_airport_traffic(
            db,
            airport_code,
            full_year(year),
        )

        history.append({

            "year": year,
            "metric_completeness": {
                metric: metric_complete(traffic["data_quality"], metric)
                for metric in METRIC_COVERAGE
            },

            **extract_growth_metrics(traffic),

            "seat_load_factor_pct":
                traffic["seats"]["seat_load_factor_pct"],

            "is_complete":
                traffic["data_quality"]["is_complete"],

            "coverage_pct":
                traffic["data_quality"]["coverage_pct"],
        })

    complete = all(
        item["is_complete"]
        for item in history
    )

    first = history[0]
    last = history[-1]

    cagr = {}

    for metric in (
        "enplanements",
        "available_seats",
        "total_operations",
        "passenger_departures",
        "cargo_departures",
    ):

        cagr[metric] = (

            calculate_cagr(
                first[metric],
                last[metric],
                end_year - start_year,
            )

            if all(item["metric_completeness"][metric] for item in history)
            else None
        )

    return {

        "airport_code": airport_code,

        "start_year": start_year,

        "end_year": end_year,

        "history": history,

        "cagr_pct": cagr,

        "data_quality": {
            "is_complete": complete,
        },

        "source": "BTS T-100 Segment",

        "limitations": [

            "CAGR uses complete calendar years.",

            "CAGR measures endpoint growth and does not "
            "describe volatility between years.",

            "Monthly coverage does not guarantee "
            "complete carrier reporting.",
        ],
    }