"""Benchmark weekly sales forecasts and estimate observational price elasticity."""

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

LAGS = (1, 2, 3, 4, 52)
FEATURES = (
    "lag_1", "lag_2", "lag_3", "lag_4", "lag_52", "mean_4",
    "price", "price_relative", "season_sin", "season_cos",
)
DAILY_COLUMNS = ("id", "cat_id", "date", "wm_yr_wk", "units", "sell_price_usd")


def weekly_panel(source: Path | BinaryIO) -> pd.DataFrame:
    """Aggregate complete M5 retail weeks with a consistent positive recorded price."""
    daily = pd.read_csv(source, usecols=DAILY_COLUMNS)
    daily["date"] = pd.to_datetime(daily["date"], format="%Y-%m-%d", errors="raise")
    if daily[list(DAILY_COLUMNS[:-1])].isna().any().any():
        raise ValueError("Missing identifiers, dates, week codes, or units in daily panel")
    if daily.duplicated(["id", "date"]).any():
        raise ValueError("Duplicate series dates in the daily panel")
    if not np.isfinite(daily["units"]).all() or (daily["units"] < 0).any():
        raise ValueError("Daily units must be finite and nonnegative")
    prices = daily["sell_price_usd"].dropna()
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("Recorded prices must be finite and positive")

    weekly = daily.groupby(["id", "cat_id", "wm_yr_wk"], as_index=False).agg(
        units=("units", "sum"), week=("date", "min"), last_day=("date", "max"),
        days=("date", "size"), priced_days=("sell_price_usd", "count"),
        price_levels=("sell_price_usd", "nunique"), price=("sell_price_usd", "first"),
    )
    if (weekly["price_levels"] > 1).any():
        raise ValueError("Multiple prices in a single SKU-store retail week")
    complete = (
        (weekly["days"] == 7) & (weekly["priced_days"] == 7)
        & ((weekly["last_day"] - weekly["week"]).dt.days == 6)
    )
    return weekly.loc[complete, ["id", "cat_id", "week", "units", "price"]].copy()


def forecast_features(weekly: pd.DataFrame) -> pd.DataFrame:
    """Use exact calendar lags so an unpriced or missing week does not shift history."""
    frame = weekly.copy()
    for lag in LAGS:
        history = weekly[["id", "week", "units"]].copy()
        history["week"] += pd.Timedelta(weeks=lag)
        frame = frame.merge(
            history.rename(columns={"units": f"lag_{lag}"}),
            on=["id", "week"], how="left", validate="one_to_one",
        )
    frame["mean_4"] = frame[["lag_1", "lag_2", "lag_3", "lag_4"]].mean(axis=1, skipna=False)
    prior_price = weekly[["id", "week", "price"]].copy()
    prior_price["week"] += pd.Timedelta(weeks=1)
    frame = frame.merge(
        prior_price.rename(columns={"price": "prior_price"}), on=["id", "week"],
        how="left", validate="one_to_one",
    )
    frame["price_relative"] = frame["price"] / frame["prior_price"]
    season = 2 * np.pi * (frame["week"].dt.dayofyear - 1) / 365.25
    frame["season_sin"] = np.sin(season)
    frame["season_cos"] = np.cos(season)
    frame["seasonal_baseline"] = frame["lag_52"].fillna(frame["mean_4"]).fillna(frame["lag_1"])
    return frame.dropna(subset=["seasonal_baseline"])


def score(actual, predicted) -> dict:
    residual = np.asarray(predicted) - np.asarray(actual)
    total = np.sum(actual)
    return {
        "mae_units": float(np.abs(residual).mean()),
        "wape": float(np.abs(residual).sum() / total) if total else None,
        "bias_units": float(residual.mean()),
    }


def score_forecasts(predictions: pd.DataFrame) -> dict:
    return {
        "test_rows": len(predictions),
        "observed_units": float(predictions["units"].sum()),
        "seasonal_baseline": score(predictions["units"], predictions["seasonal_baseline"]),
        "gradient_boosting": score(predictions["units"], predictions["prediction"]),
        "interval_coverage": float(predictions["covered"].mean()),
    }


