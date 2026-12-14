
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.airport import Airport

from app.analytics.periods import (
    trailing_months,
    get_latest_common_month,
    get_latest_complete_fiscal_year,
)

from app.analytics.traffic import get_airport_traffic
from app.analytics.growth import get_airport_growth
from app.analytics.congestion import get_airport_congestion

from app.analytics.connectivity import (
    get_airport_connectivity,
    get_airport_routes,
)

from app.analytics.demand import get_airport_demand

from app.analytics.forecasts import (
    get_airport_forecast,
    get_latest_forecast_version,
)

from app.analytics.forecast_validation import (
    build_forecast_validation,
    get_airport_forecast_validation,
)

from app.scoring.config import (
    FEATURE_NAMES,
    CURRENT_PERIOD_MONTHS,
    HISTORICAL_PERIOD_MONTHS,
    FORECAST_HORIZON_YEARS,
    MIN_ONTIME_METRIC_COVERAGE_PCT,
    MIN_ROUTE_ANALYSIS_COVERAGE_PCT,
    SCORING_MODEL_VERSION,
)


# =========================================================
# Generic helpers
# =========================================================

def calculate_demand_growth_pressure(
    passenger_growth,
    seat_growth,
):
    passenger_growth = clean_number(passenger_growth)
    seat_growth = clean_number(seat_growth)

    if passenger_growth is None or seat_growth is None:
        return None

    if passenger_growth <= 0:
        return 0.0

    return round(
        max(0.0, passenger_growth - seat_growth),
        4,
    )

def get_nested(data, *keys, default=None):

    current = data

    for key in keys:

        if not isinstance(current, dict):
            return default

        if key not in current:
            return default

        current = current[key]

    return current


def clean_number(value):

    if value is None:
        return None

    try:
        number = float(value)

    except (ValueError, TypeError):
        return None

    if not math.isfinite(number):
        return None

    return number


def percentage(numerator, denominator):

    numerator = clean_number(numerator)
    denominator = clean_number(denominator)

    if (
        numerator is None
        or denominator is None
        or denominator <= 0
    ):
        return None

    return round(
        numerator / denominator * 100,
        4,
    )


def percentage_growth(current, previous):

    current = clean_number(current)
    previous = clean_number(previous)

    if (
        current is None
        or previous is None
        or previous <= 0
        or current < 0
    ):
        return None

    return round(
        (current / previous - 1) * 100,
        4,
    )


def calculate_cagr(start, end, years):

    start = clean_number(start)
    end = clean_number(end)

    if (
        start is None
        or end is None
        or start <= 0
        or end < 0
        or years <= 0
    ):
        return None

    return round(
        ((end / start) ** (1 / years) - 1)
        * 100,
        4,
    )


def normalize_hub_type(value):

    value = str(value or "").strip().upper()

    if value in {"L", "M", "S", "N"}:
        return value

    return "Unclassified"


def get_coverage(data):

    quality = data.get("data_quality", {})

    coverage = quality.get("coverage")

    if isinstance(coverage, dict):
        return coverage

    # Support analytics modules that expose
    # coverage fields directly in data_quality.

    if "is_complete" in quality:
        return quality

    return {}


def has_complete_coverage(data):

    coverage = get_coverage(data)

    return coverage.get("is_complete") is True


def valid_load_factor(value):

    value = clean_number(value)

    if value is None or not 0 <= value <= 100:
        return None

    return value


# =========================================================
# Analysis periods
# =========================================================


def build_analysis_context(db: Session):

    latest_month = get_latest_common_month(db)

    current_period = trailing_months(
        latest_month,
        CURRENT_PERIOD_MONTHS,
    )

    previous_period = current_period.previous_year()

    historical_period = trailing_months(
        latest_month,
        HISTORICAL_PERIOD_MONTHS,
    )

    historical_baseline = trailing_months(
        latest_month.shift(-24),
        CURRENT_PERIOD_MONTHS,
    )

    forecast_version = get_latest_forecast_version(db)

    forecast_base_year = (
        get_latest_complete_fiscal_year(db)
    )

    return {
        "latest_month": latest_month,
        "current_period": current_period,
        "previous_period": previous_period,
        "historical_period": historical_period,
        "historical_baseline": historical_baseline,
        "historical_years_between": 2,
        "forecast_version": forecast_version,
        "forecast_base_year": forecast_base_year,
    }


