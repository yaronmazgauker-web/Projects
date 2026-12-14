
from collections import Counter
from statistics import median

from sqlalchemy import text
from sqlalchemy.orm import Session


VALIDATION_QUERY = text("""
WITH actual AS (
    SELECT
        origin_airport AS airport_code,
        CASE
            WHEN month >= 10 THEN year + 1
            ELSE year
        END AS fiscal_year,
        SUM(passengers) AS passengers,
        COUNT(DISTINCT (year, month)) AS months
    FROM airport_route_monthly
    WHERE service_class IN ('F', 'G')
      AND (year * 100 + month)
          BETWEEN :start_month AND :end_month
    GROUP BY 1, 2
),
forecast AS (
    SELECT
        airport_code,
        fiscal_year,
        (
            air_carrier_enplanements
            + air_taxi_enplanements
            + commuter_enplanements
            + us_flag_enplanements
            + foreign_flag_enplanements
        ) AS passengers
    FROM airport_forecasts
    WHERE forecast_version = :forecast_version
      AND scenario = 1
      AND fiscal_year IN (
          :previous_year, :validation_year
      )
)
SELECT
    ap.airport_code,
    ap.name,
    ap.hub_type,

    a0.passengers AS actual_previous,
    a0.months AS months_previous,

    a1.passengers AS actual_current,
    a1.months AS months_current,

    f0.passengers AS faa_previous,
    f1.passengers AS faa_current

FROM airports ap

LEFT JOIN actual a0
    ON a0.airport_code = ap.airport_code
    AND a0.fiscal_year = :previous_year

LEFT JOIN actual a1
    ON a1.airport_code = ap.airport_code
    AND a1.fiscal_year = :validation_year

LEFT JOIN forecast f0
    ON f0.airport_code = ap.airport_code
    AND f0.fiscal_year = :previous_year

LEFT JOIN forecast f1
    ON f1.airport_code = ap.airport_code
    AND f1.fiscal_year = :validation_year
""")


METHODS = (
    "official_faa",
    "rebased_faa",
    "naive",
)


def percentage(numerator, denominator):
    if denominator is None or denominator <= 0:
        return None

    return round(
        float(numerator) / float(denominator) * 100,
        4,
    )


def normalize_hub(hub):
    return str(hub or "").strip().upper() or "Unclassified"


def get_exclusion_reasons(row):

    reasons = []

    for period in ("previous", "current"):

        months = row[f"months_{period}"]
        actual = row[f"actual_{period}"]
        forecast = row[f"faa_{period}"]

        if months is None:
            reasons.append(
                f"missing_actual_{period}"
            )
        elif months != 12:
            reasons.append(
                f"incomplete_months_{period}"
            )

        if actual is not None and actual <= 0:
            reasons.append(
                f"nonpositive_actual_{period}"
            )

        if forecast is None:
            reasons.append(
                f"missing_forecast_{period}"
            )
        elif forecast < 0:
            reasons.append(
                f"negative_forecast_{period}"
            )

    if row["faa_previous"] == 0:
        reasons.append("zero_forecast_baseline")

    return reasons


def calculate_metrics(records, method):

    if not records:
        return None

    actual = [
        row["actual_current"]
        for row in records
    ]

    predicted = [
        row[method]
        for row in records
    ]

    errors = [
        p - a
        for a, p in zip(actual, predicted)
    ]

    absolute_errors = [
        abs(error)
        for error in errors
    ]

    ape = [
        error / a * 100
        for error, a in zip(
            absolute_errors, actual
        )
    ]

    count = len(records)

    return {
        "airport_count": count,
        "actual_passengers": sum(actual),
        "forecast_passengers": round(
            sum(predicted), 2
        ),
        "wape_pct": percentage(
            sum(absolute_errors),
            sum(actual),
        ),
        "mape_pct": round(
            sum(ape) / count, 4
        ),
        "median_ape_pct": round(
            median(ape), 4
        ),
        "mae": round(
            sum(absolute_errors) / count, 2
        ),
        "rmse": round(
            (
                sum(e ** 2 for e in errors)
                / count
            ) ** 0.5,
            2,
        ),
        "bias_pct": percentage(
            sum(errors),
            sum(actual),
        ),
        "within_5_pct": percentage(
            sum(e <= 5 for e in ape),
            count,
        ),
        "within_10_pct": percentage(
            sum(e <= 10 for e in ape),
            count,
        ),
        "within_20_pct": percentage(
            sum(e <= 20 for e in ape),
            count,
        ),
    }


def compare_methods(records):

    if not records:
        return {}

    results = {
        method: calculate_metrics(records, method)
        for method in METHODS
    }

    naive_error = sum(
        abs(row["naive"] - row["actual_current"])
        for row in records
    )

    for method, metrics in results.items():

        model_error = sum(
            abs(row[method] - row["actual_current"])
            for row in records
        )

        metrics["skill_vs_naive_pct"] = (
            round(
                (1 - model_error / naive_error)
                * 100,
                4,
            )
            if naive_error > 0
            else None
        )

    return results


