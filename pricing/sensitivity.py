"""Re-evaluate a price decision under explicit cost and elasticity assumptions."""

from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import product

from pricing.engine import ONE, ZERO, PricingInputs, evaluate


@dataclass(frozen=True)
class Sensitivity:
    low_profit_change: Decimal
    high_profit_change: Decimal
    profitable_cases: int
    feasible_cases: int
    total_cases: int


def stress_price(
    inputs: PricingInputs, price: Decimal, elasticity_change: Decimal, cost_change: Decimal
) -> Sensitivity:
    if elasticity_change < ZERO or not ZERO <= cost_change <= ONE:
        raise ValueError("Use a nonnegative elasticity spread and a cost spread between zero and one.")
    elasticities = {inputs.elasticity - elasticity_change, min(ZERO, inputs.elasticity + elasticity_change)}
    costs = {inputs.unit_cost * (ONE - cost_change), inputs.unit_cost * (ONE + cost_change)}
    changes = []
    for elasticity, unit_cost in product(elasticities, costs):
        stressed = replace(inputs, elasticity=elasticity, unit_cost=unit_cost)
        scenarios = evaluate(stressed, [price])
        baseline, candidate = scenarios[0], scenarios[-1]
        changes.append((candidate.contribution_profit - baseline.contribution_profit, not candidate.rules_failed))
    return Sensitivity(
        min(change for change, _ in changes),
        max(change for change, _ in changes),
        sum(change > ZERO for change, _ in changes),
        sum(feasible for _, feasible in changes),
        len(changes),
    )
