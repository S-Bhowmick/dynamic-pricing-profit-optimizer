import json
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

from pricing.pilot import PilotCriteria, design_pilot, evaluate_baseline, evaluate_pilot, outcome_template, plan_json, read_plan

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.plan = read_plan((FIXTURES / "pilot_uk_plan.json").read_text())
        self.outcomes = (FIXTURES / "pilot_uk_outcomes.csv").read_text()

    def test_assignment_is_reproducible_and_independent_of_input_order(self):
        original = design_pilot(list(self.plan.assignments), date(2026, 9, 7), 4, 4, "GBP", 24, self.plan.criteria)
        reversed_order = design_pilot(list(reversed(self.plan.assignments)), date(2026, 9, 7), 4, 4, "GBP", 24, self.plan.criteria)
        self.assertEqual(original, reversed_order)
        self.assertEqual(self.plan, original)
        self.assertEqual(sum(arm == "Holdout" for arm in original.assignments.values()), 4)

    def test_synthetic_pilot_effects_and_store_level_interval(self):
        result = evaluate_pilot(self.plan, self.outcomes)
        self.assertAlmostEqual(result["incremental"]["contribution_profit"], 77.1875)
        self.assertEqual(result["incremental"]["units"], -5.5)
        self.assertEqual(result["criteria_breaches"], ["units"])
        self.assertAlmostEqual(result["incremental"]["in_stock_rate"], -0.0045625)
        low, high = result["profit_95pct_interval"]
        self.assertLess(low, 77.1875)
        self.assertGreater(high, 77.1875)

    def test_saved_criteria_round_trip_and_use_saved_thresholds(self):
        plan = replace(self.plan, criteria=PilotCriteria(80, 5.5, 2))
        restored = read_plan(plan_json(plan))
        self.assertEqual(restored, plan)
        self.assertEqual(evaluate_pilot(restored, self.outcomes)["criteria_breaches"], ["contribution target"])

    def test_legacy_plan_reports_outcomes_without_criteria(self):
        raw = json.loads(plan_json(self.plan))
        del raw["criteria"]
        self.assertIsNone(evaluate_pilot(read_plan(json.dumps(raw)), self.outcomes)["criteria_breaches"])

    def test_rejects_partial_or_invalid_saved_criteria(self):
        raw = json.loads(plan_json(self.plan))
        raw["criteria"]["maximum_stock_drop_pp"] = 101
        with self.assertRaisesRegex(ValueError, "in-stock drop"):
            read_plan(json.dumps(raw))
        del raw["criteria"]["maximum_units_loss"]
        with self.assertRaisesRegex(ValueError, "all three pilot criteria"):
            read_plan(json.dumps(raw))

    def test_baseline_only_matches_full_pilot_balance(self):
        header, *data = self.outcomes.splitlines()
        baseline = [row for row in data if row.split(",")[1] < self.plan.start.isoformat()]
        result = evaluate_baseline(self.plan, "\n".join([header, *baseline]))
        self.assertEqual(result, evaluate_pilot(self.plan, self.outcomes)["baseline_balance"])
        profit = result["contribution_profit"]
        self.assertAlmostEqual(profit["difference"], profit["treatment_mean"] - profit["holdout_mean"])
        self.assertIsNotNone(profit["standardised_difference"])
        self.assertEqual(len(outcome_template(self.plan, baseline_only=True).splitlines()), 33)
        with self.assertRaisesRegex(ValueError, "Missing 1"):
            evaluate_baseline(self.plan, "\n".join([header, *baseline[:-1]]))
        with self.assertRaisesRegex(ValueError, "unexpected"):
            evaluate_baseline(self.plan, self.outcomes)

    def test_constant_within_arm_has_no_standardised_difference(self):
        template = outcome_template(self.plan, baseline_only=True).splitlines()
        outcomes = [template[0]]
        for row in template[1:]:
            store, week, *_ = row.split(",")
            profit = 10 if self.plan.assignments[store] == "Treatment" else 20
            outcomes.append(f"{store},{week},{profit},5,1")
        result = evaluate_baseline(self.plan, "\n".join(outcomes))
        self.assertEqual(result["contribution_profit"]["difference"], -10.0)
        self.assertIsNone(result["contribution_profit"]["standardised_difference"])

    def test_rejects_incomplete_and_duplicate_outcomes(self):
        with self.assertRaisesRegex(ValueError, "Missing 1"):
            evaluate_pilot(self.plan, "\n".join(self.outcomes.splitlines()[:-1]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            evaluate_pilot(self.plan, self.outcomes + self.outcomes.splitlines()[1])


if __name__ == "__main__":
    unittest.main()
