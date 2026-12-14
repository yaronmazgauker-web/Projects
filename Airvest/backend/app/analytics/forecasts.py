
from collections.abc import Sequence

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.airport_forecast import AirportForecast

from app.analytics.periods import (
    fiscal_year,
    get_latest_complete_fiscal_year,
)

from app.analytics.forecast_validation import (
    get_airport_forecast_validation,
)


DEFAULT_HORIZONS = (1, 5, 10, 20)


ENPLANEMENT_FIELDS = (
    "air_carrier_enplanements",
    "air_taxi_enplanements",
    "commuter_enplanements",
    "us_flag_enplanements",
    "foreign_flag_enplanements",
)


COMMERCIAL_OPERATION_FIELDS = (
    "air_carrier_operations",
    "air_taxi_operations",
)


OPERATION_FIELDS = (
    *COMMERCIAL_OPERATION_FIELDS,
    "general_aviation_itinerant_operations",
    "military_itinerant_operations",
    "general_aviation_local_operations",
    "military_local_operations",
)


FORECAST_METRICS = (
    "total_enplanements",
    "total_operations",
    "commercial_operations",
)


# =========================================================
# Calculation helpers
# =========================================================


def safe_sum(*values):

    if any(value is None for value in values):
        return None

    return sum(int(value) for value in values)


def calculate_growth(start_value, end_value):

    if (
        start_value is None
        or end_value is None
        or start_value <= 0
        or end_value < 0
    ):
        return None

    return round(
        (end_value / start_value - 1) * 100,
        2,
    )


def calculate_cagr(
    start_value,
    end_value,
    years: int,
):

    if years <= 0:
        raise ValueError(
            "Years must be positive"
        )

    if (
        start_value is None
        or end_value is None
        or start_value <= 0
        or end_value < 0
    ):
        return None

    return round(
        (
            (end_value / start_value)
            ** (1 / years)
            - 1
        ) * 100,
        2,
    )


def calculate_absolute_change(
    start_value,
    end_value,
):

    if (
        start_value is None
        or end_value is None
    ):
        return None

    return end_value - start_value


# =========================================================
# Forecast version and record classification
# =========================================================


def get_latest_forecast_version(
    db: Session,
):

    statement = select(
        func.max(
            AirportForecast.forecast_version
        )
    )

    return db.execute(statement).scalar()


def get_forecast_data_type(
    record: AirportForecast,
):

    if record.scenario == 0:
        return "historical"

    if record.scenario == 1:

        if (
            record.fiscal_year
            == record.forecast_version
        ):
            return "estimate"

        return "forecast"

    return "unknown"


# =========================================================
# Metric extraction
# =========================================================


def extract_metrics(
    record: AirportForecast,
):

    enplanements = safe_sum(
        *[
            getattr(record, field)
            for field in ENPLANEMENT_FIELDS
        ]
    )

    total_operations = safe_sum(
        *[
            getattr(record, field)
            for field in OPERATION_FIELDS
        ]
    )

    commercial_operations = safe_sum(
        *[
            getattr(record, field)
            for field in COMMERCIAL_OPERATION_FIELDS
        ]
    )

    return {
        "total_enplanements": enplanements,
        "total_operations": total_operations,
        "commercial_operations": commercial_operations,
    }


def serialize_forecast_record(
    record: AirportForecast,
):

    return {
        "fiscal_year": record.fiscal_year,
        "scenario": record.scenario,
        "data_type": get_forecast_data_type(
            record
        ),
        **extract_metrics(record),
    }


# =========================================================
# Forecast time series
# =========================================================


