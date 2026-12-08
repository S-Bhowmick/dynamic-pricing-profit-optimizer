"""Plan store counts for a two-arm contribution profit pilot."""

from dataclasses import dataclass
from decimal import Decimal
from math import ceil, floor, isfinite, sqrt

from scipy.stats import nct, t

from pricing.pilot import MAX_STORES


@dataclass(frozen=True)
class SampleSize:
    analysed_per_arm: int | None
    recruit_per_arm: int | None
    estimated_power: float | None


def _power(per_arm: int, effect_size: float, alpha: float) -> float:
    degrees = 2 * per_arm - 2
    critical = t.isf(alpha / 2, degrees)
    shift = effect_size * sqrt(per_arm / 2)
    if shift > 1000:
        return 1.0
    return float(nct.cdf(-critical, degrees, shift) + nct.sf(critical, degrees, shift))


def plan_sample_size(
    *, effect: float, store_sd: float, available_stores: int,
    target_power: float = 0.80, alpha: float = 0.05, attrition: float = 0.0,
) -> SampleSize:
    """Find the smallest balanced design meeting the target, within the app's store limit."""
    if not all(isfinite(value) and value > 0 for value in (effect, store_sd)):
        raise ValueError("Target effect and store-level standard deviation must be positive and finite.")
    if not 0 < alpha < target_power < 1:
        raise ValueError("Use a significance level below the target power and a target power below 100%.")
    if type(available_stores) is not int or not 0 <= available_stores <= MAX_STORES:
        raise ValueError(f"Available stores must be an integer between 0 and {MAX_STORES}.")
    if not 0 <= attrition < 1:
        raise ValueError("Use an attrition allowance from 0% to below 100%.")

    # Keep an even split and round retained stores down in each arm.
    retained = Decimal(1) - Decimal(str(attrition))
    per_arm_available = floor((available_stores // 2) * retained)
    effect_size = effect / store_sd
    estimated_power = _power(per_arm_available, effect_size, alpha) if per_arm_available >= 3 else None

    low, high = 3, MAX_STORES // 2
    if _power(high, effect_size, alpha) < target_power:
        return SampleSize(None, None, estimated_power)
    while low < high:
        midpoint = (low + high) // 2
        if _power(midpoint, effect_size, alpha) >= target_power:
            high = midpoint
        else:
            low = midpoint + 1
    return SampleSize(low, ceil(low / retained), estimated_power)
