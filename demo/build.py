"""Build a portable browser demo from the real pricing engine and synthetic inputs."""

import argparse
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from pricing.engine import PricingInputs, display_amount, evaluate, recommend
from pricing.sensitivity import stress_price

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/demo/index.html"
DATA_SLOT = "<!-- DEMO_DATA -->"


def build_page() -> str:
    fixture = json.loads((ROOT / "fixtures/uk_demo.json").read_text(encoding="utf-8"))
    base = PricingInputs(**{key: Decimal(value) for key, value in fixture["pricing"].items()})
    prices = [Decimal(price) for price in fixture["candidate_prices"]]
    presets = (
        ("Base assumptions", base),
        ("More price-sensitive shoppers", replace(base, elasticity=Decimal("-3.5"))),
        ("Limited stock", replace(base, available_units=Decimal("85"))),
    )
    profiles = []
    for title, inputs in presets:
        scenarios = evaluate(inputs, prices)
        baseline, preferred = scenarios[0], recommend(scenarios)
        records = []
        for scenario in sorted(scenarios, key=lambda item: item.price):
            stress = stress_price(inputs, scenario.price, Decimal("0.5"), Decimal("0.10"))
            records.append({
                "price": display_amount(scenario.price),
                "units": display_amount(scenario.expected_units),
                "revenue": display_amount(scenario.revenue_ex_tax),
                "contribution": display_amount(scenario.contribution_profit),
                "profit_change": display_amount(scenario.contribution_profit - baseline.contribution_profit),
                "revenue_change": display_amount(scenario.revenue_ex_tax - baseline.revenue_ex_tax),
                "rules_failed": scenario.rules_failed,
                "low_change": display_amount(stress.low_profit_change),
                "high_change": display_amount(stress.high_profit_change),
                "profitable_cases": stress.profitable_cases,
                "feasible_cases": stress.feasible_cases,
                "total_cases": stress.total_cases,
            })
        profiles.append({
            "title": title,
            "current_price": display_amount(baseline.price),
            "recommended_price": display_amount(preferred.price) if preferred is not None else None,
            "baseline_units": str(inputs.weekly_units),
            "unit_cost": display_amount(inputs.unit_cost),
            "tax_percent": str(inputs.tax_rate * 100),
            "elasticity": str(inputs.elasticity),
            "stock_limit": str(inputs.available_units) if inputs.available_units is not None else None,
            "minimum_margin_percent": str(inputs.minimum_margin * 100),
            "maximum_price_change_percent": str(inputs.maximum_price_change * 100),
            "scenarios": records,
        })

    template = (ROOT / "demo/page.html").read_text(encoding="utf-8")
    if template.count(DATA_SLOT) != 1:
        raise ValueError("The demo page needs exactly one data slot.")
    payload = json.dumps(profiles, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace(DATA_SLOT, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the checked-in demo is current")
    args = parser.parse_args()
    page = build_page()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != page:
            parser.error("Demo is missing or stale. Run python -m demo.build.")
        print("Browser demo matches the engine and fixtures.")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with OUTPUT.open("w", encoding="utf-8", newline="\n") as target:
            target.write(page)
        print(f"Built {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
