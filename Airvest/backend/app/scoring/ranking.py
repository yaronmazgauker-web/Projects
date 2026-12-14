
from collections import defaultdict
from math import isfinite

from app.scoring.config import (
    CATEGORY_WEIGHTS,
    CATEGORY_LABELS,
    HUB_GROUPS,
    SCORING_MODEL_VERSION,
)

from app.scoring.engine import is_valid_score

from app.scoring.regions import get_region_states


VALID_CATEGORIES = (
    "overall",
    *CATEGORY_WEIGHTS.keys(),
)


def normalize_category(category):

    category = str(category).strip().lower()

    if category not in VALID_CATEGORIES:
        raise ValueError(
            f"Unknown category: {category}. "
            f"Available categories: {VALID_CATEGORIES}"
        )

    return category


def normalize_codes(values):

    if values is None:
        return None

    if isinstance(values, str):
        values = [values]

    return {
        str(value).strip().upper()
        for value in values
        if str(value).strip()
    }


def normalize_hub_filters(values):

    values = normalize_codes(values)

    if values is None:
        return None

    mapping = {
        key.upper(): key
        for key in HUB_GROUPS
    }

    mapping.update({
        label.upper(): key
        for key, label in HUB_GROUPS.items()
    })

    unknown = values - set(mapping)

    if unknown:
        raise ValueError(
            f"Unknown hub types: {sorted(unknown)}"
        )

    return {
        mapping[value]
        for value in values
    }


def get_score_data(record, category):

    scoring = record.get("scoring", {})

    if category == "overall":
        return scoring.get("overall", {})

    return scoring.get(
        "categories", {}
    ).get(category, {})


def get_score(record, category):

    data = get_score_data(record, category)

    score = data.get("score")

    if (
        data.get("status") != "scored"
        or not is_valid_score(score)
    ):
        return None

    return score


def get_coverage(record, category):

    return get_score_data(
        record,
        category,
    ).get("coverage_pct", 0.0)


def get_enplanements(record):

    return record.get(
        "features", {}
    ).get("enplanements")


def validate_number(name, value, minimum=0, maximum=None):

    if value is None:
        return

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
    ):
        raise ValueError(f"Invalid {name}: {value}")

    if value < minimum:
        raise ValueError(
            f"{name} must be at least {minimum}."
        )

    if maximum is not None and value > maximum:
        raise ValueError(
            f"{name} must be at most {maximum}."
        )


def sort_records(records, category):

    valid_records = [
        record
        for record in records
        if get_score(record, category) is not None
    ]

    return sorted(
        valid_records,
        key=lambda record: (
            -get_score(record, category),
            record["airport_code"],
        ),
    )


def build_rank_map(records, category):
    """
    Competition ranking.

    Example:
    Scores: 90, 80, 80, 70
    Ranks:   1,  2,  2,  4
    """

    ordered = sort_records(records, category)

    ranks = {}

    previous_score = None
    current_rank = None

    for index, record in enumerate(ordered, start=1):

        score = get_score(record, category)

        if previous_score is None or score != previous_score:
            current_rank = index

        ranks[record["airport_code"]] = current_rank

        previous_score = score

    return ranks


