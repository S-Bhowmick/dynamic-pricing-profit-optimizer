"""Export pilot results with the saved plan and outcome file fingerprint."""

import argparse
import hashlib
import json
from pathlib import Path

from pricing.pilot import PilotPlan, evaluate_pilot, plan_json, read_plan


def build_report(plan: PilotPlan, outcomes: str) -> dict:
    outcomes = outcomes.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    analysis = evaluate_pilot(plan, outcomes)
    return {
        "schema_version": 1,
        "method": "store-level pre-to-post comparison with a Welch 95% contribution interval",
        "plan": json.loads(plan_json(plan)),
        "outcomes_sha256": hashlib.sha256(outcomes.encode("utf-8")).hexdigest(),
        "analysis": analysis,
    }


def report_json(report: dict) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("outcomes", type=Path)
    args = parser.parse_args()
    try:
        plan = read_plan(args.plan.read_text(encoding="utf-8-sig"))
        outcomes = args.outcomes.read_text(encoding="utf-8-sig")
        print(report_json(build_report(plan, outcomes)), end="")
    except (OSError, OverflowError, ValueError) as error:
        parser.exit(1, f"Pilot report error: {error}\n")


if __name__ == "__main__":
    main()
