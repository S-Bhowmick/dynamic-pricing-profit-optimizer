"""Run the pricing engine with a JSON scenario."""

import argparse
import json
from decimal import Decimal, DecimalException
from pathlib import Path

from pricing.engine import PricingInputs, display_amount, evaluate, recommend


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    args = parser.parse_args()

    try:
        data = json.loads(args.scenario.read_text(encoding="utf-8"), parse_float=Decimal)
        if data["currency"] not in ("GBP", "USD", "EUR"):
            raise ValueError("Use GBP, USD or EUR in this milestone.")
        inputs = PricingInputs(**{key: Decimal(value) for key, value in data["pricing"].items()})
        scenarios = evaluate(inputs, [Decimal(value) for value in data["candidate_prices"]])
    except (OSError, DecimalException, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))

    baseline = scenarios[0]
    choice = recommend(scenarios)
    rows = [
        {
            "price": display_amount(scenario.price),
            "expected_units": display_amount(scenario.expected_units),
            "revenue_ex_tax": display_amount(scenario.revenue_ex_tax),
            "contribution_profit": display_amount(scenario.contribution_profit),
            "profit_change": display_amount(scenario.contribution_profit - baseline.contribution_profit),
            "rules_failed": scenario.rules_failed,
        }
        for scenario in scenarios
    ]
    print(json.dumps({
        "scenario": data.get("name", args.scenario.stem),
        "currency": data["currency"],
        "current_price": display_amount(baseline.price),
        "recommended_price": display_amount(choice.price) if choice else None,
        "scenarios": rows,
    }, indent=2))


if __name__ == "__main__":
    main()