def fit_forecaster(training: pd.DataFrame) -> HistGradientBoostingRegressor:
    if training["units"].sum() <= 0:
        raise ValueError("Training sales must include positive units")
    model = HistGradientBoostingRegressor(
        loss="poisson", max_iter=150, max_leaf_nodes=15, l2_regularization=2,
        early_stopping=False, random_state=42,
    )
    return model.fit(training[list(FEATURES)], training["units"])


def next_week_forecast(weekly: pd.DataFrame, training: pd.DataFrame) -> dict:
    """Forecast at last week's observed prices for series active in the latest complete week."""
    latest = weekly["week"].max()
    future = weekly.loc[weekly["week"] == latest].copy()
    future["week"] += pd.Timedelta(weeks=1)
    future["units"] = np.nan
    combined = forecast_features(pd.concat([weekly, future], ignore_index=True))
    upcoming = combined.loc[combined["week"] > latest].sort_values("id").copy()
    with threadpool_limits(limits=2):
        model = fit_forecaster(training)
        upcoming["gradient_boosting_units"] = model.predict(upcoming[list(FEATURES)])
    return {
        "week_start": upcoming["week"].iloc[0].date().isoformat(),
        "price_assumption": "last observed week price held constant",
        "series": upcoming.rename(columns={
            "id": "series_id", "price": "assumed_price_usd",
            "seasonal_baseline": "seasonal_baseline_units",
        })[[
            "series_id", "assumed_price_usd", "seasonal_baseline_units", "gradient_boosting_units"
        ]].to_dict(orient="records"),
    }


def rolling_backtest(frame: pd.DataFrame, folds: int, weeks_per_fold: int) -> dict:
    if frame.empty:
        raise ValueError("The panel has no eligible forecast rows")
    first_week = frame["week"].min()
    last_week = frame["week"].max()
    first_test = last_week - pd.Timedelta(weeks=folds * weeks_per_fold - 1)
    if (first_test - first_week).days < 20 * 7:
        raise ValueError("Use at least 20 eligible training and calibration weeks before evaluation")

    fold_reports = []
    all_predictions = []
    for fold in range(folds):
        start = first_test + pd.Timedelta(weeks=fold * weeks_per_fold)
        end = start + pd.Timedelta(weeks=weeks_per_fold)
        calibration_start = start - pd.Timedelta(weeks=8)
        training = frame.loc[frame["week"] < calibration_start]
        calibration = frame.loc[frame["week"].between(calibration_start, start, inclusive="left")]
        test = frame.loc[frame["week"].between(start, end, inclusive="left")].copy()
        if training.empty or calibration.empty or test.empty:
            raise ValueError(f"Not enough eligible rows around the fold starting {start.date()}")

        with threadpool_limits(limits=2):
            model = fit_forecaster(training)
            calibration_prediction = model.predict(calibration[list(FEATURES)])
            test["prediction"] = model.predict(test[list(FEATURES)])

        low, high = np.quantile(calibration["units"] - calibration_prediction, [0.05, 0.95])
        test["lower"] = (test["prediction"] + low).clip(lower=0)
        test["upper"] = (test["prediction"] + high).clip(lower=0)
        test["covered"] = test["units"].between(test["lower"], test["upper"])
        all_predictions.append(test)
        fold_reports.append({
            "first_test_week": start.date().isoformat(),
            "last_test_week": (end - pd.Timedelta(weeks=1)).date().isoformat(),
            "training_rows": len(training), "calibration_rows": len(calibration),
            **score_forecasts(test),
        })
    predictions = pd.concat(all_predictions)
    overall = score_forecasts(predictions)
    coverage = overall.pop("interval_coverage")
    return {
        "forecast_type": "one week ahead, conditional on the week's selling price",
        **overall,
        "nominal_interval_coverage": 0.90,
        "observed_interval_coverage": coverage,
        "folds": fold_reports,
        "by_series": [
            {"series_id": series, **score_forecasts(rows)}
            for series, rows in predictions.groupby("id", sort=True)
        ],
    }


