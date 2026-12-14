
import argparse
import json
import time

import pandas as pd

from app.database import SessionLocal

from app.scoring.config import FEATURE_NAMES

from app.scoring.features import (
    get_all_airport_features,
    build_analysis_context,
    calculate_cagr,
    percentage_growth,
    calculate_growing_high_load_share,
    calculate_demand_growth_pressure,
)


TEST_AIRPORTS = (
    "SFO",
    "LAX",
    "SNA",
    "ANC",
    "JFK",
    "BOS",
    "BDL",
    "BTV",
    "PWM",
    "MRI",
    "PBI",
    "0AK",
)


def print_json(data):

    print(
        json.dumps(
            data,
            indent=2,
            default=str,
        )
    )


def test_helpers():

    assert calculate_cagr(
        100, 121, 2
    ) == 10

    assert calculate_cagr(
        0, 100, 2
    ) is None

    assert percentage_growth(
        120, 100
    ) == 20

    assert percentage_growth(
        100, 0
    ) is None
    assert calculate_demand_growth_pressure(10, 4) == 6
    assert calculate_demand_growth_pressure(10, 15) == 0
    assert calculate_demand_growth_pressure(-4, -10) == 0
    assert calculate_demand_growth_pressure(5, -3) == 8
    assert calculate_demand_growth_pressure(-5, -2) == 0
    assert calculate_demand_growth_pressure(0, -5) == 0
    assert calculate_demand_growth_pressure(None, 5) is None
    assert calculate_demand_growth_pressure(5, None) is None
    assert calculate_demand_growth_pressure(None, None) is None
    current_routes = [
        {
            "destination_airport_id": 1,
            "segment_type": "domestic",
            "passengers": 9000,
            "available_seats": 10000,
        }
    ]

    previous_routes = [
        {
            "destination_airport_id": 1,
            "segment_type": "domestic",
            "passengers": 8000,
            "available_seats": 10000,
        }
    ]

    share, coverage = (
        calculate_growing_high_load_share(
            current_routes,
            previous_routes,
            total_passengers=9000,
            minimum_seats=10000,
        )
    )

    assert share == 100
    assert coverage == 100

    print("Helper tests passed")


def validate_record(record):

    features = record["features"]

    assert set(features) == set(FEATURE_NAMES)

    quality = record["data_quality"]

    available = sum(
        value is not None
        for value in features.values()
    )

    assert (
        quality["available_feature_count"]
        == available
    )

    bounded_metrics = (
        "seat_load_factor_pct",
        "departure_delay_rate_pct",
        "arrival_delay_rate_pct",
        "cancellation_rate_pct",
        "nas_delay_share_pct",
        "high_load_passenger_share_pct",
        "growing_high_load_passenger_share_pct",
    )

    for metric in bounded_metrics:

        value = features[metric]

        if value is not None:

            assert 0 <= value <= 100, (
                record["airport_code"],
                metric,
                value,
            )

    if not quality["historical_passenger_comparable"]:
        assert features["passenger_cagr_pct"] is None
        assert features["seat_cagr_pct"] is None

    if not quality["historical_operations_comparable"]:
        assert features["operations_cagr_pct"] is None

    if not quality["current_passenger_complete"]:
        assert features["enplanements"] is None
        assert features["available_seats"] is None
        assert features["seat_load_factor_pct"] is None
        assert features["high_load_passenger_share_pct"] is None
        assert features["growing_high_load_passenger_share_pct"] is None

    if not quality["current_operations_complete"]:
        assert features["total_operations"] is None

    if not quality["yoy_comparable"]:
        assert features["passenger_yoy_growth_pct"] is None
        assert features["seat_yoy_growth_pct"] is None
        assert features["demand_growth_pressure_pp"] is None
        assert features["growing_high_load_passenger_share_pct"] is None

    if not quality["yoy_comparable"]:

        assert (
            features["passenger_yoy_growth_pct"]
            is None
        )

    if not quality["forecast_available"]:

        assert (
            features["forecast_passenger_cagr_5y_pct"]
            is None
        )


def progress(current, total, code):

    print(
        f"[{current}/{total}] {code}",
        flush=True,
    )


def flatten_record(record):

    return {
        "airport_code": record["airport_code"],
        "airport_name": record["airport_name"],
        "state_code": record["state_code"],
        "hub_type": record["hub_type"],
        **record["features"],

        "feature_availability_pct": (
            record["data_quality"][
                "feature_availability_pct"
            ]
        ),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--all",
        action="store_true",
        help="Extract features for all airports",
    )

    args = parser.parse_args()

    test_helpers()

    db = SessionLocal()

    start = time.perf_counter()

    try:

        print("\n=== ANALYSIS CONTEXT ===")

        context = build_analysis_context(db)

        print_json(context)

        print("\n=== FEATURE EXTRACTION ===")

        records = get_all_airport_features(
            db,
            airport_codes=(
                None if args.all else TEST_AIRPORTS
            ),
            progress_callback=progress,
        )

        for record in records:

            validate_record(record)

        if not records:

            raise AssertionError(
                "No airports returned"
            )

        df = pd.DataFrame([
            flatten_record(record)
            for record in records
        ])

        print("\n=== FEATURE AVAILABILITY ===")

        availability = pd.DataFrame({
            "available": (
                df[list(FEATURE_NAMES)]
                .notna()
                .sum()
            ),

            "missing": (
                df[list(FEATURE_NAMES)]
                .isna()
                .sum()
            ),

            "coverage_pct": (
                df[list(FEATURE_NAMES)]
                .notna()
                .mean()
                * 100
            ).round(2),
        })

        print(
            availability.to_string()
        )

        print("\n=== AIRPORT COVERAGE ===")

        print(
            df[
                [
                    "airport_code",
                    "hub_type",
                    "feature_availability_pct",
                ]
            ].to_string(index=False)
        )

        print("\n=== DESCRIPTIVE STATISTICS ===")

        print(
            df[list(FEATURE_NAMES)]
            .describe()
            .transpose()
            .round(3)
            .to_string()
        )

        prefix = (
            "scoring_features_all"
            if args.all
            else "scoring_features_sample"
        )

        df.to_csv(
            f"{prefix}.csv",
            index=False,
        )

        availability.to_csv(
            f"{prefix}_availability.csv"
        )

        df[list(FEATURE_NAMES)].corr(
            method="spearman",
            min_periods=5,
        ).to_csv(
            f"{prefix}_correlations.csv"
        )

        with open(
            f"{prefix}.json",
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                records,
                file,
                indent=2,
                default=str,
            )

        if not args.all:

            print("\n=== SAMPLE RECORDS ===")

            for record in records:

                print_json(record)

        elapsed = time.perf_counter() - start

        print(f"\nAirports processed: {len(records)}")

        print(f"Elapsed seconds: {elapsed:.2f}")

        print(
            "\nALL FEATURE EXTRACTION TESTS PASSED"
        )

    finally:

        db.close()


if __name__ == "__main__":
    main()
