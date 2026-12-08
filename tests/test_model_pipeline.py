"""Exercise both model pipeline CLIs against a small, synthetic M5-format dataset."""

import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIRST_DAY = date(2020, 1, 4)
WEEKS = 60
SKU_COUNT = 12


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(header)
        writer.writerows(rows)


def write_synthetic_m5(raw):
    """Provide positive sales, varying prices, and two unpriced launch weeks."""
    raw.mkdir()
    write_csv(
        raw / "calendar.csv",
        ("d", "date", "wm_yr_wk", "event_name_1", "event_type_1",
         "event_name_2", "event_type_2", "snap_CA", "snap_TX", "snap_WI"),
        [
            (f"d_{day + 1}", FIRST_DAY + timedelta(days=day), day // 7 + 1, "", "", "", "", 0, 0, 0)
            for day in range(WEEKS * 7)
        ],
    )
    random_prices = random.Random(23)
    sales = []
    prices = []
    for sku in range(SKU_COUNT):
        item = f"FOODS_1_{sku + 1:03d}"
        row = [f"{item}_CA_1_evaluation", item, "FOODS_1", "FOODS", "CA_1", "CA"]
        for week in range(WEEKS):
            price = random_prices.choice((2.0, 2.5, 3.0))
            if sku == 0 and week < 2:
                row.extend([0] * 7)
                continue
            prices.append(("CA_1", item, week + 1, f"{price:.2f}"))
            weekly_units = round((40 + 4 * sku) * (1 + (week % 8) / 10) * (price / 2) ** -1.6)
            per_day, remainder = divmod(weekly_units, 7)
            row.extend(per_day + int(day < remainder) for day in range(7))
        sales.append(row)
    write_csv(raw / "sell_prices.csv", ("store_id", "item_id", "wm_yr_wk", "sell_price"), prices)
    write_csv(
        raw / "sales_train_evaluation.csv",
        ("id", "item_id", "dept_id", "cat_id", "store_id", "state_id",
         *(f"d_{day + 1}" for day in range(WEEKS * 7))),
        sales,
    )


class ModelPipelineTests(unittest.TestCase):
    def run_module(self, module, *args):
        result = subprocess.run(
            [sys.executable, "-m", module, *map(str, args)],
            cwd=REPO, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_raw_csv_through_forecast_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw, panel, report_path = root / "raw", root / "daily.csv", root / "report.json"
            write_synthetic_m5(raw)
            coverage = json.loads(self.run_module("pricing.m5", "--raw-dir", raw, "--output", panel))
            self.assertEqual(coverage["rows"], SKU_COUNT * WEEKS * 7)
            self.assertEqual(coverage["rows_missing_price"], 14)
            self.assertEqual(coverage["positive_sales_missing_price"], 0)

            self.run_module(
                "pricing.demand", "--panel", panel, "--output", report_path, "--data-source", "synthetic",
            )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            source = report["provenance"]
            self.assertEqual(source["panel_sha256"], hashlib.sha256(panel.read_bytes()).hexdigest())
        self.assertEqual(source["data_source"], "synthetic")
        self.assertEqual(source["backtest"], {"folds": 4, "weeks_per_fold": 4})
        self.assertEqual(source["sku_store_series"], SKU_COUNT)
        self.assertEqual(source["first_week"], FIRST_DAY.isoformat())
        self.assertEqual(source["last_week"], (FIRST_DAY + timedelta(weeks=WEEKS - 1)).isoformat())
        self.assertIn("scikit-learn", source["versions"])
        self.assertEqual(report["complete_priced_sku_weeks"], SKU_COUNT * WEEKS - 2)
        self.assertEqual(report["forecast"]["test_rows"], SKU_COUNT * 16)
        per_series = report["forecast"]["by_series"]
        self.assertEqual(len(per_series), SKU_COUNT)
        self.assertEqual({item["test_rows"] for item in per_series}, {16})
        self.assertEqual(sum(item["observed_units"] for item in per_series), report["forecast"]["observed_units"])
        self.assertAlmostEqual(
            sum(item["gradient_boosting"]["mae_units"] * item["test_rows"] for item in per_series)
            / report["forecast"]["test_rows"],
            report["forecast"]["gradient_boosting"]["mae_units"],
        )
        self.assertTrue(math.isfinite(report["forecast"]["gradient_boosting"]["mae_units"]))
        self.assertEqual(report["next_week_forecast"]["week_start"], (FIRST_DAY + timedelta(weeks=WEEKS)).isoformat())
        self.assertEqual(len(report["next_week_forecast"]["series"]), SKU_COUNT)
        elasticity = report["elasticity"]["FOODS"]
        self.assertEqual(elasticity["status"], "observational_estimate")
        self.assertAlmostEqual(elasticity["sku_and_week_fixed_effects"], -1.6, delta=0.15)


if __name__ == "__main__":
    unittest.main()