def get_airport_forecast_series(
    db: Session,
    airport_code: str,
    start_year: int,
    end_year: int,
    forecast_version: int | None = None,
):

    airport_code = airport_code.strip().upper()

    if start_year > end_year:
        raise ValueError(
            "Start year must not exceed end year"
        )

    if forecast_version is None:

        forecast_version = (
            get_latest_forecast_version(db)
        )

    records = []

    if forecast_version is not None:

        statement = (
            select(AirportForecast)
            .where(
                AirportForecast.airport_code
                == airport_code,

                AirportForecast.forecast_version
                == forecast_version,

                AirportForecast.fiscal_year
                >= start_year,

                AirportForecast.fiscal_year
                <= end_year,
            )
            .order_by(
                AirportForecast.fiscal_year
            )
        )

        records = (
            db.execute(statement)
            .scalars()
            .all()
        )

    series = [
        serialize_forecast_record(record)
        for record in records
    ]

    expected_years = set(
        range(start_year, end_year + 1)
    )

    available_years = {
        row["fiscal_year"]
        for row in series
    }

    if len(series) != len(available_years):

        raise ValueError(
            "Duplicate forecast fiscal years "
            f"for airport {airport_code}"
        )

    missing_years = sorted(
        expected_years - available_years
    )

    expected_count = len(expected_years)

    metric_coverage = {}

    for metric in FORECAST_METRICS:

        valid_count = sum(
            row[metric] is not None
            for row in series
        )

        metric_coverage[metric] = round(
            valid_count / expected_count * 100,
            2,
        )

    return {
        "airport_code": airport_code,
        "forecast_version": forecast_version,
        "year_basis": "fiscal_year",
        "start_year": start_year,
        "end_year": end_year,

        "series": series,

        "data_quality": {
            "expected_years": expected_count,

            "available_years": sorted(
                available_years
            ),

            "missing_years": missing_years,

            "coverage_pct": round(
                len(available_years)
                / expected_count
                * 100,
                2,
            ),

            "metric_coverage_pct": metric_coverage,

            "has_data": bool(series),

            "is_complete": (
                not missing_years
                and all(
                    value == 100
                    for value in metric_coverage.values()
                )
            ),
        },

        "source": "FAA Terminal Area Forecast",
    }


# =========================================================
# Projection calculations
# =========================================================


def build_metric_projection(
    base_value,
    target_value,
    years: int,
):

    return {
        "base_value": base_value,

        "target_value": target_value,

        "absolute_change": (
            calculate_absolute_change(
                base_value,
                target_value,
            )
        ),

        "growth_pct": calculate_growth(
            base_value,
            target_value,
        ),

        "cagr_pct": calculate_cagr(
            base_value,
            target_value,
            years,
        ),
    }


# =========================================================
# Observed BTS baseline
# =========================================================



def get_actual_baseline(
    db: Session,
    airport_code: str,
    base_year: int,
):

    airport_code = airport_code.strip().upper()

    period = fiscal_year(base_year)

    statement = text("""
        SELECT
            SUM(passengers) AS enplanements,
            COUNT(*) AS record_count
        FROM airport_route_monthly
        WHERE origin_airport = :airport_code
          AND service_class IN ('F', 'G')
          AND (year * 100 + month)
              BETWEEN :start_month AND :end_month
    """)

    params = {
        "airport_code": airport_code,
        "start_month": (base_year - 1) * 100 + 10,
        "end_month": base_year * 100 + 9,
    }

    result = db.execute(
        statement,
        params,
    ).mappings().one()

    months_statement = text("""
        SELECT DISTINCT year, month
        FROM airport_route_monthly
        WHERE origin_airport = :airport_code
          AND service_class IN ('F', 'G')
          AND (year * 100 + month)
              BETWEEN :start_month AND :end_month
        ORDER BY year, month
    """)

    rows = db.execute(
        months_statement,
        params,
    ).all()

    available_months = {
        f"{row.year:04d}-{row.month:02d}"
        for row in rows
    }

    expected_months = {
        str(month)
        for month in period.months()
    }

    missing_months = sorted(
        expected_months - available_months
    )

    coverage = {
        "expected_months": 12,

        "available_months": sorted(
            available_months
        ),

        "missing_months": missing_months,

        "coverage_pct": round(
            len(available_months) / 12 * 100,
            2,
        ),

        "is_complete": not missing_months,
    }

    enplanements = (
        int(result["enplanements"])
        if result["enplanements"] is not None
        else None
    )

    return {
        "fiscal_year": base_year,

        "enplanements": enplanements,

        "coverage": coverage,

        "record_count": result["record_count"],

        "is_complete": (
            coverage["is_complete"]
            and enplanements is not None
        ),

        "source": "BTS T100",
    }


# =========================================================
# Main forecast function
# =========================================================


