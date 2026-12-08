import unittest
from dataclasses import replace
from decimal import Decimal as D

from pricing.engine import PricingInputs, evaluate, recommend
from pricing.sensitivity import stress_price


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

    def test_inventory_caps_sales_and_profit(self):
        inputs = replace(self.inputs, available_units=D("90"))
        baseline, discount = evaluate(inputs, [D("11.40")])
        self.assertEqual(baseline.expected_units, D("90"))
        self.assertEqual(discount.expected_units, D("90"))
        self.assertEqual(baseline.contribution_profit, D("450"))

    def test_price_bounds_and_endings_apply_to_current_and_candidate_prices(self):
        inputs = replace(
            self.inputs, minimum_price=D("11.49"), maximum_price=D("12.99"),
            price_endings=(49, 99),
        )
        baseline, lower, higher, eligible = evaluate(inputs, [D("11.40"), D("13.00"), D("12.99")])
        self.assertEqual(baseline.rules_failed, ("price_ending",))
        self.assertEqual(lower.rules_failed, ("minimum_price", "price_ending"))
        self.assertEqual(higher.rules_failed, ("maximum_price", "price_ending"))
        self.assertEqual(eligible.rules_failed, ())
        self.assertEqual(recommend([baseline, lower, higher, eligible]), eligible)

    def test_sensitivity_recomputes_baseline_and_rules_for_each_case(self):
        result = stress_price(self.inputs, D("13.20"), D("0.5"), D("0.10"))
        self.assertEqual(result.total_cases, 4)
        self.assertLess(result.low_profit_change, result.high_profit_change)
        self.assertGreater(result.high_profit_change, D("20.07"))
        self.assertEqual(result.feasible_cases, 4)
        hold = stress_price(self.inputs, D("12"), D("0"), D("0"))
        self.assertEqual(hold.total_cases, 1)
        self.assertEqual(hold.low_profit_change, D("0"))
        self.assertEqual(hold.profitable_cases, 0)

    def test_rejects_invalid_price(self):
        for price in (D("0"), D("NaN"), D("12.001")):
            with self.subTest(price=price), self.assertRaises(ValueError):
                evaluate(self.inputs, [price])


if __name__ == "__main__":
    unittest.main()
