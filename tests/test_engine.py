import unittest
from dataclasses import replace
from decimal import Decimal as D

from pricing.engine import PricingInputs, evaluate, recommend


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.inputs = PricingInputs(
            current_price=D("12"),
            weekly_units=D("100"),
            elasticity=D("-1.5"),
            unit_cost=D("5"),
            tax_rate=D("0.20"),
            minimum_margin=D("0.45"),
            maximum_price_change=D("0.10"),
        )

    def test_current_price_financials_exclude_vat(self):
        baseline, = evaluate(self.inputs, [])
        self.assertEqual(baseline.expected_units, D("100"))
        self.assertEqual(baseline.revenue_ex_tax, D("1000"))
        self.assertEqual(baseline.contribution_profit, D("500"))

    def test_higher_volume_can_mean_lower_profit(self):
        baseline, discount = evaluate(self.inputs, [D("11.40")])
        self.assertGreater(discount.expected_units, baseline.expected_units)
        self.assertGreater(discount.revenue_ex_tax, baseline.revenue_ex_tax)
        self.assertLess(discount.contribution_profit, baseline.contribution_profit)
        self.assertEqual(recommend([baseline, discount]), baseline)

    def test_constraints_and_best_price(self):
        scenarios = evaluate(self.inputs, [D("10.80"), D("13.20"), D("14")])
        self.assertEqual(scenarios[1].rules_failed, ("minimum_margin",))
        self.assertEqual(scenarios[2].rules_failed, ())
        self.assertEqual(scenarios[3].rules_failed, ("maximum_price_change",))
        self.assertEqual(recommend(scenarios).price, D("13.20"))

    def test_withholds_recommendation_when_all_prices_violate_rules(self):
        inputs = replace(self.inputs, minimum_margin=D("0.90"))
        self.assertIsNone(recommend(evaluate(inputs, [D("13.20")])))

    def test_rejects_invalid_price(self):
        for price in (D("0"), D("NaN"), D("12.001")):
            with self.subTest(price=price), self.assertRaises(ValueError):
                evaluate(self.inputs, [price])


if __name__ == "__main__":
    unittest.main()