def get_airport_forecast(
    db: Session,
    airport_code: str,
    base_year: int | None = None,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
    forecast_version: int | None = None,
    include_series: bool = False,
    validation_report: dict | None = None,
):

    airport_code = airport_code.strip().upper()

    if not horizons:

        raise ValueError(
            "At least one forecast horizon is required"
        )

    if any(
        type(horizon) is not int
        or horizon <= 0
        for horizon in horizons
    ):

        raise ValueError(
            "Forecast horizons must be "
            "positive integers"
        )

    horizons = sorted(set(horizons))

    if forecast_version is None:

        forecast_version = (
            get_latest_forecast_version(db)
        )

    if base_year is None:

        base_year = (
            get_latest_complete_fiscal_year(db)
        )

    if (
        validation_report is not None
        and validation_report["forecast_version"]
        != forecast_version
    ):

        raise ValueError(
            "Forecast validation version mismatch"
        )

    end_year = base_year + max(horizons)

    forecast_series = get_airport_forecast_series(
        db=db,
        airport_code=airport_code,
        start_year=base_year,
        end_year=end_year,
        forecast_version=forecast_version,
    )

    series = forecast_series["series"]

    records_by_year = {
        row["fiscal_year"]: row
        for row in series
    }

    baseline = records_by_year.get(base_year)

    actual_baseline = get_actual_baseline(
        db,
        airport_code,
        base_year,
    )

    projections = {}

    for horizon in horizons:

        target_year = base_year + horizon

        target = records_by_year.get(
            target_year
        )

        is_forecast = (
            target is not None
            and target["data_type"] == "forecast"
        )

        projection = {
            "horizon_years": horizon,
            "base_year": base_year,
            "target_year": target_year,

            "target_data_type": (
                target["data_type"]
                if target is not None
                else None
            ),

            "endpoint_records_available": (
                baseline is not None
                and target is not None
            ),

            "is_forecast": is_forecast,
        }

        for metric in FORECAST_METRICS:

            base_value = (
                baseline[metric]
                if baseline is not None
                else None
            )

            target_value = (
                target[metric]
                if is_forecast
                else None
            )

            projection[metric] = (
                build_metric_projection(
                    base_value,
                    target_value,
                    horizon,
                )
            )

        projection["is_complete"] = (
            projection["endpoint_records_available"]
            and is_forecast
            and all(
                projection[metric]["cagr_pct"]
                is not None
                for metric in FORECAST_METRICS
            )
        )

        projections[
            f"{horizon}_year"
        ] = projection

    complete_count = sum(
        projection["is_complete"]
        for projection in projections.values()
    )

    validation = None

    if validation_report is not None:

        validation = (
            get_airport_forecast_validation(
                validation_report,
                airport_code,
            )
        )

    result = {
        "airport_code": airport_code,

        "forecast_version": forecast_version,

        "forecast_method": "official_faa",

        "year_basis": "fiscal_year",

        "base_year": base_year,

        "baseline": baseline,

        "actual_baseline": actual_baseline,

        "projections": projections,

        "validation": validation,

        "data_quality": {
            **forecast_series["data_quality"],

            "baseline_available": (
                baseline is not None
            ),

            "actual_baseline_complete": (
                actual_baseline["is_complete"]
            ),

            "complete_projection_count": (
                complete_count
            ),

            "requested_projection_count": (
                len(horizons)
            ),

            "all_projections_complete": (
                complete_count == len(horizons)
            ),
        },

        "source": "FAA Terminal Area Forecast",

        "limitations": [
            "FAA forecasts use federal fiscal years.",

            "The default baseline is the latest "
            "complete fiscal year in the common "
            "observed data sources.",

            "Forecast growth is calculated using "
            "FAA values only.",

            "Observed BTS baseline is presented "
            "separately and does not rebase "
            "FAA forecasts.",

            "TAF base-year scenario 1 records "
            "are classified as estimates by "
            "the application.",

            "FAA total operations include "
            "commercial, general aviation "
            "and military operations.",

            "Passenger forecast validation does "
            "not validate aircraft operations.",

            "Historical forecast errors are "
            "not future confidence intervals.",

            "Forecasts are not guarantees "
            "of future airport activity.",

            "Forecast demand does not directly "
            "establish infrastructure capacity "
            "or investment feasibility.",
        ],
    }

    if include_series:

        result["series"] = series

    return result
