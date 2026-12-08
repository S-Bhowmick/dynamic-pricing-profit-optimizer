import json
import unittest
from dataclasses import replace
from pathlib import Path

from pricing.pilot import evaluate_pilot, read_plan
from pricing.pilot_report import build_report, report_json

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class PilotReportTests(unittest.TestCase):
    def setUp(self):
        self.plan = read_plan((FIXTURES / "pilot_uk_plan.json").read_text(encoding="utf-8"))
        self.outcomes = (FIXTURES / "pilot_uk_outcomes.csv").read_text(encoding="utf-8")

    def test_report_keeps_saved_plan_and_analysis(self):
        record = json.loads(report_json(build_report(self.plan, self.outcomes)))
        self.assertEqual(read_plan(json.dumps(record["plan"])), self.plan)
        self.assertEqual(record["analysis"], evaluate_pilot(self.plan, self.outcomes))
        self.assertEqual(record["analysis"]["criteria_breaches"], ["units"])
        self.assertRegex(record["outcomes_sha256"], r"^[a-f0-9]{64}$")
        self.assertEqual(record["schema_version"], 1)

    def test_report_normalises_line_endings_and_ignores_assignment_order(self):
        reversed_plan = replace(self.plan, assignments=dict(reversed(list(self.plan.assignments.items()))))
        self.assertEqual(
            report_json(build_report(self.plan, self.outcomes)),
            report_json(build_report(reversed_plan, "\ufeff" + self.outcomes.replace("\n", "\r\n"))),
        )

    def test_edits_change_the_fingerprint_and_incomplete_data_is_rejected(self):
        source = self.outcomes
        header, first, *other = source.splitlines(keepends=True)
        store, week, profit, units, stock = first.split(",")
        changed = header + ",".join((store, week, str(float(profit) + 1), units, stock)) + "".join(other)
        original = build_report(self.plan, source)
        revised = build_report(self.plan, changed)
        self.assertNotEqual(original["outcomes_sha256"], revised["outcomes_sha256"])
        self.assertNotEqual(original["analysis"], revised["analysis"])
        with self.assertRaisesRegex(ValueError, "Missing 1"):
            build_report(self.plan, header + "".join(other))


if __name__ == "__main__":
    unittest.main()
