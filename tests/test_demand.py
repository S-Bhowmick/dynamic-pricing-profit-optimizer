import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from pricing.demand import (
    elasticity_report, forecast_features, next_week_forecast, rolling_backtest, score, weekly_panel,
)


class DemandTests(unittest.TestCase):
    def test_weekly_panel_keeps_zero_sales_and_excludes_partial_coverage(self):
        days = pd.date_range("2020-01-04", periods=14)
        panel = pd.DataFrame({
            "id": "sku_1", "cat_id": "FOODS", "date": days, "units": 0,
            "wm_yr_wk": [1] * 7 + [2] * 7, "sell_price_usd": [2.0] * 7 + [np.nan] * 7,
        })
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.csv"
            panel.to_csv(path, index=False)
            result = weekly_panel(path)
        self.assertEqual(result["units"].tolist(), [0])
        self.assertEqual(result["price"].tolist(), [2.0])

    def test_lags_are_calendar_aligned_and_ignore_current_sales(self):
        panel = pd.DataFrame({
            "id": "sku_1", "cat_id": "FOODS", "price": [2, 3, 4, 4],
            "week": pd.to_datetime(["2020-01-04", "2020-01-11", "2020-01-25", "2020-02-01"]),
            "units": [3, 5, 7, 999],
        })
        features = forecast_features(panel).set_index("week")
        self.assertNotIn(pd.Timestamp("2020-01-25"), features.index)
        latest = features.loc[pd.Timestamp("2020-02-01")]
        self.assertEqual(latest["lag_1"], 7)
        self.assertTrue(np.isnan(latest["lag_2"]))
        self.assertEqual(latest["seasonal_baseline"], 7)

    def test_elasticity_recovers_known_slope_with_sku_and_week_effects(self):
        rng = np.random.default_rng(42)
        panel = pd.DataFrame([
            ("FOODS", f"sku_{item}", week, price, (item + 1) * seasonal / price ** 1.5)
            for item in range(12)
            for seasonal, week in enumerate(pd.date_range("2020-01-04", periods=30, freq="7D"), start=1)
            for price in [rng.choice([1.0, 2.0, 3.0])]
        ], columns=["cat_id", "id", "week", "price", "units"])
        report = elasticity_report(panel)["FOODS"]
        self.assertEqual(report["status"], "observational_estimate")
        self.assertAlmostEqual(report["sku_and_week_fixed_effects"], -1.5)
        panel["price"] = 2.0
        self.assertEqual(elasticity_report(panel)["FOODS"]["status"], "insufficient_price_variation")

    def test_rolling_folds_keep_training_calibration_and_test_separate(self):
        dates = pd.date_range("2020-01-04", periods=40, freq="7D")
        weekly = pd.DataFrame({
            "id": "sku_1", "cat_id": "FOODS", "week": dates,
            "units": 10, "price": 2.0,
        })
        features = forecast_features(weekly)
        report = rolling_backtest(features, folds=2, weeks_per_fold=4)
        first, second = report["folds"]
        self.assertEqual(first["first_test_week"], dates[32].date().isoformat())
        self.assertEqual(second["first_test_week"], dates[36].date().isoformat())
        self.assertEqual((first["training_rows"], first["calibration_rows"], first["test_rows"]),
                         (23, 8, 4))
        self.assertEqual(report["test_rows"], 8)
        upcoming = next_week_forecast(weekly, features)
        self.assertEqual(upcoming["week_start"], (dates[-1] + pd.Timedelta(weeks=1)).date().isoformat())
        self.assertAlmostEqual(upcoming["series"][0]["gradient_boosting_units"], 10)

    def test_zero_sales_wape_has_no_denominator(self):
        self.assertEqual(score([0, 0], [0, 2]), {"mae_units": 1.0, "wape": None, "bias_units": 1.0})


if __name__ == "__main__":
    unittest.main()
