"""Evaluate weekly price scenarios for one product and market."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Scenario:
    price: Decimal
    expected_units: Decimal
    revenue_ex_tax: Decimal
    contribution_profit: Decimal
    rules_failed: tuple[str, ...]


@dataclass(frozen=True)
class PricingInputs:
    current_price: Decimal
    weekly_units: Decimal
    elasticity: Decimal
    unit_cost: Decimal
    tax_rate: Decimal
    minimum_margin: Decimal
    maximum_price_change: Decimal
    available_units: Decimal | None = None
    minimum_price: Decimal | None = None
    maximum_price: Decimal | None = None
    price_endings: tuple[int, ...] = ()


def evaluate(inputs: PricingInputs, candidate_prices: list[Decimal]) -> list[Scenario]:
    """Return the current-price baseline followed by each distinct candidate."""
    numeric = (
        inputs.current_price, inputs.weekly_units, inputs.elasticity, inputs.unit_cost,
        inputs.tax_rate, inputs.minimum_margin, inputs.maximum_price_change,
        inputs.available_units, inputs.minimum_price, inputs.maximum_price,
    )
    if any(value is not None and not value.is_finite() for value in numeric):
        raise ValueError("Pricing inputs must be finite numbers.")
    if inputs.current_price <= ZERO:
        raise ValueError("Current price must be positive.")
    if min(inputs.weekly_units, inputs.unit_cost, inputs.tax_rate) < ZERO:
        raise ValueError("Weekly units, costs, and tax rates must be nonnegative.")
    if inputs.elasticity > ZERO:
        raise ValueError("The demo requires a nonpositive demand elasticity.")
    if not ZERO <= inputs.minimum_margin <= ONE:
        raise ValueError("Minimum margin must be between zero and one.")
    if not ZERO <= inputs.maximum_price_change <= ONE:
        raise ValueError("Maximum price change must be between zero and one.")

    if inputs.available_units is not None and inputs.available_units < ZERO:
        raise ValueError("Available units must be nonnegative.")
    for bound in (inputs.minimum_price, inputs.maximum_price):
        if bound is not None and (bound <= ZERO or bound != bound.quantize(CENT)):
            raise ValueError("Price bounds must be positive amounts in whole minor units.")
    if (inputs.minimum_price is not None and inputs.maximum_price is not None
            and inputs.minimum_price > inputs.maximum_price):
        raise ValueError("Minimum price cannot exceed maximum price.")
    if any(not 0 <= ending <= 99 for ending in inputs.price_endings):
        raise ValueError("Price endings must be between 00 and 99.")

    prices = dict.fromkeys([inputs.current_price, *candidate_prices])
    results = []
    for price in prices:
        if not price.is_finite() or price <= ZERO or price != price.quantize(CENT):
            raise ValueError("Prices must be positive amounts in whole pence or cents.")
        price_ratio = price / inputs.current_price
        units = inputs.weekly_units * price_ratio ** inputs.elasticity
        if inputs.available_units is not None:
            units = min(units, inputs.available_units)
        net_unit_price = price / (ONE + inputs.tax_rate)
        revenue = units * net_unit_price
        margin = (net_unit_price - inputs.unit_cost) / net_unit_price
        failures = []
        if abs(price_ratio - ONE) > inputs.maximum_price_change:
            failures.append("maximum_price_change")
        if inputs.minimum_price is not None and price < inputs.minimum_price:
            failures.append("minimum_price")
        if inputs.maximum_price is not None and price > inputs.maximum_price:
            failures.append("maximum_price")
        if inputs.price_endings and int(price / CENT) % 100 not in inputs.price_endings:
            failures.append("price_ending")
        if margin < inputs.minimum_margin:
            failures.append("minimum_margin")
        results.append(
            Scenario(
                price=price,
                expected_units=units,
                revenue_ex_tax=revenue,
                contribution_profit=units * (net_unit_price - inputs.unit_cost),
                rules_failed=tuple(failures),
            )
        )
    return results


def recommend(scenarios: list[Scenario]) -> Scenario | None:
    """Return a feasible improvement or hold a feasible current price."""
    baseline = scenarios[0]
    feasible = (scenario for scenario in scenarios if not scenario.rules_failed)
    best = max(feasible, key=lambda scenario: scenario.contribution_profit, default=None)
    if best is not None and best.contribution_profit >= baseline.contribution_profit:
        return best
    return None


def display_amount(amount: Decimal) -> str:
    return str(amount.quantize(CENT, rounding=ROUND_HALF_UP))
