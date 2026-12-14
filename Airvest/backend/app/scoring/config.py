
SCORING_MODEL_VERSION = "1.0.0"

# ============================================================
# Analysis periods
# ============================================================

CURRENT_PERIOD_MONTHS = 12
HISTORICAL_PERIOD_MONTHS = 36
FORECAST_HORIZON_YEARS = 5


# ============================================================
# Data quality thresholds
# ============================================================

MIN_METRIC_COVERAGE_PCT = 70.0
HIGH_METRIC_COVERAGE_PCT = 85.0

MIN_PEER_GROUP_SIZE = 10

MIN_ONTIME_METRIC_COVERAGE_PCT = 90.0
MIN_ROUTE_ANALYSIS_COVERAGE_PCT = 80.0


# ============================================================
# Peer groups
# ============================================================

HUB_GROUPS = {
    "L": "Large Hub",
    "M": "Medium Hub",
    "S": "Small Hub",
    "N": "Non-Hub",
    "Unclassified": "Unclassified",
}


# ============================================================
# Available features
# ============================================================

FEATURE_NAMES = (
    "enplanements",
    "available_seats",
    "seat_load_factor_pct",
    "passenger_cagr_pct",
    "seat_cagr_pct",
    "operations_cagr_pct",
    "passenger_yoy_growth_pct",
    "seat_yoy_growth_pct",
    "demand_supply_gap_pp",
    "demand_growth_pressure_pp",
    "load_factor_change_pp",
    "total_operations",
    "departure_delay_rate_pct",
    "arrival_delay_rate_pct",
    "cancellation_rate_pct",
    "average_taxi_out_minutes",
    "average_taxi_in_minutes",
    "nas_delay_share_pct",
    "unique_destinations",
    "destination_growth_pct",
    "unique_airlines",
    "airline_hhi",
    "high_load_passenger_share_pct",
    "growing_high_load_passenger_share_pct",
    "forecast_passenger_cagr_5y_pct",
    "forecast_operations_cagr_5y_pct",
    "forecast_commercial_operations_cagr_5y_pct",
    "forecast_passenger_absolute_growth_5y",
)


# ============================================================
# Overall category weights
# ============================================================

CATEGORY_WEIGHTS = {
    "terminal": 0.50,
    "airfield": 0.30,
    "air_service": 0.20,
}


CATEGORY_LABELS = {
    "terminal": "Terminal Expansion",
    "airfield": "Airfield Pressure",
    "air_service": "Air Service Development",
}


# ============================================================
# Category metric weights
# ============================================================

CATEGORY_METRIC_WEIGHTS = {

    "terminal": {
        "passenger_cagr_pct": 0.25,
        "forecast_passenger_cagr_5y_pct": 0.25,
        "seat_load_factor_pct": 0.20,
        "demand_growth_pressure_pp": 0.15,
        "high_load_passenger_share_pct": 0.15,
    },

    "airfield": {
        "average_taxi_out_minutes": 0.25,
        "operations_cagr_pct": 0.20,
        "forecast_commercial_operations_cagr_5y_pct": 0.20,
        "departure_delay_rate_pct": 0.20,
        "arrival_delay_rate_pct": 0.15,
    },

    "air_service": {
        "seat_load_factor_pct": 0.25,
        "growing_high_load_passenger_share_pct": 0.25,
        "passenger_cagr_pct": 0.20,
        "demand_growth_pressure_pp": 0.20,
        "destination_growth_pct": 0.10,
    },
}


# ============================================================
# Normalization methods
# ============================================================

PERCENTILE = "percentile"
POSITIVE_PERCENTILE = "positive_percentile"


METRIC_NORMALIZATION = {
    "passenger_cagr_pct": PERCENTILE,
    "forecast_passenger_cagr_5y_pct": PERCENTILE,
    "seat_load_factor_pct": PERCENTILE,

    "demand_growth_pressure_pp": POSITIVE_PERCENTILE,
    "high_load_passenger_share_pct": POSITIVE_PERCENTILE,
    "growing_high_load_passenger_share_pct": POSITIVE_PERCENTILE,

    "average_taxi_out_minutes": PERCENTILE,
    "operations_cagr_pct": PERCENTILE,
    "forecast_commercial_operations_cagr_5y_pct": PERCENTILE,
    "departure_delay_rate_pct": PERCENTILE,
    "arrival_delay_rate_pct": PERCENTILE,
    "destination_growth_pct": PERCENTILE,
}


# ============================================================
# Metric direction
# ============================================================

# True: higher values indicate higher opportunity/pressure.
# False: lower values indicate higher opportunity/pressure.

METRIC_HIGHER_IS_BETTER = {
    metric: True
    for metric in METRIC_NORMALIZATION
}


# ============================================================
# Derived configuration
# ============================================================

SCORING_METRICS = tuple(
    dict.fromkeys(
        metric
        for metrics in CATEGORY_METRIC_WEIGHTS.values()
        for metric in metrics
    )
)


# ============================================================
# Configuration validation
# ============================================================

def validate_scoring_config():

    if abs(sum(CATEGORY_WEIGHTS.values()) - 1.0) > 1e-9:
        raise ValueError(
            "Overall category weights must sum to 1."
        )

    if set(CATEGORY_WEIGHTS) != set(CATEGORY_METRIC_WEIGHTS):
        raise ValueError("Category definitions do not match.")

    if any(weight <= 0 for weight in CATEGORY_WEIGHTS.values()):
        raise ValueError("Category weights must be positive.")

    for category, metrics in CATEGORY_METRIC_WEIGHTS.items():

        if not metrics:
            raise ValueError(
                f"Category {category} has no metrics."
            )

        if abs(sum(metrics.values()) - 1.0) > 1e-9:
            raise ValueError(
                f"Weights for {category} must sum to 1."
            )

        for metric, weight in metrics.items():

            if weight <= 0:
                raise ValueError(
                    f"Invalid weight for {metric}."
                )

            if metric not in FEATURE_NAMES:
                raise ValueError(
                    f"Unknown feature: {metric}"
                )

            if metric not in METRIC_NORMALIZATION:
                raise ValueError(
                    f"Missing normalization for {metric}"
                )

            if metric not in METRIC_HIGHER_IS_BETTER:
                raise ValueError(
                    f"Missing direction for {metric}"
                )

            method = METRIC_NORMALIZATION[metric]

            if method not in (PERCENTILE, POSITIVE_PERCENTILE):
                raise ValueError(
                    f"Unknown normalization method: {method}"
                )

            if (
                method == POSITIVE_PERCENTILE
                and not METRIC_HIGHER_IS_BETTER[metric]
            ):
                raise ValueError(
                    "Positive percentile requires higher-is-better."
                )

    if not (
        0 < MIN_METRIC_COVERAGE_PCT
        <= HIGH_METRIC_COVERAGE_PCT
        <= 100
    ):
        raise ValueError("Invalid coverage thresholds.")

    if MIN_PEER_GROUP_SIZE < 2:
        raise ValueError("Peer group size must be at least 2.")


validate_scoring_config()

CONFIDENCE_WEIGHTS = dict(data_coverage=.35, peer_reliability=.15,
                          forecast_reliability=.20, ranking_stability=.20,
                          scoring_stability=.10)
CONFIDENCE_MODEL_VERSION = '1.0.0'
