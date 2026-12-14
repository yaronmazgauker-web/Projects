from math import isfinite

from app.scoring.config import (
    SCORING_MODEL_VERSION,
    CATEGORY_WEIGHTS,
    CATEGORY_LABELS,
    CATEGORY_METRIC_WEIGHTS,
    MIN_METRIC_COVERAGE_PCT,
    HIGH_METRIC_COVERAGE_PCT,
)


def is_valid_score(value):

    if value is None or isinstance(value, bool):
        return False

    if not isinstance(value, (int, float)):
        return False

    return isfinite(value) and 0 <= value <= 100


def calculate_category_score(
    category,
    normalized_metrics,
    eligible=True,
    *, weights=None, min_coverage_pct=MIN_METRIC_COVERAGE_PCT,
):

    if category not in CATEGORY_METRIC_WEIGHTS:
        raise ValueError(
            f"Unknown category: {category}"
        )

    weights = CATEGORY_METRIC_WEIGHTS[category] if weights is None else weights

    available_weight = 0.0
    weighted_sum = 0.0

    available_metrics = []
    missing_metrics = []
    contributions = {}

    for metric, weight in weights.items():

        metric_data = normalized_metrics.get(metric, {})
        score = metric_data.get("score")

        valid = (
            eligible
            and is_valid_score(score)
            and metric_data.get("status") == "normalized"
        )

        contributions[metric] = {
            "raw_value": metric_data.get("raw_value"),
            "normalized_score": score,
            "original_weight": weight,
            "effective_weight": None,
            "contribution": None,
            "peer_count": metric_data.get("peer_count"),
            "status": metric_data.get(
                "status",
                "missing_value",
            ),
        }

        if not valid:
            missing_metrics.append(metric)
            continue

        available_metrics.append(metric)

        available_weight += weight
        weighted_sum += score * weight

    coverage_pct = round(
        available_weight * 100,
        4,
    )

    result = {
        "category": category,
        "label": CATEGORY_LABELS[category],
        "score": None,
        "status": None,
        "coverage_pct": coverage_pct,
        "coverage_level": None,
        "available_metric_count": len(available_metrics),
        "total_metric_count": len(weights),
        "available_metrics": available_metrics,
        "missing_metrics": missing_metrics,
        "metric_contributions": contributions,
    }

    if not eligible:

        result["status"] = "airport_not_eligible"
        result["coverage_level"] = "insufficient"

        return result

    if (
        coverage_pct < min_coverage_pct
        or available_weight <= 0
    ):

        result["status"] = "insufficient_coverage"
        result["coverage_level"] = "insufficient"

        return result

    result["score"] = round(
        weighted_sum / available_weight,
        4,
    )

    result["status"] = "scored"

    result["coverage_level"] = (
        "high"
        if coverage_pct >= max(HIGH_METRIC_COVERAGE_PCT, min_coverage_pct)
        else "moderate"
    )

    for metric in available_metrics:

        effective_weight = (
            weights[metric] / available_weight
        )

        score = contributions[metric]["normalized_score"]

        contributions[metric]["effective_weight"] = round(
            effective_weight,
            8,
        )

        contributions[metric]["contribution"] = round(
            score * effective_weight,
            4,
        )

    return result


def calculate_overall_score(category_scores, *, weights=None):

    weights = CATEGORY_WEIGHTS if weights is None else weights

    contributions = {}
    missing_categories = []

    weighted_sum = 0.0
    available_weight = 0.0
    weighted_coverage = 0.0

    for category, weight in weights.items():

        category_data = category_scores.get(category, {})

        score = category_data.get("score")

        coverage = category_data.get(
            "coverage_pct",
            0.0,
        )

        weighted_coverage += coverage * weight

        contributions[category] = {
            "score": score,
            "weight": weight,
            "contribution": None,
        }

        if not is_valid_score(score):

            missing_categories.append(category)
            continue

        available_weight += weight
        weighted_sum += score * weight

        contributions[category]["contribution"] = round(
            score * weight,
            4,
        )

    result = {
        "score": None,
        "status": None,
        "coverage_pct": round(weighted_coverage, 4),

        "available_category_count": (
            len(weights) - len(missing_categories)
        ),

        "total_category_count": len(weights),

        "available_category_weight_pct": round(
            available_weight * 100,
            4,
        ),

        "missing_categories": missing_categories,
        "category_contributions": contributions,
    }

    # Do not redistribute weights between categories.
    if missing_categories:

        result["status"] = "insufficient_categories"
        return result

    result["score"] = round(weighted_sum, 4)
    result["status"] = "scored"

    return result


def score_airport(record, *, category_weights=None, metric_weights=None,
                  min_coverage_pct=MIN_METRIC_COVERAGE_PCT):

    category_weights = CATEGORY_WEIGHTS if category_weights is None else category_weights
    metric_weights = CATEGORY_METRIC_WEIGHTS if metric_weights is None else metric_weights
    validate_overrides(category_weights, metric_weights, min_coverage_pct)

    normalization = record.get("normalization")

    if normalization is None:
        raise ValueError(
            "Airport must be normalized before scoring."
        )

    eligible = normalization.get("eligible") is True

    normalized_metrics = normalization.get(
        "metrics",
        {},
    )

    category_scores = {
        category: calculate_category_score(
            category=category,
            normalized_metrics=normalized_metrics,
            eligible=eligible,
            weights=metric_weights[category],
            min_coverage_pct=min_coverage_pct,
        )
        for category in category_weights
    }

    overall = calculate_overall_score(
        category_scores, weights=category_weights
    )

    if not eligible:
        overall["status"] = "airport_not_eligible"

    return {
        **record,

        "scoring": {
            "model_version": SCORING_MODEL_VERSION,

            "eligible": eligible,

            "peer_group": normalization.get(
                "peer_group"
            ),

            "categories": category_scores,

            "overall": overall,
        },
    }


def score_all_airports(records, **kwargs):

    return [
        score_airport(record, **kwargs)
        for record in records
    ]

def validate_overrides(category_weights, metric_weights, threshold):
    def check(weights):
        if not weights or any(isinstance(w, bool) or not isinstance(w, (int, float)) or not isfinite(w) or w <= 0 for w in weights.values()) or abs(sum(weights.values()) - 1) > 1e-9:
            raise ValueError("Weights must be positive, finite and sum to one.")
    if set(category_weights) != set(CATEGORY_WEIGHTS) or set(metric_weights) != set(CATEGORY_METRIC_WEIGHTS):
        raise ValueError("Category mismatch")
    check(category_weights)
    for category, weights in metric_weights.items():
        if not set(weights) <= set(CATEGORY_METRIC_WEIGHTS[category]):
            raise ValueError("Unknown metric")
        check(weights)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not isfinite(threshold) or not 0 < threshold <= 100:
        raise ValueError("Invalid coverage threshold")