# =========================================================
# Historical traffic features
# =========================================================


def extract_traffic_features(
    db: Session,
    airport_code: str,
    context: dict,
):

    current = get_airport_traffic(
        db,
        airport_code,
        context["current_period"],
    )

    baseline = get_airport_traffic(
        db,
        airport_code,
        context["historical_baseline"],
    )

    growth = get_airport_growth(
        db,
        airport_code,
        context["current_period"],
    )

    current_quality = current["data_quality"]
    baseline_quality = baseline["data_quality"]
    current_complete = current_quality["passenger_coverage"]["is_complete"]
    baseline_complete = baseline_quality["passenger_coverage"]["is_complete"]
    current_operations_complete = current_quality["operations_coverage"]["is_complete"]
    baseline_operations_complete = baseline_quality["operations_coverage"]["is_complete"]
    operations_comparable = current_operations_complete and baseline_operations_complete

    comparable = (
        get_nested(
            growth,
            "data_quality",
            "comparable",
        ) is True
    )

    passengers = get_nested(
        current, "passengers", "enplanements"
    )

    seats = get_nested(
        current, "seats", "outbound_available_seats"
    )

    operations = get_nested(
        current, "operations", "total_operations"
    )

    baseline_passengers = get_nested(
        baseline, "passengers", "enplanements"
    )

    baseline_seats = get_nested(
        baseline, "seats", "outbound_available_seats"
    )

    baseline_operations = get_nested(
        baseline, "operations", "total_operations"
    )

    historical_comparable = (
        current_complete and baseline_complete
    )

    years = context["historical_years_between"]

    features = {
        "enplanements": passengers if current_complete else None,
        "available_seats": seats if current_complete else None,
        "total_operations": operations if current_operations_complete else None,

        "seat_load_factor_pct": (
            valid_load_factor(
                percentage(passengers, seats)
            )
            if current_complete
            else None
        ),

        "passenger_cagr_pct": (
            calculate_cagr(
                baseline_passengers,
                passengers,
                years,
            )
            if historical_comparable
            else None
        ),

        "seat_cagr_pct": (
            calculate_cagr(
                baseline_seats,
                seats,
                years,
            )
            if historical_comparable
            else None
        ),

        "operations_cagr_pct": (
            calculate_cagr(
                baseline_operations,
                operations,
                years,
            )
            if operations_comparable
            else None
        ),

        "passenger_yoy_growth_pct": (
            get_nested(
                growth,
                "growth",
                "enplanements",
                "growth_pct",
            )
            if comparable
            else None
        ),

        "seat_yoy_growth_pct": (
            get_nested(
                growth,
                "growth",
                "available_seats",
                "growth_pct",
            )
            if comparable
            else None
        ),

        "demand_supply_gap_pp": (
            growth.get("demand_supply_growth_gap_pp")
            if comparable
            else None
        ),

        "load_factor_change_pp": (
            get_nested(
                growth,
                "load_factor",
                "change_pp",
            )
            if comparable
            else None
        ),
    }

    features["demand_growth_pressure_pp"] = (
        calculate_demand_growth_pressure(
            features["passenger_yoy_growth_pct"],
            features["seat_yoy_growth_pct"],
        )
    )

    quality = {
        "current_traffic_complete": has_complete_coverage(current),
        "current_passenger_complete": current_complete,
        "historical_passenger_comparable": historical_comparable,
        "historical_operations_comparable": operations_comparable,
        "current_operations_complete": current_operations_complete,
        "current_passenger_coverage": current_quality["passenger_coverage"],
        "historical_passenger_coverage": baseline_quality["passenger_coverage"],
        "historical_baseline_complete": baseline_complete,
        "historical_comparable": historical_comparable,
        "yoy_comparable": comparable,
        "current_coverage": get_coverage(current),
        "historical_coverage": get_coverage(baseline),
    }

    return features, quality


