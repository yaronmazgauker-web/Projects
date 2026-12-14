
import argparse
import json
from pathlib import Path
from time import perf_counter

import pandas as pd

from app.scoring.config import (
    SCORING_METRICS,
    PERCENTILE,
    POSITIVE_PERCENTILE,
)

from app.scoring.normalization import (
    clean_numeric_value,
    calculate_percentile,
    is_airport_eligible,
    PeerGroupNormalizer,
)


def make_record(
    code,
    value,
    hub_type="L",
    eligible=True,
):

    return {
        "airport_code": code,
        "hub_type": hub_type,

        "features": {
            "enplanements": 100000 if eligible else None,
            "passenger_cagr_pct": value,
            "demand_growth_pressure_pp": value,
            "forecast_passenger_cagr_5y_pct": value,
        },

        "data_quality": {
            "current_passenger_complete": eligible,
            "forecast_available": True,
            "forecast_actual_baseline_complete": True,
        },
    }


def test_helpers():

    assert clean_numeric_value(None) is None
    assert clean_numeric_value(float("nan")) is None
    assert clean_numeric_value(float("inf")) is None
    assert clean_numeric_value("invalid") is None
    assert clean_numeric_value(True) is None
    assert clean_numeric_value("5.5") == 5.5

    values = [10, 20, 30, 40, 50]

    assert calculate_percentile(10, values) == 10
    assert calculate_percentile(30, values) == 50
    assert calculate_percentile(50, values) == 90

    assert calculate_percentile(
        10,
        values,
        higher_is_better=False,
    ) == 90

    # Tied values.
    assert calculate_percentile(
        20,
        [10, 20, 20, 20, 30],
    ) == 50

    # All values identical.
    assert calculate_percentile(
        5,
        [5, 5, 5, 5],
    ) == 50

    # Extreme values do not stretch the distribution.
    assert calculate_percentile(
        20,
        [10, 20, 30, 1000000],
    ) == 37.5

    # Missing values.
    assert calculate_percentile(None, values) is None
    assert calculate_percentile(10, []) is None

    # Zero-inflated metrics.
    values = [0] * 8 + [3, 8]

    assert calculate_percentile(
        0,
        values,
        method=PERCENTILE,
    ) == 40

    assert calculate_percentile(
        0,
        values,
        method=POSITIVE_PERCENTILE,
    ) == 0

    assert calculate_percentile(
        3,
        values,
        method=POSITIVE_PERCENTILE,
    ) == 85

    assert calculate_percentile(
        8,
        values,
        method=POSITIVE_PERCENTILE,
    ) == 95

    print("Helper tests passed")


def test_normalizer():

    records = [
        make_record("AAA", 10),
        make_record("BBB", 20),
        make_record("CCC", 30),
        make_record("DDD", 1000, eligible=False),
        make_record("EEE", 50, hub_type="S"),
        make_record("FFF", None),
    ]

    normalizer = PeerGroupNormalizer(
        min_peer_group_size=3,
    )

    results = normalizer.fit_transform(records)

    by_code = {
        record["airport_code"]: record
        for record in results
    }

    def metric(code, name="passenger_cagr_pct"):

        return by_code[code]["normalization"]["metrics"][name]

    assert metric("AAA")["score"] == 16.6667
    assert metric("BBB")["score"] == 50.0
    assert metric("CCC")["score"] == 83.3333

    assert metric("AAA")["peer_count"] == 3

    assert metric("DDD")["score"] is None
    assert metric("DDD")["status"] == "airport_not_eligible"

    assert metric("EEE")["score"] is None
    assert metric("EEE")["status"] == "insufficient_peers"

    assert metric("FFF")["score"] is None
    assert metric("FFF")["status"] == "missing_value"

    # Geographic filtering must not change scores.
    filtered = normalizer.transform_all([records[1]])

    assert (
        filtered[0]["normalization"]["metrics"]
        ["passenger_cagr_pct"]["score"]
        == metric("BBB")["score"]
    )

    # Forecast baseline validation.
    invalid_forecast = make_record("GGG", 25)

    invalid_forecast["data_quality"][
        "forecast_actual_baseline_complete"
    ] = False

    forecast_result = normalizer.normalize_metric(
        invalid_forecast,
        "forecast_passenger_cagr_5y_pct",
    )

    assert forecast_result["score"] is None

    assert (
        forecast_result["status"]
        == "insufficient_data_quality"
    )

    # Duplicate airports must be rejected.
    try:
        PeerGroupNormalizer().fit(
            [records[0], records[0]]
        )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Duplicate airport was not rejected."
        )

    print("Normalizer tests passed")


def validate_results(results):

    airport_codes = [
        record["airport_code"]
        for record in results
    ]

    assert len(airport_codes) == len(set(airport_codes))

    for record in results:

        normalization = record["normalization"]

        metrics = normalization["metrics"]

        assert set(metrics) == set(SCORING_METRICS)

        assert (
            normalization["eligible"]
            == is_airport_eligible(record)
        )

        available_count = 0

        for metric_name, metric in metrics.items():

            score = metric["score"]

            if score is None:

                assert metric["status"] != "normalized"

            else:

                available_count += 1

                assert 0 <= score <= 100
                assert metric["status"] == "normalized"
                assert normalization["eligible"]

                assert metric["raw_value"] is not None

                if (
                    metric["method"] == POSITIVE_PERCENTILE
                    and metric["raw_value"] <= 0
                ):
                    assert score == 0

        assert (
            available_count
            == normalization["available_metric_count"]
        )

        if not normalization["eligible"]:
            assert available_count == 0

    print("Full dataset validation passed")


def flatten_record(record):

    normalization = record["normalization"]

    row = {
        "airport_code": record["airport_code"],
        "airport_name": record.get("airport_name"),
        "state_code": record.get("state_code"),
        "hub_type": record.get("hub_type"),
        "eligible": normalization["eligible"],
        "peer_group_size": normalization["peer_group_size"],

        "available_metric_count": (
            normalization["available_metric_count"]
        ),

        "metric_availability_pct": (
            normalization["metric_availability_pct"]
        ),
    }

    for name, metric in normalization["metrics"].items():

        row[f"{name}_raw"] = metric["raw_value"]
        row[f"{name}_score"] = metric["score"]
        row[f"{name}_peers"] = metric["peer_count"]
        row[f"{name}_status"] = metric["status"]

    return row


def main():
    test_helpers()
    test_normalizer()

if __name__ == "__main__":
    main()
