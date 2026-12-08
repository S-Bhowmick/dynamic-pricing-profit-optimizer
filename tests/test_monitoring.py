import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from pricing.monitoring import Guardrails, monitor, read_store_weeks

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/monitoring_uk.csv"


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.text = FIXTURE.read_text(encoding="utf-8")
        self.through = date(2026, 10, 26)

    def test_cohort_excludes_incomplete_store_and_exposes_local_breaches(self):
        report = monitor(read_store_weeks(self.text), "GBP", self.through, 2, Guardrails())
        self.assertEqual(report.excluded, {"Manchester": (self.through,)})
        self.assertEqual(report.cohort.baseline.weekly_contribution, Decimal(2575))
        self.assertEqual(report.cohort.current.weekly_contribution, Decimal("2777.50"))
        self.assertEqual(report.cohort.breaches, ("In-stock rate",))
        self.assertEqual(report.per_store["Leeds"].breaches, ("Contribution", "Units", "Margin", "In-stock rate"))
        self.assertEqual(len(report.weekly), 4)

    def test_zero_revenue_and_zero_baseline_units_are_unavailable(self):
        csv = self.text.splitlines()[0] + "\n"
        csv += "London,2026-10-19,GBP,0,0,0,0.95\nLondon,2026-10-26,GBP,0,0,0,0.95"
        report = monitor(read_store_weeks(csv), "GBP", self.through, 1, Guardrails())
        self.assertEqual(report.cohort.unavailable, ("Units", "Margin"))
        self.assertIsNone(report.cohort.units_change_rate)
        self.assertIsNone(report.cohort.margin_change)
        self.assertEqual(report.cohort.breaches, ())

    def test_mixed_weekdays_and_duplicate_rows_fail_validation(self):
        with self.assertRaisesRegex(ValueError, "same week-start weekday"):
            read_store_weeks(self.text.replace("2026-10-26", "2026-10-27", 1))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_store_weeks(self.text + self.text.splitlines()[1])

    def test_currency_scopes_trends_and_can_have_no_comparison(self):
        text = self.text + "London,2026-10-26,USD,2000,700,210,0.98"
        gbp = monitor(read_store_weeks(text), "GBP", self.through, 2, Guardrails())
        usd = monitor(read_store_weeks(text), "USD", self.through, 2, Guardrails())
        self.assertEqual(gbp.cohort.current.weekly_contribution, Decimal("2777.50"))
        self.assertIsNone(usd.cohort)
        self.assertIn("London", usd.excluded)


if __name__ == "__main__":
    unittest.main()
