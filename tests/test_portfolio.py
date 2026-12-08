import tempfile
import unittest
from decimal import Decimal
from itertools import product
from pathlib import Path

from pricing.engine import evaluate
from pricing.portfolio import hundredths, inspect_portfolio, optimise_portfolio, read_portfolio
from pricing.reviews import ReviewStore

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/portfolio_uk.csv"


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.text = FIXTURE.read_text(encoding="utf-8")
        self.products = read_portfolio(self.text)

    def plan(self, max_changes=2, volume=".97"):
        plan = optimise_portfolio(
            self.products, max_changes=max_changes, minimum_volume_ratio=Decimal(volume),
        )
        self.assertIsNotNone(plan)
        return plan

    def test_portfolio_matches_exhaustive_search_and_prefers_fewer_changes(self):
        plan = self.plan()
        options = [evaluate(item.inputs, list(item.candidates)) for item in self.products]
        current_units = sum(hundredths(rows[0].expected_units) for rows in options)
        best = None
        for candidates in product(*options):
            changes = sum(row.price != entries[0].price for row, entries in zip(candidates, options))
            units = sum(hundredths(row.expected_units) for row in candidates)
            profit = sum(hundredths(row.contribution_profit) for row in candidates)
            if changes <= 2 and units >= Decimal(".97") * current_units and not any(row.rules_failed for row in candidates):
                choice = (profit, -changes)
                best = choice if best is None else max(best, choice)
        self.assertEqual((hundredths(plan.totals("selected")[1]), -len(plan.changed)), best)
        self.assertEqual(len(self.plan(max_changes=0).changed), 0)

    def test_infeasible_when_current_and_candidates_break_hard_rules(self):
        broken = self.text.replace(",120,,,", ",120,15.00,,")
        self.assertIsNone(optimise_portfolio(
            read_portfolio(broken), max_changes=2, minimum_volume_ratio=Decimal(".97"),
        ))

    def test_currency_and_duplicate_imports_fail(self):
        with self.assertRaisesRegex(ValueError, "one currency"):
            read_portfolio(self.text.replace("TEA-250,London,GBP", "TEA-250,London,USD"))
        with self.assertRaisesRegex(ValueError, "duplicated"):
            read_portfolio(self.text + self.text.splitlines()[1])

    def test_preflight_reports_multiple_rows_at_their_csv_line_numbers(self):
        lines = self.text.splitlines()
        lines[1] = lines[1].replace(",5.00,", ",,")
        lines[3] = lines[3].replace(",11.00,", ",NaN,")
        imported = inspect_portfolio("\n".join([*lines[:2], "", *lines[2:]]))
        self.assertEqual([(issue.line, issue.message) for issue in imported.errors], [
            (2, "unit_cost must be a number."),
            (5, "current_price must be finite."),
        ])
        self.assertEqual(len(imported.products), 2)
        with self.assertRaisesRegex(ValueError, "Row 2"):
            read_portfolio("\n".join(lines))

    def test_optional_stock_and_blocked_prices_warn_without_rejecting_import(self):
        text = self.text.replace(",120,,,", ",,15.00,,")
        imported = inspect_portfolio(text)
        self.assertEqual(imported.errors, ())
        self.assertEqual(len(imported.products), 4)
        self.assertEqual([issue.line for issue in imported.warnings], [2, 2, 2])
        self.assertIn("Inventory is blank", imported.warnings[0].message)
        self.assertIn("No eligible alternative", imported.warnings[-1].message)

    def test_preflight_reports_malformed_csv(self):
        result = inspect_portfolio(self.text + '"unclosed quote')
        self.assertIn("Malformed CSV", result.errors[0].message)

    def test_reopen_and_revoke_exact_approved_plan(self):
        plan = self.plan()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.sqlite3"
            store = ReviewStore(path)
            with self.assertRaisesRegex(ValueError, "must be approved"):
                store.approved_csv(plan)
            store.record(plan, "Approve", "Analyst", "Discussed with merchandising")
            store.record(plan, "Approve", "Analyst", "Discussed with merchandising")
            store = ReviewStore(path)
            self.assertEqual(len(store.history(plan)), 1)
            self.assertIn("COFFEE-500,Leeds,GBP,inclusive,0,11.00,11.50", store.approved_csv(plan))
            self.assertEqual(len(store.approved_csv(plan).splitlines()), 3)
            with self.assertRaisesRegex(ValueError, "must be approved"):
                store.approved_csv(self.plan(volume=".96"))
            store.record(plan, "Hold", "Analyst", "Waiting for stock")
            with self.assertRaisesRegex(ValueError, "must be approved"):
                store.approved_csv(plan)
            records = store.recent()
            self.assertEqual([r["decision"] for r in records], ["Hold", "Approve"])
            self.assertEqual(store.snapshot_for_review(records[-1]["id"]), plan.snapshot())


if __name__ == "__main__":
    unittest.main()