# =========================================================
# Congestion features
# =========================================================


def extract_congestion_features(
    db: Session,
    airport_code: str,
    context: dict,
):

    congestion = get_airport_congestion(
        db,
        airport_code,
        context["current_period"],
    )

    quality = congestion.get("data_quality", {})

    complete = has_complete_coverage(congestion)

    def reliable_metric(
        section,
        metric,
        coverage_key=None,
    ):

        if not complete:
            return None

        if coverage_key is not None:

            coverage = clean_number(
                quality.get(coverage_key)
            )

            if (
                coverage is None
                or coverage
                < MIN_ONTIME_METRIC_COVERAGE_PCT
            ):
                return None

        return get_nested(
            congestion,
            section,
            metric,
        )

    features = {
        "departure_delay_rate_pct": reliable_metric(
            "departures",
            "delay_rate_pct",
            "departure_delay_coverage_pct",
        ),

        "arrival_delay_rate_pct": reliable_metric(
            "arrivals",
            "delay_rate_pct",
            "arrival_delay_coverage_pct",
        ),

        "cancellation_rate_pct": reliable_metric(
            "departures",
            "cancellation_rate_pct",
        ),

        "average_taxi_out_minutes": reliable_metric(
            "departures",
            "average_taxi_out_minutes",
            "taxi_out_coverage_pct",
        ),

        "average_taxi_in_minutes": reliable_metric(
            "arrivals",
            "average_taxi_in_minutes",
            "taxi_in_coverage_pct",
        ),

        "nas_delay_share_pct": (
            get_nested(
                congestion,
                "delay_causes",
                "distribution",
                "nas",
                "share_pct",
            )
            if complete and (clean_number(quality.get("delay_cause_coverage_pct")) or 0) >= MIN_ONTIME_METRIC_COVERAGE_PCT
            else None
        ),
    }

    return features, {
        "congestion_complete": complete,
        "congestion_quality": quality,
    }


# =========================================================
# Connectivity features
# =========================================================


def extract_connectivity_features(
    db: Session,
    airport_code: str,
    context: dict,
):

    current = get_airport_connectivity(
        db,
        airport_code,
        context["current_period"],
    )

    previous = get_airport_connectivity(
        db,
        airport_code,
        context["previous_period"],
    )

    current_complete = has_complete_coverage(current)
    previous_complete = has_complete_coverage(previous)

    current_destinations = get_nested(
        current,
        "network",
        "unique_destinations",
    )

    previous_destinations = get_nested(
        previous,
        "network",
        "unique_destinations",
    )

    comparable = (
        current_complete and previous_complete
    )

    features = {
        "unique_destinations": current_destinations,

        "destination_growth_pct": (
            percentage_growth(
                current_destinations,
                previous_destinations,
            )
            if comparable
            else None
        ),

        "unique_airlines": get_nested(
            current,
            "network",
            "unique_airlines",
        ),

        "airline_hhi": (
            get_nested(
                current,
                "concentration",
                "airline_hhi",
            )
            if current_complete
            else None
        ),
    }

    return features, {
        "connectivity_complete": current_complete,
        "connectivity_comparable": comparable,
    }


# =========================================================
# Growing high-load routes
# =========================================================


