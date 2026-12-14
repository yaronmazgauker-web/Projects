
import json
import math

from app.database import SessionLocal

from app.analytics.forecasts import (
    safe_sum,
    calculate_growth,
    calculate_cagr,
    get_latest_forecast_version,
    get_airport_forecast_series,
    get_airport_forecast,
)

from app.analytics.forecast_validation import (
    build_forecast_validation,
)

from app.analytics.periods import (
    get_latest_complete_fiscal_year,
)


AIRPORTS = (
    "SFO",
    "LAX",
    "SNA",
    "ANC",
)


METRICS = (
    "total_enplanements",
    "total_operations",
    "commercial_operations",
)


def print_section(title):

    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def print_json(data):

    print(
        json.dumps(
            data,
            indent=2,
            default=str,
        )
    )


# =========================================================
# Unit tests
# =========================================================


def test_calculation_helpers():

    print_section("CALCULATION HELPERS")

    assert safe_sum(10, 20, 30) == 60

    assert safe_sum(0, 0) == 0

    assert safe_sum(10, None) is None

    assert calculate_growth(
        100, 120
    ) == 20

    assert calculate_growth(
        100, 80
    ) == -20

    assert calculate_growth(
        0, 100
    ) is None

    assert calculate_growth(
        None, 100
    ) is None

    assert calculate_cagr(
        100, 121, 2
    ) == 10

    assert calculate_cagr(
        100, 100, 5
    ) == 0

    assert calculate_cagr(
        0, 100, 5
    ) is None

    try:

        calculate_cagr(
            100, 120, 0
        )

    except ValueError:

        pass

    else:

        raise AssertionError(
            "Expected ValueError"
        )

    print("Calculation helper tests passed")


# =========================================================
# Version and period tests
# =========================================================


def test_version_and_period(db):

    print_section("VERSION AND PERIOD")

    version = get_latest_forecast_version(
        db
    )

    base_year = (
        get_latest_complete_fiscal_year(db)
    )

    print("Forecast version:", version)

    print("Latest complete fiscal year:", base_year)

    assert version == 2025

    assert base_year == 2026


# =========================================================
# Main forecast tests
# =========================================================


def test_airport_forecasts(
    db,
    validation_report,
):

    for code in AIRPORTS:

        print_section(
            f"FORECAST TEST - {code}"
        )

        result = get_airport_forecast(
            db,
            airport_code=code,
            validation_report=validation_report,
        )

        print_json(result)

        assert result["airport_code"] == code

        assert result["forecast_version"] == 2025

        assert result["base_year"] == 2026

        assert result["forecast_method"] == (
            "official_faa"
        )

        assert result["baseline"] is not None

        assert result["baseline"][
            "fiscal_year"
        ] == 2026

        assert result["actual_baseline"][
            "is_complete"
        ]

        assert result["validation"][
            "is_validated"
        ]

        assert result["data_quality"][
            "all_projections_complete"
        ]

        assert result["data_quality"][
            "complete_projection_count"
        ] == 4

        for horizon in (1, 5, 10, 20):

            projection = result[
                "projections"
            ][f"{horizon}_year"]

            assert projection[
                "target_year"
            ] == 2026 + horizon

            assert projection["is_forecast"]

            assert projection["is_complete"]

            for metric in METRICS:

                values = projection[metric]

                base = values["base_value"]

                target = values["target_value"]

                assert base is not None

                assert target is not None

                assert values[
                    "absolute_change"
                ] == target - base

                expected_cagr = (
                    (target / base)
                    ** (1 / horizon)
                    - 1
                ) * 100

                assert math.isclose(
                    values["cagr_pct"],
                    expected_cagr,
                    abs_tol=0.01,
                )

            assert (
                projection[
                    "commercial_operations"
                ]["target_value"]
                <= projection[
                    "total_operations"
                ]["target_value"]
            )

        print(f"{code}: all forecast tests passed")


# =========================================================
# Historical and forecast series
# =========================================================


def test_forecast_series(db):

    print_section("FORECAST SERIES")

    result = get_airport_forecast_series(
        db,
        airport_code="SFO",
        start_year=2023,
        end_year=2035,
    )

    print_json(result)

    assert len(result["series"]) == 13

    assert result["data_quality"][
        "is_complete"
    ]

    by_year = {
        row["fiscal_year"]: row
        for row in result["series"]
    }

    assert by_year[2023][
        "data_type"
    ] == "historical"

    assert by_year[2024][
        "data_type"
    ] == "historical"

    assert by_year[2025][
        "data_type"
    ] == "estimate"

    assert by_year[2026][
        "data_type"
    ] == "forecast"

    assert by_year[2035][
        "data_type"
    ] == "forecast"

    print("Forecast series tests passed")