class AirportRankingEngine:

    def __init__(self, records):

        self.records = {}
        self.national_ranks = {}
        self.peer_ranks = {}
        self.national_counts = {}
        self.peer_counts = {}

        for record in records:

            if "scoring" not in record:
                raise ValueError(
                    "All airports must be scored before ranking."
                )

            code = str(
                record.get("airport_code") or ""
            ).strip().upper()

            if not code:
                raise ValueError("Missing airport code.")

            if code in self.records:
                raise ValueError(
                    f"Duplicate airport: {code}"
                )

            self.records[code] = {
                **record,
                "airport_code": code,
            }

        self._build_rankings()


    def _build_rankings(self):

        records = list(self.records.values())

        peer_groups = defaultdict(list)

        for record in records:

            hub_type = record["scoring"].get(
                "peer_group",
                "Unclassified",
            )

            peer_groups[hub_type].append(record)

        for category in VALID_CATEGORIES:

            national = build_rank_map(
                records,
                category,
            )

            self.national_ranks[category] = national

            self.national_counts[category] = len(national)

            self.peer_ranks[category] = {}
            self.peer_counts[category] = {}

            for hub_type, group in peer_groups.items():

                ranks = build_rank_map(
                    group,
                    category,
                )

                self.peer_ranks[category].update(ranks)

                self.peer_counts[category][hub_type] = (
                    len(ranks)
                )


    def get_airport(self, airport_code):

        code = str(airport_code).strip().upper()

        if code not in self.records:
            raise KeyError(
                f"Unknown airport: {code}"
            )

        return self.records[code]


    def get_airport_summary(
        self,
        airport_code,
        category="overall",
    ):

        category = normalize_category(category)

        record = self.get_airport(airport_code)

        code = record["airport_code"]

        scoring = record["scoring"]

        hub_type = scoring.get(
            "peer_group",
            "Unclassified",
        )

        score_data = get_score_data(
            record,
            category,
        )

        return {
            "airport_code": code,
            "airport_name": record.get("airport_name"),
            "city": record.get("city"),
            "state_code": record.get("state_code"),
            "hub_type": hub_type,
            "hub_label": HUB_GROUPS.get(hub_type, hub_type),

            "enplanements": get_enplanements(record),

            "category": category,
            "score": get_score(record, category),
            "coverage_pct": get_coverage(record, category),
            "status": score_data.get("status"),
            "eligible": scoring.get("eligible"),

            "national_rank": (
                self.national_ranks[category].get(code)
            ),

            "national_rank_count": (
                self.national_counts[category]
            ),

            "peer_rank": (
                self.peer_ranks[category].get(code)
            ),

            "peer_rank_count": (
                self.peer_counts[category].get(hub_type, 0)
            ),

            "scores": {
                name: get_score(record, name)
                for name in VALID_CATEGORIES
            },

            "current_period": record.get("current_period"),
            "forecast_base_year": record.get(
                "forecast_base_year"
            ),
        }


    def rank_airports(
        self,
        category="overall",
        states=None,
        region=None,
        hub_types=None,
        min_enplanements=None,
        max_enplanements=None,
        min_coverage_pct=None,
        min_score=None,
        limit=10,
    ):

        category = normalize_category(category)

        states = normalize_codes(states)

        hub_types = normalize_hub_filters(hub_types)

        validate_number(
            "min_enplanements",
            min_enplanements,
        )

        validate_number(
            "max_enplanements",
            max_enplanements,
        )

        validate_number(
            "min_coverage_pct",
            min_coverage_pct,
            maximum=100,
        )

        validate_number(
            "min_score",
            min_score,
            maximum=100,
        )

        if (
            min_enplanements is not None
            and max_enplanements is not None
            and min_enplanements > max_enplanements
        ):
            raise ValueError(
                "Minimum enplanements cannot exceed maximum."
            )

        if limit is not None:

            if type(limit) is not int or limit <= 0:
                raise ValueError(
                    "Limit must be a positive integer."
                )

        # State and region filters use intersection.
        if region is not None:

            region_states = set(
                get_region_states(region)
            )

            states = (
                region_states
                if states is None
                else states & region_states
            )

        matched = []

        for record in self.records.values():

            state = record.get("state_code")

            hub_type = record["scoring"].get(
                "peer_group",
                "Unclassified",
            )

            if states is not None and state not in states:
                continue

            if (
                hub_types is not None
                and hub_type not in hub_types
            ):
                continue

            passengers = get_enplanements(record)

            if min_enplanements is not None:

                if (
                    passengers is None
                    or passengers < min_enplanements
                ):
                    continue

            if max_enplanements is not None:

                if (
                    passengers is None
                    or passengers > max_enplanements
                ):
                    continue

            matched.append(record)

        scored = [
            record
            for record in matched
            if get_score(record, category) is not None
        ]

        filtered = []

        for record in scored:

            score = get_score(record, category)

            coverage = get_coverage(record, category)

            if (
                min_coverage_pct is not None
                and coverage < min_coverage_pct
            ):
                continue

            if min_score is not None and score < min_score:
                continue

            filtered.append(record)

        ordered = sort_records(filtered, category)

        filtered_ranks = build_rank_map(
            ordered,
            category,
        )

        selected = (
            ordered
            if limit is None
            else ordered[:limit]
        )

        results = []

        for record in selected:

            code = record["airport_code"]

            summary = self.get_airport_summary(
                code,
                category,
            )

            summary["filtered_rank"] = (
                filtered_ranks[code]
            )

            summary["filtered_rank_count"] = len(ordered)

            results.append(summary)

        return {
            "category": category,

            "category_label": CATEGORY_LABELS.get(
                category,
                "Overall Opportunity",
            ),

            "model_version": SCORING_MODEL_VERSION,

            "filters": {
                "states": (
                    sorted(states)
                    if states is not None
                    else None
                ),
                "region": region,
                "hub_types": (
                    sorted(hub_types)
                    if hub_types is not None
                    else None
                ),
                "min_enplanements": min_enplanements,
                "max_enplanements": max_enplanements,
                "min_coverage_pct": min_coverage_pct,
                "min_score": min_score,
                "limit": limit,
            },

            "counts": {
                "total_airports": len(self.records),
                "matched_airports": len(matched),
                "scored_airports": len(scored),
                "unscored_airports": (
                    len(matched) - len(scored)
                ),
                "excluded_by_score_filters": (
                    len(scored) - len(filtered)
                ),
                "ranked_airports": len(ordered),
                "returned_airports": len(results),
            },

            "results": results,

            "limitations": [
                "Scores are relative to nationwide hub peers.",
                "Geographic filtering does not change scores.",
                "Missing scores do not imply low opportunity.",
                "Scores are screening indicators, not financial returns.",
                "Cross-hub scores do not measure absolute investment scale.",
            ],
        }


    def get_score_breakdown(
        self,
        airport_code,
        category="overall",
    ):

        category = normalize_category(category)

        record = self.get_airport(airport_code)

        summary = self.get_airport_summary(
            airport_code,
            category,
        )

        scoring = record["scoring"]

        if category == "overall":

            return {
                "airport": summary,
                "overall": scoring["overall"],
                "categories": scoring["categories"],
                "forecast_validation": record.get(
                    "forecast_validation", {}
                ),
            }

        category_data = get_score_data(
            record,
            category,
        )

        contributions = category_data.get(
            "metric_contributions", {}
        )

        available = [
            {
                "metric": metric,
                **data,
            }
            for metric, data in contributions.items()
            if data.get("contribution") is not None
        ]

        available.sort(
            key=lambda data: (
                -data["contribution"],
                data["metric"],
            )
        )

        return {
            "airport": summary,
            "category": category_data,
            "metric_contributions": available,
            "missing_metrics": category_data.get(
                "missing_metrics", []
            ),
            "forecast_validation": record.get(
                "forecast_validation", {}
            ),
        }


    def compare_airports(
        self,
        airport_codes,
        category="overall",
    ):

        category = normalize_category(category)

        if isinstance(airport_codes, str):
            raise ValueError(
                "Provide a list of airport codes."
            )

        codes = list(dict.fromkeys(
            str(code).strip().upper()
            for code in airport_codes
        ))

        if len(codes) < 2:
            raise ValueError(
                "At least two unique airports are required."
            )

        summaries = [
            self.get_airport_summary(code, category)
            for code in codes
        ]

        valid = [
            summary
            for summary in summaries
            if summary["score"] is not None
        ]

        hub_types = {
            summary["hub_type"]
            for summary in summaries
        }

        same_peer_group = len(hub_types) == 1

        category_comparison = {}

        for name in VALID_CATEGORIES:

            scores = {
                code: get_score(
                    self.get_airport(code),
                    name,
                )
                for code in codes
            }

            complete = all(
                value is not None
                for value in scores.values()
            )

            category_comparison[name] = {
                "scores": scores,
                "all_scores_available": complete,
                "highest_scoring_airports": (
                    [
                        code
                        for code, score in scores.items()
                        if score == max(scores.values())
                    ]
                    if complete
                    else []
                ),
                "score_spread": (
                    round(
                        max(scores.values())
                        - min(scores.values()),
                        4,
                    )
                    if complete
                    else None
                ),
            }

        limitations = [
            "Scores indicate relative opportunity, not ROI."
        ]

        if not same_peer_group:

            limitations.append(
                "Airports belong to different hub peer groups. "
                "Compare raw metrics and activity scale as well."
            )

        if len(valid) != len(summaries):

            limitations.append(
                "Some airports have insufficient data for scoring."
            )

        return {
            "category": category,
            "airport_count": len(codes),
            "same_peer_group": same_peer_group,
            "all_scores_available": (
                len(valid) == len(summaries)
            ),

            "airports": summaries,

            "category_comparison": category_comparison,

            "raw_features": {
                code: self.get_airport(code).get(
                    "features", {}
                )
                for code in codes
            },

            "data_quality": {
                code: self.get_airport(code).get(
                    "data_quality", {}
                )
                for code in codes
            },

            "limitations": limitations,
        }