def elasticity_report(weekly: pd.DataFrame) -> dict:
    """Estimate pooled log-log slopes on positive-sales weeks, with SKU price support."""
    results = {}
    for category, panel in weekly.groupby("cat_id"):
        positive = panel.loc[panel["units"] > 0].copy()
        support = positive.groupby("id")["price"].agg(
            weeks="size", distinct_prices="nunique", minimum_price="min", maximum_price="max"
        )
        varying_ids = support.index[support["distinct_prices"] >= 2]
        results[category] = {
            "positive_sales_weeks": len(positive),
            "zero_sales_weeks_excluded": len(panel) - len(positive),
            "series_with_price_variation": len(varying_ids),
            "price_support": support.reindex(sorted(panel["id"].unique())).astype(object)
            .where(lambda values: values.notna(), None).to_dict(orient="index"),
            "status": "insufficient_price_variation",
        }
        if len(varying_ids) < 10 or positive["week"].nunique() < 26:
            continue

        positive["log_units"] = np.log(positive["units"])
        positive["log_price"] = np.log(positive["price"])
        positive["week_label"] = positive["week"].dt.strftime("%Y-%m-%d")
        with threadpool_limits(limits=2):
            primary = smf.ols("log_units ~ C(id) + C(week_label) + log_price", data=positive)
            if np.linalg.matrix_rank(primary.exog) < primary.exog.shape[1]:
                results[category]["status"] = "rank_deficient"
                continue
            fit = primary.fit(method="qr", cov_type="cluster", cov_kwds={"groups": positive["id"]})
            sensitivity = smf.ols("log_units ~ C(id) + log_price", data=positive).fit()
        low, high = fit.conf_int().loc["log_price"]
        results[category].update({
            "status": "observational_estimate",
            "sku_and_week_fixed_effects": float(fit.params["log_price"]),
            "sku_clustered_95pct_interval": [float(low), float(high)],
            "sku_fixed_effects_only": float(sensitivity.params["log_price"]),
        })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/m5_sample.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/model_report.json"))
    parser.add_argument("--data-source", choices=("m5", "synthetic", "unspecified"), default="unspecified")
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--weeks-per-fold", type=int, default=4)
    args = parser.parse_args()
    if min(args.folds, args.weeks_per_fold) <= 0:
        parser.error("Fold count and weeks per fold must be positive")
    if args.panel.resolve() == args.output.resolve():
        parser.error("Use a separate output path for the model report")
    try:
        with args.panel.open("rb") as panel:
            panel_digest = hashlib.file_digest(panel, "sha256").hexdigest()
            panel.seek(0)
            weekly = weekly_panel(panel)
        features = forecast_features(weekly)
        report = {
            "complete_priced_sku_weeks": len(weekly),
            "forecast": rolling_backtest(features, args.folds, args.weeks_per_fold),
            "next_week_forecast": next_week_forecast(weekly, features),
            "elasticity": elasticity_report(weekly),
        }
        report["provenance"] = {
            "schema_version": 1,
            "data_source": args.data_source,
            "panel_sha256": panel_digest,
            "first_week": weekly["week"].min().date().isoformat(),
            "last_week": weekly["week"].max().date().isoformat(),
            "sku_store_series": int(weekly["id"].nunique()),
            "backtest": {"folds": args.folds, "weeks_per_fold": args.weeks_per_fold},
            "versions": {
                "python": platform.python_version(),
                **{package: version(package) for package in ("numpy", "pandas", "scikit-learn", "statsmodels", "scipy")},
            },
        }
        result = json.dumps(report, indent=2, allow_nan=False) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding="utf-8")
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"Model report written to {args.output}")


if __name__ == "__main__":
    main()
