
from bisect import bisect_left, bisect_right
from collections import defaultdict
from math import isfinite

from app.scoring.config import (
    HUB_GROUPS,
    SCORING_METRICS,
    METRIC_NORMALIZATION,
    METRIC_HIGHER_IS_BETTER,
    MIN_PEER_GROUP_SIZE,
    PERCENTILE,
    POSITIVE_PERCENTILE,
)


def clean_numeric_value(value):
    """
    Convert a value to a finite float.
    Missing or invalid values remain None.
    """

    if value is None or isinstance(value, bool):
        return None

    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not isfinite(value):
        return None

    return value


def normalize_hub_type(hub_type):

    value = str(hub_type or "").strip().upper()

    if value in HUB_GROUPS:
        return value

    return "Unclassified"


def calculate_percentile(
    value,
    sorted_values,
    higher_is_better=True,
    method=PERCENTILE,
):
    """
    Calculate a midrank percentile against sorted peer values.

    sorted_values must contain only valid numeric values
    and must be sorted in ascending order.
    """

    value = clean_numeric_value(value)

    if value is None or not sorted_values:
        return None

    if method not in (PERCENTILE, POSITIVE_PERCENTILE):
        raise ValueError(
            f"Unsupported normalization method: {method}"
        )

    if method == POSITIVE_PERCENTILE:

        if not higher_is_better:
            raise ValueError(
                "Positive percentile requires higher-is-better."
            )

        if value <= 0:
            return 0.0

    n = len(sorted_values)

    lower = bisect_left(sorted_values, value)
    upper = bisect_right(sorted_values, value)

    equal = upper - lower

    percentile = 100.0 * (
        lower + 0.5 * equal
    ) / n

    if not higher_is_better:
        percentile = 100.0 - percentile

    return round(
        max(0.0, min(100.0, percentile)),
        4,
    )


def is_airport_eligible(record):
    """
    Basic eligibility for investment opportunity scoring.

    Airports must have complete current passenger coverage
    and positive observed passenger activity.
    """

    quality = record.get("data_quality", {})
    features = record.get("features", {})

    if quality.get("current_passenger_complete") is not True:
        return False

    passengers = clean_numeric_value(
        features.get("enplanements")
    )

    return passengers is not None and passengers > 0


def get_valid_metric_value(record, metric):
    """
    Apply scoring-specific data quality requirements.

    Raw features are preserved for analytical use.
    """

    features = record.get("features", {})
    quality = record.get("data_quality", {})

    value = clean_numeric_value(features.get(metric))

    if value is None:
        return None

    # Forecast values remain available for analysis,
    # but require an observed baseline for scoring.
    if metric.startswith("forecast_"):

        if quality.get("forecast_available") is not True:
            return None

        if (
            quality.get("forecast_actual_baseline_complete")
            is not True
        ):
            return None

    return value


class PeerGroupNormalizer:

    def __init__(
        self,
        min_peer_group_size=MIN_PEER_GROUP_SIZE,
    ):

        if min_peer_group_size < 2:
            raise ValueError(
                "Peer group size must be at least 2."
            )

        self.min_peer_group_size = min_peer_group_size

        self.distributions = {}
        self.peer_group_sizes = {}
        self.is_fitted = False


    def fit(self, records):
        """
        Build nationwide peer distributions.

        Only eligible airports and valid metric values
        participate in the reference distributions.
        """

        distributions = defaultdict(list)
        group_sizes = defaultdict(int)
        seen_airports = set()

        for record in records:

            airport_code = record.get("airport_code")

            if not airport_code:
                raise ValueError("Missing airport code.")

            airport_code = airport_code.strip().upper()

            if airport_code in seen_airports:
                raise ValueError(
                    f"Duplicate airport: {airport_code}"
                )

            seen_airports.add(airport_code)

            if not is_airport_eligible(record):
                continue

            hub_type = normalize_hub_type(
                record.get("hub_type")
            )

            group_sizes[hub_type] += 1

            for metric in SCORING_METRICS:

                value = get_valid_metric_value(
                    record,
                    metric,
                )

                if value is None:
                    continue

                distributions[
                    (hub_type, metric)
                ].append(value)

        self.distributions = {
            key: sorted(values)
            for key, values in distributions.items()
        }

        self.peer_group_sizes = dict(group_sizes)
        self.is_fitted = True

        return self


    def normalize_metric(self, record, metric):

        if not self.is_fitted:
            raise RuntimeError(
                "Normalizer must be fitted first."
            )

        if metric not in SCORING_METRICS:
            raise ValueError(
                f"Unknown scoring metric: {metric}"
            )

        hub_type = normalize_hub_type(
            record.get("hub_type")
        )

        raw_value = clean_numeric_value(
            record.get("features", {}).get(metric)
        )

        valid_value = get_valid_metric_value(
            record,
            metric,
        )

        distribution = self.distributions.get(
            (hub_type, metric),
            [],
        )

        peer_count = len(distribution)

        method = METRIC_NORMALIZATION[metric]

        result = {
            "raw_value": raw_value,
            "score": None,
            "method": method,
            "peer_group": hub_type,
            "peer_count": peer_count,
            "status": None,
        }

        if not is_airport_eligible(record):

            result["status"] = "airport_not_eligible"
            return result

        if raw_value is None:

            result["status"] = "missing_value"
            return result

        if valid_value is None:

            result["status"] = "insufficient_data_quality"
            return result

        if peer_count < self.min_peer_group_size:

            result["status"] = "insufficient_peers"
            return result

        result["score"] = calculate_percentile(
            value=valid_value,
            sorted_values=distribution,
            higher_is_better=(
                METRIC_HIGHER_IS_BETTER[metric]
            ),
            method=method,
        )

        result["status"] = "normalized"

        return result


    def transform(self, record):
        """
        Normalize all configured scoring metrics
        for a single airport.
        """

        if not self.is_fitted:
            raise RuntimeError(
                "Normalizer must be fitted first."
            )

        normalized_metrics = {
            metric: self.normalize_metric(record, metric)
            for metric in SCORING_METRICS
        }

        available_count = sum(
            metric["score"] is not None
            for metric in normalized_metrics.values()
        )

        total_count = len(SCORING_METRICS)

        return {
            **record,

            "normalization": {
                "eligible": is_airport_eligible(record),

                "peer_group": normalize_hub_type(
                    record.get("hub_type")
                ),

                "peer_group_size": self.peer_group_sizes.get(
                    normalize_hub_type(record.get("hub_type")),
                    0,
                ),

                "available_metric_count": available_count,

                "total_metric_count": total_count,

                "metric_availability_pct": round(
                    100.0 * available_count / total_count,
                    4,
                ),

                "metrics": normalized_metrics,
            },
        }


    def transform_all(self, records):

        return [
            self.transform(record)
            for record in records
        ]


    def fit_transform(self, records):

        records = list(records)

        self.fit(records)

        return self.transform_all(records)


    def get_peer_group_summary(self):

        if not self.is_fitted:
            raise RuntimeError(
                "Normalizer must be fitted first."
            )

        return {
            hub_type: {
                "eligible_airports": self.peer_group_sizes.get(
                    hub_type,
                    0,
                ),

                "metrics": {
                    metric: len(
                        self.distributions.get(
                            (hub_type, metric),
                            [],
                        )
                    )
                    for metric in SCORING_METRICS
                },
            }
            for hub_type in HUB_GROUPS
        }
