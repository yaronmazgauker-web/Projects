
import numpy as np
import pandas as pd


INPUT_FILE = "forecast_validation.csv"

METHODS = {
    "Official FAA": "official_forecast",
    "Rebased FAA": "rebased_forecast",
    "Naive": "naive_forecast",
}


def load_data():

    df = pd.read_csv(INPUT_FILE)

    df["hub_type"] = df["hub_type"].fillna(
        "Unclassified"
    )

    if df.duplicated(
        ["airport_code", "fiscal_year"]
    ).any():
        raise ValueError(
            "Duplicate airport-year records found"
        )

    columns = [
        "airport_code",
        "actual_passengers",
        "forecast_passengers",
        "months",
    ]

    df_2025 = df.loc[
        df["fiscal_year"] == 2025,
        columns + ["name", "hub_type"],
    ].rename(
        columns={
            "actual_passengers": "actual_2025",
            "forecast_passengers": "faa_2025",
            "months": "months_2025",
        }
    )

    df_2026 = df.loc[
        df["fiscal_year"] == 2026,
        columns,
    ].rename(
        columns={
            "actual_passengers": "actual_2026",
            "forecast_passengers": "faa_2026",
            "months": "months_2026",
        }
    )

    merged = df_2025.merge(
        df_2026,
        on="airport_code",
        how="inner",
        validate="one_to_one",
    )

    valid = merged[
        (merged["months_2025"] == 12)
        & (merged["months_2026"] == 12)
        & (merged["actual_2025"] > 0)
        & (merged["actual_2026"] > 0)
        & (merged["faa_2025"] > 0)
        & (merged["faa_2026"] >= 0)
    ].copy()

    print("DATA COVERAGE")
    print("-" * 70)
    print(f"Total airports: {len(merged)}")
    print(f"Comparable airports: {len(valid)}")
    print(f"Excluded airports: {len(merged) - len(valid)}")
    print(f"Coverage: {len(valid) / len(merged):.2%}")

    if valid.empty:
        raise ValueError("No comparable airports")

    return valid


def generate_forecasts(df):

    df = df.copy()

    # Original FAA forecast
    df["official_forecast"] = df["faa_2026"]

    # FAA forecast growth multiplier
    df["faa_growth_multiplier"] = (
        df["faa_2026"] / df["faa_2025"]
    )

    # Rebased FAA forecast
    df["rebased_forecast"] = (
        df["actual_2025"]
        * df["faa_growth_multiplier"]
    )

    # No-growth benchmark
    df["naive_forecast"] = df["actual_2025"]

    # Actual and forecast growth rates
    df["actual_growth_pct"] = (
        df["actual_2026"] / df["actual_2025"] - 1
    ) * 100

    df["faa_growth_pct"] = (
        df["faa_growth_multiplier"] - 1
    ) * 100

    for name, column in METHODS.items():

        prefix = column.replace("_forecast", "")

        error = df[column] - df["actual_2026"]

        df[f"{prefix}_error"] = error

        df[f"{prefix}_absolute_error"] = error.abs()

        df[f"{prefix}_ape"] = (
            error.abs() / df["actual_2026"] * 100
        )

    return df


def calculate_metrics(actual, predicted):

    actual = actual.to_numpy(dtype=float)
    predicted = predicted.to_numpy(dtype=float)

    error = predicted - actual
    absolute_error = np.abs(error)
    ape = absolute_error / actual * 100

    wape = (
        absolute_error.sum() / actual.sum() * 100
    )

    return {
        "Airports": len(actual),
        "Actual": actual.sum(),
        "Predicted": predicted.sum(),
        "WAPE": wape,
        "Agreement": 100 - wape,
        "MAPE": ape.mean(),
        "Median_APE": np.median(ape),
        "MAE": absolute_error.mean(),
        "RMSE": np.sqrt(np.mean(error ** 2)),
        "Bias": error.sum() / actual.sum() * 100,
        "Within_5_pct": np.mean(ape <= 5) * 100,
        "Within_10_pct": np.mean(ape <= 10) * 100,
        "Within_20_pct": np.mean(ape <= 20) * 100,
    }


def compare_methods(df):

    results = []

    for name, column in METHODS.items():

        metrics = calculate_metrics(
            df["actual_2026"],
            df[column],
        )

        results.append({
            "Method": name,
            **metrics,
        })

    results = pd.DataFrame(results)

    naive_wape = results.loc[
        results["Method"] == "Naive",
        "WAPE",
    ].iloc[0]

    if naive_wape > 0:
        results["Skill_vs_Naive_pct"] = (
            1 - results["WAPE"] / naive_wape
        ) * 100
    else:
        results["Skill_vs_Naive_pct"] = np.nan

    return results.sort_values("WAPE")


def print_comparison(title, df):

    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)

    results = compare_methods(df)

    print(
        results.to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )

    print(
        "\nBest method by WAPE:",
        results.iloc[0]["Method"],
    )

    return results


