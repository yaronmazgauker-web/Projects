import pandas as pd

df = pd.read_csv("forecast_validation.csv")

for year, group in df.groupby("fiscal_year"):

    valid = group[
        (group["months"] == 12)
        & (group["actual_passengers"] > 0)
        & (group["forecast_passengers"].notna())
    ].copy()

    print(f"\n{'=' * 60}")
    print(f"Fiscal Year {year}")
    print(f"{'=' * 60}")

    print(f"Total airports: {len(group)}")
    print(f"Validated airports: {len(valid)}")

    if valid.empty:
        print("No comparable data")
        continue

    actual = valid["actual_passengers"]
    forecast = valid["forecast_passengers"]

    error = forecast - actual

    mape = (error.abs() / actual).mean() * 100

    wape = error.abs().sum() / actual.sum() * 100

    bias = error.sum() / actual.sum() * 100

    print(f"Airport coverage: {len(valid) / len(group):.2%}")

    print(f"Actual passengers: {actual.sum():,.0f}")
    print(f"Forecast passengers: {forecast.sum():,.0f}")

    print(f"MAPE: {mape:.2f}%")
    print(f"WAPE: {wape:.2f}%")
    print(f"Bias: {bias:+.2f}%")

    print(f"Weighted agreement: {100 - wape:.2f}%")

    print("\nAirports within error thresholds:")

    for threshold in [5, 10, 15, 20]:

        share = (
            valid["absolute_percentage_error"]
            <= threshold
        ).mean() * 100

        print(f"Within {threshold}% error: {share:.2f}%")

    print("\nSelected airports:")

    selected = valid[
        valid["airport_code"].isin(
            ["SFO", "LAX", "SNA", "ANC"]
        )
    ]

    print(
        selected[
            [
                "airport_code",
                "actual_passengers",
                "forecast_passengers",
                "percentage_error",
                "agreement_pct",
            ]
        ].to_string(index=False)
    )

    print("\nResults by hub type:")

    for hub, airports in valid.groupby(
        "hub_type",
        dropna=False,
    ):

        a = airports["actual_passengers"]
        f = airports["forecast_passengers"]

        hub_wape = (
            (f - a).abs().sum()
            / a.sum()
            * 100
        )

        print(
            f"Hub {hub}: "
            f"Airports={len(airports)}, "
            f"WAPE={hub_wape:.2f}%, "
            f"Agreement={100 - hub_wape:.2f}%"
        )