def calculate_growing_high_load_share(
    current_routes,
    previous_routes,
    total_passengers,
    minimum_seats,
):

    previous_by_key = {
        (
            row["destination_airport_id"],
            row["segment_type"],
        ): row
        for row in previous_routes
    }

    growing_high_load_passengers = 0

    comparable_passengers = 0

    for route in current_routes:

        passengers = clean_number(
            route.get("passengers")
        )

        seats = clean_number(
            route.get("available_seats")
        )

        if (
            passengers is None
            or seats is None
            or seats < minimum_seats
            or passengers < 0
            or passengers > seats
        ):
            continue

        key = (
            route["destination_airport_id"],
            route["segment_type"],
        )

        previous = previous_by_key.get(key)

        if previous is None:
            continue

        previous_passengers = clean_number(
            previous.get("passengers")
        )

        previous_seats = clean_number(
            previous.get("available_seats")
        )

        if (
            previous_passengers is None
            or previous_seats is None
            or previous_passengers <= 0
            or previous_seats <= 0
            or previous_passengers > previous_seats
        ):
            continue

        passenger_growth = percentage_growth(
            passengers,
            previous_passengers,
        )

        seat_growth = percentage_growth(
            seats,
            previous_seats,
        )

        load_factor = percentage(
            passengers,
            seats,
        )

        comparable_passengers += passengers

        if (
            load_factor >= 85
            and passenger_growth > 0
            and passenger_growth > seat_growth
        ):
            growing_high_load_passengers += passengers

    coverage = percentage(
        comparable_passengers,
        total_passengers,
    )

    if (
        coverage is None
        or coverage < MIN_ROUTE_ANALYSIS_COVERAGE_PCT
    ):
        return None, coverage

    return (
        percentage(
            growing_high_load_passengers,
            total_passengers,
        ),
        coverage,
    )


# =========================================================
# Demand features
# =========================================================


def extract_demand_features(
    db: Session,
    airport_code: str,
    context: dict,
):

    demand = get_airport_demand(
        db,
        airport_code,
        context["current_period"],
    )

    quality = demand.get("data_quality", {})

    route_coverage = clean_number(
        quality.get(
            "route_analysis_passenger_coverage_pct"
        )
    )

    growth_comparable = (
        quality.get("growth_comparable") is True
    )

    route_coverage_valid = (
        route_coverage is not None
        and route_coverage
        >= MIN_ROUTE_ANALYSIS_COVERAGE_PCT
    )

    high_load_share = None
    growing_share = None
    comparable_route_coverage = None

    if (
        has_complete_coverage(demand)
        and route_coverage_valid
    ):

        high_load_share = get_nested(
            demand,
            "route_pressure",
            "high_load_passenger_share_pct",
        )

        if growth_comparable:

            current_routes = get_airport_routes(
                db,
                airport_code,
                context["current_period"],
            )

            previous_routes = get_airport_routes(
                db,
                airport_code,
                context["previous_period"],
            )

            total_passengers = get_nested(
                demand,
                "observed_demand",
                "passengers",
            )

            minimum_seats = get_nested(
                demand,
                "route_pressure",
                "minimum_route_seats",
                default=10000,
            )

            (
                growing_share,
                comparable_route_coverage,
            ) = calculate_growing_high_load_share(
                current_routes,
                previous_routes,
                total_passengers,
                minimum_seats,
            )

    features = {
        "high_load_passenger_share_pct": high_load_share,

        "growing_high_load_passenger_share_pct": (
            growing_share
        ),
    }

    return features, {
        "route_analysis_coverage_pct": route_coverage,
        "comparable_route_coverage_pct": (
            comparable_route_coverage
        ),
        "demand_growth_comparable": growth_comparable,
    }


# =========================================================
# Forecast features
# =========================================================