# =========================================================
# Custom forecast horizons
# =========================================================


def test_custom_horizons(db):

    print_section("CUSTOM HORIZONS")

    result = get_airport_forecast(
        db,
        airport_code="SFO",
        horizons=(3, 7),
        include_series=True,
    )

    assert set(
        result["projections"]
    ) == {
        "3_year",
        "7_year",
    }

    assert result["projections"][
        "3_year"
    ]["target_year"] == 2029

    assert result["projections"][
        "7_year"
    ]["target_year"] == 2033

    assert len(result["series"]) == 8

    print("Custom horizon tests passed")


# =========================================================
# Missing forecast years
# =========================================================


def test_missing_forecast_years(db):

    print_section("MISSING FORECAST YEARS")

    result = get_airport_forecast(
        db,
        airport_code="SFO",
        horizons=(40,),
    )

    projection = result[
        "projections"
    ]["40_year"]

    assert projection["target_year"] == 2066

    assert not projection["is_complete"]

    assert not projection["is_forecast"]

    assert projection[
        "total_enplanements"
    ]["target_value"] is None

    assert not result["data_quality"][
        "all_projections_complete"
    ]

    print("Missing forecast year tests passed")


# =========================================================
# Historical target
# =========================================================


def test_historical_target(db):

    print_section("HISTORICAL TARGET")

    result = get_airport_forecast(
        db,
        airport_code="SFO",
        base_year=2023,
        horizons=(1,),
    )

    projection = result[
        "projections"
    ]["1_year"]

    assert projection["target_year"] == 2024

    assert projection[
        "target_data_type"
    ] == "historical"

    assert not projection["is_forecast"]

    assert not projection["is_complete"]

    print("Historical target tests passed")


# =========================================================
# Missing airport
# =========================================================


def test_missing_airport(db):

    print_section("MISSING AIRPORT")

    result = get_airport_forecast(
        db,
        airport_code="ZZZZ",
    )

    assert result["baseline"] is None

    assert not result["data_quality"][
        "has_data"
    ]

    assert not result["data_quality"][
        "all_projections_complete"
    ]

    print("Missing airport tests passed")


# =========================================================
# Invalid horizons
# =========================================================


def test_invalid_horizons(db):

    print_section("INVALID HORIZONS")

    invalid_horizons = (
        (),
        (0,),
        (-1,),
        (2.5,),
        (True,),
    )

    for horizons in invalid_horizons:

        try:

            get_airport_forecast(
                db,
                airport_code="SFO",
                horizons=horizons,
            )

        except ValueError:

            pass

        else:

            raise AssertionError(
                f"Invalid horizons accepted: {horizons}"
            )

    print("Invalid horizon tests passed")


# =========================================================
# Validation integration
# =========================================================


def test_validation_integration(
    db,
    report,
):

    print_section("VALIDATION INTEGRATION")

    result = get_airport_forecast(
        db,
        airport_code="SFO",
        validation_report=report,
    )

    assert result["actual_baseline"][
        "enplanements"
    ] == 26523466

    assert result["baseline"][
        "total_enplanements"
    ] == 26684355

    validation = result["validation"]

    assert validation["is_validated"]

    assert validation[
        "validated_year"
    ] == 2026

    assert abs(
        validation["airport_ape_pct"]
        - 0.61
    ) < 0.01

    assert abs(
        validation["peer_group_wape_pct"]
        - 2.25
    ) < 0.01

    assert validation[
        "peer_group_airport_count"
    ] == 31

    print_json(validation)

    print("Validation integration tests passed")


# =========================================================
# Main
# =========================================================


def main():

    test_calculation_helpers()

    db = SessionLocal()

    try:

        test_version_and_period(db)

        report = build_forecast_validation(
            db,
            forecast_version=2025,
            validation_year=2026,
        )

        test_airport_forecasts(
            db,
            report,
        )

        test_forecast_series(db)

        test_custom_horizons(db)

        test_missing_forecast_years(db)

        test_historical_target(db)

        test_missing_airport(db)

        test_invalid_horizons(db)

        test_validation_integration(
            db,
            report,
        )

        print_section(
            "ALL FORECAST TESTS PASSED"
        )

    finally:

        db.close()


if __name__ == "__main__":
    main()
