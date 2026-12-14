
import argparse
import json

from pathlib import Path
from time import perf_counter

import pandas as pd

from app.scoring.ranking import (
    AirportRankingEngine,
    build_rank_map,
    VALID_CATEGORIES,
    get_score,
)

from app.scoring.regions import get_region_states


def make_record(
    code,
    score,
    state="CA",
    hub="L",
    passengers=1000000,
    coverage=100,
):

    score_data = {
        "score": score,
        "coverage_pct": coverage,
        "status": (
            "scored"
            if score is not None
            else "insufficient_coverage"
        ),
    }

    return {
        "airport_code": code,
        "airport_name": code,
        "state_code": state,
        "hub_type": hub,

        "features": {
            "enplanements": passengers,
        },

        "scoring": {
            "eligible": True,
            "peer_group": hub,

            "overall": dict(score_data),

            "categories": {
                category: dict(score_data)
                for category in (
                    "terminal",
                    "airfield",
                    "air_service",
                )
            },
        },
    }


def test_regions():

    assert set(get_region_states("New England")) == {
        "CT", "ME", "MA", "NH", "RI", "VT",
    }

    assert "CA" in get_region_states("Pacific")
    assert "CA" in get_region_states("West")
    assert "NY" in get_region_states("Northeast")

    try:
        get_region_states("invalid_region")
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid region accepted.")

    print("Region tests passed")


def test_ranking():

    records = [
        make_record("AAA", 90),
        make_record("BBB", 80),
        make_record("CCC", 80, state="NY"),
        make_record("DDD", 70, hub="M"),
        make_record("EEE", None),
    ]

    ranks = build_rank_map(
        records,
        "overall",
    )

    assert ranks == {
        "AAA": 1,
        "BBB": 2,
        "CCC": 2,
        "DDD": 4,
    }

    engine = AirportRankingEngine(records)

    result = engine.rank_airports(
        limit=None,
    )

    assert result["counts"]["ranked_airports"] == 4

    assert result["counts"]["unscored_airports"] == 1

    assert [
        row["airport_code"]
        for row in result["results"]
    ] == [
        "AAA", "BBB", "CCC", "DDD",
    ]

    result = engine.rank_airports(
        states=["NY"],
    )

    row = result["results"][0]

    assert row["airport_code"] == "CCC"
    assert row["national_rank"] == 2
    assert row["filtered_rank"] == 1
    assert row["score"] == 80

    # Missing scores must not be ranked.
    summary = engine.get_airport_summary("EEE")

    assert summary["national_rank"] is None
    assert summary["score"] is None

    # A medium hub has its own peer ranking.
    summary = engine.get_airport_summary("DDD")

    assert summary["national_rank"] == 4
    assert summary["peer_rank"] == 1

    print("Ranking tests passed")


def test_filters():

    records = [
        make_record(
            "AAA", 90,
            state="CA",
            passengers=2000000,
        ),

        make_record(
            "BBB", 80,
            state="MA",
            passengers=1000000,
            coverage=85,
        ),

        make_record(
            "CCC", 70,
            state="ME",
            hub="S",
            passengers=500000,
        ),

        make_record(
            "DDD", 60,
            state="FL",
            hub="M",
            passengers=3000000,
        ),
    ]

    engine = AirportRankingEngine(records)

    result = engine.rank_airports(
        region="New England",
        limit=None,
    )

    assert [
        row["airport_code"]
        for row in result["results"]
    ] == ["BBB", "CCC"]

    result = engine.rank_airports(
        min_enplanements=2000000,
        limit=None,
    )

    assert [
        row["airport_code"]
        for row in result["results"]
    ] == ["AAA", "DDD"]

    result = engine.rank_airports(
        min_coverage_pct=100,
        limit=None,
    )

    assert len(result["results"]) == 3

    result = engine.rank_airports(
        hub_types=["L"],
        limit=None,
    )

    assert len(result["results"]) == 2

    result = engine.rank_airports(
        min_score=80,
        limit=None,
    )

    assert len(result["results"]) == 2

    result = engine.rank_airports(
        region="New England",
        states=["CA"],
    )

    assert result["results"] == []

    result = engine.rank_airports(
        limit=1,
    )

    assert result["counts"]["ranked_airports"] == 4
    assert result["counts"]["returned_airports"] == 1

    print("Filter tests passed")