def extract_forecast_features(
    db: Session,
    airport_code: str,
    context: dict,
):

    forecast = get_airport_forecast(
        db,
        airport_code,
        base_year=context["forecast_base_year"],
        forecast_version=context["forecast_version"],
        horizons=(FORECAST_HORIZON_YEARS,),
    )

    projection = get_nested(
        forecast,
        "projections",
        f"{FORECAST_HORIZON_YEARS}_year",
        default={},
    )

    is_forecast = (
        projection.get("is_forecast") is True
    )

    def metric(name, field):

        if not is_forecast:
            return None

        return get_nested(
            projection,
            name,
            field,
        )

    features = {
        "forecast_passenger_cagr_5y_pct": metric(
            "total_enplanements",
            "cagr_pct",
        ),

        "forecast_operations_cagr_5y_pct": metric(
            "total_operations",
            "cagr_pct",
        ),

        "forecast_commercial_operations_cagr_5y_pct": metric(
            "commercial_operations",
            "cagr_pct",
        ),

        "forecast_passenger_absolute_growth_5y": metric(
            "total_enplanements",
            "absolute_change",
        ),
    }

    return features, {
        "forecast_available": is_forecast,
        "forecast_projection_complete": (
            projection.get("is_complete", False)
        ),
        "forecast_actual_baseline_complete": (
            get_nested(
                forecast,
                "actual_baseline",
                "is_complete",
                default=False,
            )
        ),
    }


# =========================================================
# Main feature extraction
# =========================================================


def extract_airport_features(
    db: Session,
    airport: Airport,
    context: dict,
    validation_report: dict | None = None,
):

    airport_code = airport.airport_code

    features = {
        name: None
        for name in FEATURE_NAMES
    }

    quality = {}

    extractors = (
        extract_traffic_features,
        extract_congestion_features,
        extract_connectivity_features,
        extract_demand_features,
        extract_forecast_features,
    )

    for extractor in extractors:

        extracted, extracted_quality = extractor(
            db,
            airport_code,
            context,
        )

        features.update(extracted)

        quality.update(extracted_quality)

    if not quality["current_passenger_complete"]:
        for name in ("high_load_passenger_share_pct", "growing_high_load_passenger_share_pct"):
            features[name] = None
    if not quality["yoy_comparable"]:
        features["growing_high_load_passenger_share_pct"] = None
        quality["demand_growth_comparable"] = False

    features = {
        key: clean_number(value)
        for key, value in features.items()
    }

    available_count = sum(
        value is not None
        for value in features.values()
    )

    quality["available_feature_count"] = (
        available_count
    )

    quality["total_feature_count"] = len(
        FEATURE_NAMES
    )

    quality["feature_availability_pct"] = percentage(
        available_count,
        len(FEATURE_NAMES),
    )

    validation = {}

    if validation_report is not None:

        validation = get_airport_forecast_validation(
            validation_report,
            airport_code,
        )

    return {
        "airport_code": airport_code,
        "airport_name": airport.name,
        "city": airport.city,
        "state_code": airport.state_code,
        "service_level": airport.service_level,

        "hub_type": normalize_hub_type(
            airport.hub_type
        ),

        "model_version": SCORING_MODEL_VERSION,

        "current_period": (
            context["current_period"].to_dict()
        ),

        "forecast_base_year": (
            context["forecast_base_year"]
        ),

        "forecast_version": (
            context["forecast_version"]
        ),

        "features": features,
        "data_quality": quality,
        "forecast_validation": validation,
    }


def get_all_airport_features(
    db: Session,
    airport_codes=None,
    include_validation=True,
    progress_callback=None,
):

    context = build_analysis_context(db)

    statement = select(Airport).order_by(
        Airport.airport_code
    )

    if airport_codes is not None:

        airport_codes = [
            code.strip().upper()
            for code in airport_codes
        ]

        statement = statement.where(
            Airport.airport_code.in_(airport_codes)
        )

    airports = db.execute(
        statement
    ).scalars().all()

    validation_report = None

    if (
        include_validation
        and context["forecast_version"] is not None
        and context["forecast_base_year"]
        > context["forecast_version"]
    ):

        validation_report = build_forecast_validation(
            db,
            forecast_version=context["forecast_version"],
            validation_year=context["forecast_base_year"],
        )

    results = []

    for index, airport in enumerate(airports, start=1):

        result = extract_airport_features(
            db,
            airport,
            context,
            validation_report,
        )

        results.append(result)

        if progress_callback is not None:

            progress_callback(
                index,
                len(airports),
                airport.airport_code,
            )

    return results
