import argparse
import json

from math import isclose
from pathlib import Path
from time import perf_counter

import pandas as pd

from app.scoring.config import (
    CATEGORY_WEIGHTS,
    CATEGORY_METRIC_WEIGHTS,
    SCORING_METRICS,
    MIN_METRIC_COVERAGE_PCT,
)

from app.scoring.engine import (
    calculate_category_score,
    calculate_overall_score,
    score_airport,
    score_all_airports,
)


def make_metric(score):

    return {
        "raw_value": score,
        "score": score,
        "peer_count": 30,
        "status": (
            "normalized"
            if score is not None
            else "missing_value"
        ),
    }


def test_category_scoring():

    metrics = {
        metric: make_metric(80.0)
        for metric in SCORING_METRICS
    }

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    assert result["score"] == 80.0
    assert result["coverage_pct"] == 100.0
    assert result["status"] == "scored"
    assert result["coverage_level"] == "high"

    # One missing metric: 85% coverage.
    metrics["high_load_passenger_share_pct"] = (
        make_metric(None)
    )

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    assert result["score"] == 80.0
    assert result["coverage_pct"] == 85.0

    # Two missing metrics: exactly 70%.
    metrics["demand_growth_pressure_pp"] = (
        make_metric(None)
    )

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    assert result["score"] == 80.0
    assert result["coverage_pct"] == 70.0
    assert result["coverage_level"] == "moderate"

    # Insufficient coverage.
    metrics["seat_load_factor_pct"] = (
        make_metric(None)
    )

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    assert result["score"] is None
    assert result["coverage_pct"] == 50.0
    assert result["status"] == "insufficient_coverage"

    # Zero is a valid score, not missing data.
    metrics = {
        metric: make_metric(0.0)
        for metric in SCORING_METRICS
    }

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    assert result["score"] == 0.0
    assert result["coverage_pct"] == 100.0

    # Ineligible airport.
    result = calculate_category_score(
        "terminal",
        metrics,
        eligible=False,
    )

    assert result["score"] is None

    assert (
        result["status"]
        == "airport_not_eligible"
    )

    # Verify unequal scores and redistributed weights.
    metrics = {
        "passenger_cagr_pct": make_metric(100),
        "forecast_passenger_cagr_5y_pct": make_metric(80),
        "seat_load_factor_pct": make_metric(50),
    }

    result = calculate_category_score(
        "terminal",
        metrics,
    )

    expected = (
        100 * 0.25
        + 80 * 0.25
        + 50 * 0.20
    ) / 0.70

    assert isclose(
        result["score"],
        expected,
        abs_tol=0.0001,
    )

    print("Category scoring tests passed")


def test_overall_scoring():

    categories = {
        "terminal": {
            "score": 80.0,
            "coverage_pct": 100.0,
        },
        "airfield": {
            "score": 60.0,
            "coverage_pct": 100.0,
        },
        "air_service": {
            "score": 70.0,
            "coverage_pct": 100.0,
        },
    }

    result = calculate_overall_score(
        categories
    )

    assert result["score"] == 72.0
    assert result["status"] == "scored"
    assert result["coverage_pct"] == 100.0

    categories["airfield"]["score"] = None
    categories["airfield"]["coverage_pct"] = 40.0

    result = calculate_overall_score(
        categories
    )

    assert result["score"] is None

    assert (
        result["status"]
        == "insufficient_categories"
    )

    assert result["missing_categories"] == [
        "airfield"
    ]

    print("Overall scoring tests passed")


def test_airport_scoring():

    record = {
        "airport_code": "AAA",

        "normalization": {
            "eligible": True,
            "peer_group": "L",

            "metrics": {
                metric: make_metric(75)
                for metric in SCORING_METRICS
            },
        },
    }

    result = score_airport(record)

    scoring = result["scoring"]

    assert scoring["overall"]["score"] == 75.0

    for category in CATEGORY_WEIGHTS:

        assert (
            scoring["categories"][category]["score"]
            == 75.0
        )

    record["normalization"]["eligible"] = False

    result = score_airport(record)

    assert result["scoring"]["overall"]["score"] is None

    print("Airport scoring tests passed")


def validate_results(results):

    codes = [
        record["airport_code"]
        for record in results
    ]

    assert len(codes) == len(set(codes))

    for record in results:

        scoring = record["scoring"]
        categories = scoring["categories"]
        overall = scoring["overall"]

        assert set(categories) == set(CATEGORY_WEIGHTS)

        for category, data in categories.items():

            score = data["score"]
            coverage = data["coverage_pct"]

            assert 0 <= coverage <= 100

            if score is None:

                assert data["status"] != "scored"
                continue

            assert 0 <= score <= 100
            assert coverage >= MIN_METRIC_COVERAGE_PCT
            assert scoring["eligible"]

            contributions = data["metric_contributions"]

            effective_weight_sum = sum(
                metric["effective_weight"]
                for metric in contributions.values()
                if metric["effective_weight"] is not None
            )

            contribution_sum = sum(
                metric["contribution"]
                for metric in contributions.values()
                if metric["contribution"] is not None
            )

            assert isclose(
                effective_weight_sum,
                1.0,
                abs_tol=1e-6,
            )

            assert isclose(
                contribution_sum,
                score,
                abs_tol=0.001,
            )

        if overall["score"] is not None:

            assert 0 <= overall["score"] <= 100

            assert all(
                category["score"] is not None
                for category in categories.values()
            )

            expected = sum(
                categories[category]["score"] * weight
                for category, weight
                in CATEGORY_WEIGHTS.items()
            )

            assert isclose(
                overall["score"],
                expected,
                abs_tol=0.0001,
            )

        if not scoring["eligible"]:

            assert overall["score"] is None

            assert all(
                category["score"] is None
                for category in categories.values()
            )

    print("Full dataset validation passed")


def flatten_record(record):

    scoring = record["scoring"]

    row = {
        "airport_code": record["airport_code"],
        "airport_name": record.get("airport_name"),
        "state_code": record.get("state_code"),
        "hub_type": record.get("hub_type"),

        "eligible": scoring["eligible"],

        "enplanements": record.get(
            "features", {}
        ).get("enplanements"),

        "overall_score": scoring["overall"]["score"],

        "overall_coverage_pct": (
            scoring["overall"]["coverage_pct"]
        ),

        "overall_status": scoring["overall"]["status"],
    }

    for category, data in scoring["categories"].items():

        row[f"{category}_score"] = data["score"]

        row[f"{category}_coverage_pct"] = (
            data["coverage_pct"]
        )

        row[f"{category}_status"] = data["status"]

    return row


def main():
    test_category_scoring()
    test_overall_scoring()
    test_airport_scoring()

if __name__ == "__main__":
    main()