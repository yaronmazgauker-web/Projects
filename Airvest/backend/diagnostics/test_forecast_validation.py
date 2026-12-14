import json

from app.database import SessionLocal

from app.analytics.periods import (
    fiscal_year,
    get_latest_complete_fiscal_year,
)

from app.analytics.forecast_validation import (
    build_forecast_validation,
    get_airport_forecast_validation,
)


def print_json(data):
    print(json.dumps(data, indent=2, default=str))


def main():

    db = SessionLocal()

    try:

        print("\n=== FISCAL YEAR ===")

        period = fiscal_year(2026)

        assert period.month_count == 12

        print_json(period.to_dict())

        latest_year = get_latest_complete_fiscal_year(db)

        assert latest_year == 2026

        print("Latest complete fiscal year:", latest_year)

        print("\n=== FORECAST VALIDATION ===")

        report = build_forecast_validation(
            db,
            forecast_version=2025,
            validation_year=2026,
        )

        print("\n=== COVERAGE ===")

        coverage = report["coverage"]

        print_json(coverage)

        assert coverage["total_airports"] == 502
        assert coverage["validated_airports"] == 421
        assert coverage["excluded_airports"] == 81

        print("\n=== OVERALL RESULTS ===")

        print_json(report["overall"])

        expected_wape = {
            "official_faa": 2.59,
            "rebased_faa": 2.57,
            "naive": 3.06,
        }

        for method, expected in expected_wape.items():

            actual = report["overall"][method]["wape_pct"]

            assert abs(actual - expected) < 0.01, (
                f"{method}: expected {expected}, got {actual}"
            )

        print("\n=== HUB RESULTS ===")

        print_json(report["by_hub"])

        print("\n=== EXCLUSION REASONS ===")

        print_json(report["exclusion_counts"])

        print("\n=== EXCLUDED AIRPORTS ===")

        for code, row in sorted(
            report["excluded_airports"].items()
        ):
            print(
                code,
                row["name"],
                row["exclusion_reasons"],
            )

        print("\n=== SELECTED AIRPORTS ===")

        expected_ape = {
            "SFO": 0.61,
            "LAX": 1.27,
            "SNA": 1.49,
            "ANC": 0.81,
        }

        for code, expected in expected_ape.items():

            result = get_airport_forecast_validation(
                report,
                code,
            )

            print_json(result)

            assert result["is_validated"]

            assert abs(
                result["airport_ape_pct"] - expected
            ) < 0.01

        print("\n=== MISSING AIRPORT ===")

        missing = get_airport_forecast_validation(
            report,
            "ZZZZ",
        )

        assert not missing["is_validated"]

        print_json(missing)

        with open(
            "forecast_validation_report.json",
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                report,
                file,
                indent=2,
                default=str,
            )

        print("\nALL FORECAST VALIDATION TESTS PASSED")

    finally:

        db.close()


if __name__ == "__main__":
    main()