def compare_by_hub(df):

    results = []

    for hub, group in df.groupby("hub_type"):

        comparison = compare_methods(group)

        comparison.insert(0, "Hub", hub)

        results.append(comparison)

    return pd.concat(
        results,
        ignore_index=True,
    )


def compare_by_size(df):

    groups = {
        "Under 10K": df["actual_2025"] < 10_000,

        "10K-100K": (
            (df["actual_2025"] >= 10_000)
            & (df["actual_2025"] < 100_000)
        ),

        "100K-1M": (
            (df["actual_2025"] >= 100_000)
            & (df["actual_2025"] < 1_000_000)
        ),

        "Over 1M": df["actual_2025"] >= 1_000_000,
    }

    results = []

    for name, mask in groups.items():

        group = df[mask]

        if group.empty:
            continue

        comparison = compare_methods(group)

        comparison.insert(0, "Size", name)

        results.append(comparison)

    return pd.concat(
        results,
        ignore_index=True,
    )


def analyze_airport_winners(df):

    errors = df[
        [
            "official_absolute_error",
            "rebased_absolute_error",
            "naive_absolute_error",
        ]
    ].copy()

    errors.columns = list(METHODS.keys())

    minimum_error = errors.min(axis=1)

    winners = errors.eq(
        minimum_error,
        axis=0,
    )

    unique_winner = winners.sum(axis=1) == 1

    print("\n" + "=" * 70)
    print("AIRPORT-LEVEL WINNERS")
    print("=" * 70)

    for method in METHODS:

        count = (
            winners[method] & unique_winner
        ).sum()

        print(
            f"{method}: {count} airports "
            f"({count / len(df):.2%})"
        )

    ties = (~unique_winner).sum()

    print(f"Ties: {ties} airports")

    rebased_better = (
        df["rebased_absolute_error"]
        < df["official_absolute_error"]
    ).sum()

    print(
        f"\nRebased better than Official: "
        f"{rebased_better}/{len(df)} "
        f"({rebased_better / len(df):.2%})"
    )


def analyze_outliers(df):

    print("\n" + "=" * 70)
    print("TOP 15 OFFICIAL FAA PERCENTAGE ERRORS")
    print("=" * 70)

    columns = [
        "airport_code",
        "hub_type",
        "actual_2025",
        "actual_2026",
        "official_forecast",
        "rebased_forecast",
        "naive_forecast",
        "official_ape",
        "rebased_ape",
        "naive_ape",
    ]

    print(
        df.nlargest(15, "official_ape")[columns]
        .to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )

    print("\n" + "=" * 70)
    print("TOP 15 OFFICIAL FAA ABSOLUTE ERRORS")
    print("=" * 70)

    print(
        df.nlargest(
            15,
            "official_absolute_error",
        )[columns].to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )


def main():

    df = load_data()

    df = generate_forecasts(df)

    overall = print_comparison(
        "OVERALL FORECAST COMPARISON - FY2026",
        df,
    )

    # Sensitivity analysis using baseline-year size
    significant = df[
        df["actual_2025"] >= 10_000
    ]

    if not significant.empty:
        print_comparison(
            "AIRPORTS WITH AT LEAST 10,000 "
            "PASSENGERS IN FY2025",
            significant,
        )

    hub_results = compare_by_hub(df)

    print("\n" + "=" * 100)
    print("COMPARISON BY HUB TYPE")
    print("=" * 100)

    print(
        hub_results[
            [
                "Hub",
                "Method",
                "Airports",
                "WAPE",
                "Median_APE",
                "Bias",
                "Skill_vs_Naive_pct",
            ]
        ].to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )

    size_results = compare_by_size(df)

    print("\n" + "=" * 100)
    print("COMPARISON BY AIRPORT SIZE")
    print("=" * 100)

    print(
        size_results[
            [
                "Size",
                "Method",
                "Airports",
                "WAPE",
                "MAPE",
                "Median_APE",
                "Bias",
            ]
        ].to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )

    print("\n" + "=" * 100)
    print("SELECTED AIRPORTS")
    print("=" * 100)

    selected = df[
        df["airport_code"].isin(
            ["SFO", "LAX", "SNA", "ANC"]
        )
    ]

    print(
        selected[
            [
                "airport_code",
                "actual_2025",
                "actual_2026",
                "official_forecast",
                "rebased_forecast",
                "naive_forecast",
                "official_ape",
                "rebased_ape",
                "naive_ape",
                "actual_growth_pct",
                "faa_growth_pct",
            ]
        ].to_string(
            index=False,
            float_format=lambda x: f"{x:,.2f}",
        )
    )

    analyze_airport_winners(df)

    analyze_outliers(df)

    # Export results
    df.to_csv(
        "forecast_comparison_airports.csv",
        index=False,
    )

    overall.to_csv(
        "forecast_comparison_summary.csv",
        index=False,
    )

    hub_results.to_csv(
        "forecast_comparison_by_hub.csv",
        index=False,
    )

    size_results.to_csv(
        "forecast_comparison_by_size.csv",
        index=False,
    )

    print("\nAll forecast comparisons completed!")


if __name__ == "__main__":
    main()
