import unittest
from decimal import Decimal
from pathlib import Path

from pricing.portfolio import optimise_portfolio, prices_csv, read_portfolio
from pricing.price_checks import APPLIED_FIELDS, applied_template, read_prices, reconcile_prices, rollback_candidates

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/portfolio_uk.csv"


class PriceChecksTests(unittest.TestCase):
    def setUp(self):
        products = read_portfolio(FIXTURE.read_text(encoding="utf-8"))
        plan = optimise_portfolio(products, max_changes=2, minimum_volume_ratio=Decimal(".97"))
        self.approved = read_prices(prices_csv(plan), approved=True)
        self.header = ",".join(APPLIED_FIELDS) + "\n"

    def test_approved_export_matches_live_and_outside_batch_is_reported(self):
        live = self.header + (
            "COFFEE-500,Leeds,GBP,inclusive,0.00,11.5\n"
            "OATS-1KG,London,GBP,inclusive,0,4.20\n"
            "TEA-250,London,GBP,inclusive,0.20,12.00\n"
        )
        rows = reconcile_prices(self.approved, read_prices(live, approved=False))
        self.assertEqual([row["status"] for row in rows], ["Matched", "Matched", "Outside batch"])
        self.assertEqual(rows[0]["applied_price"], "11.50")

    def test_price_difference_and_missing_applied_rows(self):
        live = self.header + "COFFEE-500,Leeds,GBP,inclusive,0,11.51\n"
        rows = reconcile_prices(self.approved, read_prices(live, approved=False))
        self.assertEqual([row["status"] for row in rows], ["Different price", "Missing"])

    def test_equal_amount_with_incompatible_tax_context_is_not_a_match(self):
        live = self.header + "COFFEE-500,Leeds,GBP,exclusive,0.20,11.50\n"
        rows = reconcile_prices(self.approved, read_prices(live, approved=False))
        self.assertEqual(rows[0]["status"], "Different price settings")
        self.assertEqual(rows[0]["detail"], "price basis, tax rate")

    def test_template_prepares_approved_keys_without_assuming_applied_price(self):
        lines = applied_template(self.approved).splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1], "COFFEE-500,Leeds,GBP,inclusive,0,")
        with self.assertRaisesRegex(ValueError, "Row 2"):
            read_prices("\n".join(lines), approved=False)

    def test_rollback_uses_original_price_and_excludes_later_changes(self):
        live = self.header + (
            "COFFEE-500,Leeds,GBP,inclusive,0,11.50\n"
            "OATS-1KG,London,GBP,inclusive,0,4.25\n"
            "TEA-250,London,GBP,inclusive,0.20,12.00\n"
        )
        self.assertEqual(rollback_candidates(self.approved, read_prices(live, approved=False)), [{
            "sku": "COFFEE-500", "store": "Leeds", "currency": "GBP", "price_basis": "inclusive",
            "tax_rate": "0", "expected_current_price": "11.50", "rollback_price": "11.00",
        }])

    def test_rollback_excludes_tax_mismatch_and_missing_prices(self):
        live = self.header + "COFFEE-500,Leeds,GBP,inclusive,.2,11.50\n"
        self.assertEqual(rollback_candidates(self.approved, read_prices(live, approved=False)), [])

    def test_approved_old_price_must_be_valid_and_distinct(self):
        head = "sku,store,currency,price_basis,tax_rate,old_price,new_price\n"
        for old, reason in (("11.501", "old_price"), ("11.50", "different old and new")):
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, reason):
                read_prices(head + f"COFFEE-500,Leeds,GBP,inclusive,0,{old},11.50", approved=True)

    def test_rejects_duplicate_or_sub_minor_prices(self):
        example = "COFFEE-500,Leeds,GBP,inclusive,0,11.50\n"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_prices(self.header + example * 2, approved=False)
        with self.assertRaisesRegex(ValueError, "whole minor units"):
            read_prices(self.header + example.replace("11.50", "11.501"), approved=False)


if __name__ == "__main__":
    unittest.main()
