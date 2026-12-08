import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pricing.m5 import prepare_panel


class M5PipelineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.raw = Path(directory.name)
        self.output = self.raw / "processed" / "panel.csv"
        self.sales_file = "sales_train_evaluation.csv"
        (self.raw / self.sales_file).write_text(
            "id,item_id,dept_id,cat_id,store_id,state_id,d_1,d_2\n"
            "sku1_CA_1_evaluation,sku1,FOODS_1,FOODS,CA_1,CA,2,1\n"
            "sku1_TX_1_evaluation,sku1,FOODS_1,FOODS,TX_1,TX,4,0\n",
            encoding="utf-8",
        )
        (self.raw / "calendar.csv").write_text(
            "date,wm_yr_wk,d,event_name_1,event_type_1,event_name_2,event_type_2,"
            "snap_CA,snap_TX,snap_WI\n"
            "2016-01-01,1,d_1,NewYear,Cultural,,,1,0,0\n"
            "2016-01-02,2,d_2,,,,,0,1,0\n",
            encoding="utf-8",
        )
        self.price_file = self.raw / "sell_prices.csv"
        self.price_file.write_text(
            "store_id,item_id,wm_yr_wk,sell_price\nCA_1,sku1,1,4.20\nTX_1,sku1,2,5.10\n",
            encoding="utf-8",
        )

    def prepare(self, start=date.min):
        return prepare_panel(
            self.raw, self.output, store="CA_1", category="FOODS",
            limit=100, start=start, end=date.max, sales_file=self.sales_file,
        )

    def test_join_preserves_sales_with_no_matching_price(self):
        summary = self.prepare()
        with self.output.open(newline="", encoding="utf-8") as data:
            first, second = csv.DictReader(data)

        self.assertEqual(summary["rows"], 2)
        self.assertEqual(summary["rows_missing_price"], 1)
        self.assertEqual(summary["positive_sales_missing_price"], 1)
        self.assertEqual(
            (first["date"], first["units"], first["sell_price_usd"], first["event_name_1"], first["snap"]),
            ("2016-01-01", "2", "4.20", "NewYear", "1"),
        )
        self.assertEqual((second["units"], second["sell_price_usd"], second["has_price"]), ("1", "", "0"))

    def test_date_filter_uses_calendar_dates(self):
        summary = self.prepare(start=date(2016, 1, 2))
        self.assertEqual(summary["rows"], 1)
        self.assertEqual(summary["first_date"], "2016-01-02")

    def test_nixtla_variant_reconstructs_identifiers(self):
        calendar = self.raw / "calendar.csv"
        original = calendar.read_text()
        calendar.write_text(
            original.replace(",d,", ",").replace("2016-01-01,1,d_1", "2011-01-29,1")
            .replace("2016-01-02,2,d_2", "2011-01-30,2"),
            encoding="utf-8",
        )
        sales = self.raw / self.sales_file
        sales.write_text(
            "\n".join(line.split(",", 1)[1] for line in sales.read_text().splitlines()) + "\n",
            encoding="utf-8",
        )
        prepare_panel(
            self.raw, self.output, store="CA_1", category="FOODS", limit=100,
            start=date.min, end=date.max, sales_file=self.sales_file, source_format="nixtla",
        )
        with self.output.open(newline="", encoding="utf-8") as data:
            first = next(csv.DictReader(data))
        self.assertEqual((first["id"], first["d"], first["sell_price_usd"]),
                         ("sku1_CA_1_evaluation", "d_1", "4.20"))

    def test_duplicate_prices_fail_and_previous_output_survives(self):
        self.prepare()
        previous = self.output.read_bytes()
        with self.price_file.open("a", encoding="utf-8") as prices:
            prices.write("CA_1,sku1,1,5.50\n")
        with self.assertRaisesRegex(ValueError, "Duplicate price"):
            self.prepare()
        self.assertEqual(self.output.read_bytes(), previous)

    def test_invalid_sales_does_not_publish_partial_output(self):
        sales = self.raw / self.sales_file
        sales.write_text(sales.read_text().replace(",CA,2,1", ",CA,2,-1"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Negative sales units"):
            self.prepare()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