def test_comparison():

    engine = AirportRankingEngine([
        make_record("AAA", 80, hub="L"),
        make_record("BBB", 60, hub="M"),
        make_record("CCC", None),
    ])

    result = engine.compare_airports(
        ["AAA", "BBB"],
    )

    assert result["same_peer_group"] is False

    assert result["all_scores_available"] is True

    overall = result["category_comparison"]["overall"]

    assert overall["highest_scoring_airports"] == [
        "AAA"
    ]

    assert overall["score_spread"] == 20

    result = engine.compare_airports(
        ["AAA", "CCC"],
    )

    assert result["all_scores_available"] is False

    assert (
        result["category_comparison"]["overall"]
        ["score_spread"]
        is None
    )

    assert (
        result["category_comparison"]["overall"]
        ["highest_scoring_airports"]
        == []
    )

    print("Comparison tests passed")


def test_invalid_inputs():

    records = [
        make_record("AAA", 80),
        make_record("BBB", 60),
    ]

    engine = AirportRankingEngine(records)

    invalid_calls = [
        lambda: engine.rank_airports(category="invalid"),
        lambda: engine.rank_airports(limit=0),
        lambda: engine.rank_airports(limit=True),
        lambda: engine.rank_airports(min_coverage_pct=101),
        lambda: engine.rank_airports(min_score=-1),
        lambda: engine.rank_airports(hub_types=["invalid"]),
        lambda: engine.rank_airports(
            min_enplanements=1000,
            max_enplanements=500,
        ),
        lambda: engine.compare_airports(["AAA"]),
        lambda: AirportRankingEngine([
            records[0], records[0]
        ]),
    ]

    for call in invalid_calls:

        try:
            call()
        except ValueError:
            pass
        else:
            raise AssertionError(
                "Invalid input was accepted."
            )

    try:
        engine.get_airport("UNKNOWN")
    except KeyError:
        pass
    else:
        raise AssertionError(
            "Unknown airport was accepted."
        )

    print("Invalid input tests passed")


def validate_full_dataset(engine):

    for category in VALID_CATEGORIES:

        result = engine.rank_airports(
            category=category,
            limit=None,
        )

        rows = result["results"]

        expected_count = sum(
            get_score(record, category) is not None
            for record in engine.records.values()
        )

        assert len(rows) == expected_count

        assert len(rows) == len({
            row["airport_code"]
            for row in rows
        })

        scores = [
            row["score"]
            for row in rows
        ]

        assert scores == sorted(
            scores,
            reverse=True,
        )

        for index, row in enumerate(rows):

            if index == 0:

                assert row["national_rank"] == 1

            elif row["score"] == rows[index - 1]["score"]:

                assert (
                    row["national_rank"]
                    == rows[index - 1]["national_rank"]
                )

            else:

                assert row["national_rank"] == index + 1

            assert (
                row["national_rank"]
                == row["filtered_rank"]
            )

        # Geographic filtering must preserve national ranks
        # and original scores.
        filtered = engine.rank_airports(
            category=category,
            region="New England",
            limit=None,
        )

        original = {
            row["airport_code"]: row
            for row in rows
        }

        for row in filtered["results"]:

            reference = original[row["airport_code"]]

            assert row["score"] == reference["score"]

            assert (
                row["national_rank"]
                == reference["national_rank"]
            )

            assert (
                row["peer_rank"]
                == reference["peer_rank"]
            )

    print("Full dataset validation passed")


def print_ranking(title, result):

    print(f"\n=== {title} ===")

    print(
        json.dumps(
            result["counts"],
            indent=2,
        )
    )

    if not result["results"]:

        print("No matching airports.")
        return

    df = pd.DataFrame(result["results"])

    columns = [
        "airport_code",
        "airport_name",
        "state_code",
        "hub_type",
        "enplanements",
        "score",
        "coverage_pct",
        "national_rank",
        "peer_rank",
        "filtered_rank",
    ]

    print(
        df[columns].to_string(index=False)
    )


def main():
    test_regions()
    test_ranking()
    test_filters()
    test_comparison()
    test_invalid_inputs()

if __name__ == "__main__":
    main()