def build_forecast_validation(
    db: Session,
    forecast_version: int,
    validation_year: int,
):

    if validation_year <= forecast_version:
        raise ValueError(
            "Validation year must follow "
            "the TAF base year"
        )

    previous_year = validation_year - 1

    rows = db.execute(
        VALIDATION_QUERY,
        {
            "forecast_version": forecast_version,
            "validation_year": validation_year,
            "previous_year": previous_year,
            "start_month": (
                (previous_year - 1) * 100 + 10
            ),
            "end_month": validation_year * 100 + 9,
        },
    ).mappings().all()

    valid = []
    excluded = []

    for row in rows:

        record = dict(row)

        record["hub_type"] = normalize_hub(
            record["hub_type"]
        )

        reasons = get_exclusion_reasons(record)

        if reasons:

            record["exclusion_reasons"] = reasons

            excluded.append(record)

            continue

        for key in (
            "actual_previous",
            "actual_current",
            "faa_previous",
            "faa_current",
        ):
            record[key] = int(record[key])

        record["official_faa"] = (
            record["faa_current"]
        )

        record["rebased_faa"] = (
            record["actual_previous"]
            * record["faa_current"]
            / record["faa_previous"]
        )

        record["naive"] = (
            record["actual_previous"]
        )

        for method in METHODS:

            error = (
                record[method]
                - record["actual_current"]
            )

            record[f"{method}_ape_pct"] = (
                percentage(
                    abs(error),
                    record["actual_current"],
                )
            )

        valid.append(record)

    hubs = sorted({
        row["hub_type"]
        for row in valid
    })

    by_hub = {
        hub: compare_methods([
            row for row in valid
            if row["hub_type"] == hub
        ])
        for hub in hubs
    }

    exclusion_counts = Counter(
        reason
        for row in excluded
        for reason in row["exclusion_reasons"]
    )

    return {
        "forecast_version": forecast_version,
        "validation_year": validation_year,
        "previous_year": previous_year,
        "year_basis": "fiscal_year",
        "validated_metric": "enplanements",

        "coverage": {
            "total_airports": len(rows),
            "validated_airports": len(valid),
            "excluded_airports": len(excluded),
            "coverage_pct": percentage(
                len(valid),
                len(rows),
            ),
        },

        "overall": compare_methods(valid),

        "by_hub": by_hub,

        "airports": {
            row["airport_code"]: row
            for row in valid
        },

        "excluded_airports": {
            row["airport_code"]: row
            for row in excluded
        },

        "exclusion_counts": dict(
            exclusion_counts
        ),

        "limitations": [
            "Validation uses BTS T100 passenger "
            "segments as an observed demand proxy.",

            "FAA and BTS reporting coverage "
            "may differ.",

            "Only airports with 12 observed months "
            "in both fiscal years are compared.",

            "Observed months do not guarantee "
            "complete reporting.",

            "TAF publication may occur after the "
            "validation year has already started.",

            "Single-year validation does not "
            "establish long-term forecast accuracy.",

            "Aircraft operations are not validated.",
        ],
    }


def get_airport_forecast_validation(
    report: dict,
    airport_code: str,
):

    airport_code = airport_code.strip().upper()

    airport = report["airports"].get(
        airport_code
    )

    if airport is None:

        excluded = report[
            "excluded_airports"
        ].get(airport_code, {})

        return {
            "is_validated": False,
            "validation_year": report[
                "validation_year"
            ],
            "exclusion_reasons": excluded.get(
                "exclusion_reasons",
                ["airport_not_found"],
            ),
        }

    hub = airport["hub_type"]

    peer_metrics = report["by_hub"][hub][
        "official_faa"
    ]

    return {
        "is_validated": True,

        "forecast_version": report[
            "forecast_version"
        ],

        "validated_year": report[
            "validation_year"
        ],

        "validated_years_count": 1,

        "validated_metric": "enplanements",

        "actual_enplanements": airport[
            "actual_current"
        ],

        "forecast_enplanements": airport[
            "faa_current"
        ],

        "airport_ape_pct": airport[
            "official_faa_ape_pct"
        ],

        "peer_group": hub,

        "peer_group_airport_count": peer_metrics[
            "airport_count"
        ],

        "peer_group_wape_pct": peer_metrics[
            "wape_pct"
        ],

        "peer_group_median_ape_pct": peer_metrics[
            "median_ape_pct"
        ],

        "peer_group_skill_vs_naive_pct": peer_metrics[
            "skill_vs_naive_pct"
        ],

        "limitations": report["limitations"],
    }
