"""Compare observed store performance over two matched rollout windows."""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, DecimalException

from pricing.portfolio import CURRENCIES, IDENTIFIER

ZERO = Decimal(0)
FIELDS = ("store", "week_start", "currency", "revenue_ex_tax", "contribution_profit", "units", "in_stock_rate")


@dataclass(frozen=True)
class StoreWeek:
    store: str
    week: date
    currency: str
    revenue: Decimal
    contribution: Decimal
    units: Decimal
    in_stock: Decimal


@dataclass(frozen=True)
class Performance:
    weekly_contribution: Decimal
    weekly_units: Decimal
    contribution_margin: Decimal | None
    in_stock: Decimal


@dataclass(frozen=True)
class Guardrails:
    max_profit_drop: Decimal = ZERO
    max_units_drop_rate: Decimal = Decimal("0.05")
    max_margin_drop: Decimal = Decimal("0.02")
    max_stock_drop: Decimal = Decimal("0.02")


@dataclass(frozen=True)
class Comparison:
    baseline: Performance
    current: Performance
    units_change_rate: Decimal | None
    margin_change: Decimal | None
    breaches: tuple[str, ...]
    unavailable: tuple[str, ...]


@dataclass(frozen=True)
class MonitoringReport:
    baseline_weeks: tuple[date, ...]
    current_weeks: tuple[date, ...]
    per_store: dict[str, Comparison]
    excluded: dict[str, tuple[date, ...]]
    weekly: dict[date, Performance]
    cohort: Comparison | None


def read_store_weeks(text: str) -> list[StoreWeek]:
    reader = csv.DictReader(io.StringIO(text.strip().lstrip("\ufeff")))
    if not set(FIELDS).issubset(reader.fieldnames or ()):
        raise ValueError(f"Missing columns: {', '.join(sorted(set(FIELDS) - set(reader.fieldnames or ())))}")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Monitoring columns must be unique.")

    result = []
    seen = set()
    weekdays = {}
    for line, row in enumerate(reader, start=2):
        try:
            store, raw_week, currency = (row[field].strip() for field in FIELDS[:3])
            week = date.fromisoformat(raw_week)
            if raw_week != week.isoformat():
                raise ValueError("Use YYYY-MM-DD for week_start.")
            revenue, contribution, units, stock = (Decimal(row[field]) for field in FIELDS[3:])
            if not IDENTIFIER.fullmatch(store) or currency not in CURRENCIES:
                raise ValueError("Use a valid store ID and a supported currency.")
            if currency in weekdays and week.weekday() != weekdays[currency]:
                raise ValueError("Use the same week-start weekday within each currency.")
            if any(not x.is_finite() or abs(x) > 10**12 for x in (revenue, contribution, units, stock)):
                raise ValueError("Enter finite values within the supported range.")
            if revenue < ZERO or units < ZERO or contribution > revenue or not ZERO <= stock <= 1:
                raise ValueError("Check revenue, units, contribution, and the 0–1 in-stock rate.")
            key = (currency, store, week)
            if key in seen:
                raise ValueError("Duplicate store-week in the same currency.")
        except (AttributeError, TypeError, DecimalException) as error:
            raise ValueError(f"Row {line}: enter a store, ISO date, currency, and all numeric outcomes.") from error
        except ValueError as error:
            raise ValueError(f"Row {line}: {error}") from error
        weekdays[currency] = week.weekday()
        seen.add(key)
        result.append(StoreWeek(store, week, currency, revenue, contribution, units, stock))
    if not result:
        raise ValueError("The file has no store-week rows.")
    return result


def performance(rows: list[StoreWeek], weeks: int) -> Performance:
    revenue = sum(row.revenue for row in rows)
    contribution = sum(row.contribution for row in rows)
    return Performance(
        contribution / weeks,
        sum(row.units for row in rows) / weeks,
        contribution / revenue if revenue else None,
        sum(row.in_stock for row in rows) / len(rows),
    )


def compare(baseline: Performance, current: Performance, rules: Guardrails) -> Comparison:
    units = (
        (current.weekly_units - baseline.weekly_units) / baseline.weekly_units
        if baseline.weekly_units else None
    )
    margin = (
        current.contribution_margin - baseline.contribution_margin
        if baseline.contribution_margin is not None and current.contribution_margin is not None else None
    )
    metrics = (
        ("Contribution", current.weekly_contribution - baseline.weekly_contribution, rules.max_profit_drop),
        ("Units", units, rules.max_units_drop_rate),
        ("Margin", margin, rules.max_margin_drop),
        ("In-stock rate", current.in_stock - baseline.in_stock, rules.max_stock_drop),
    )
    return Comparison(
        baseline, current, units, margin,
        tuple(label for label, delta, limit in metrics if delta is not None and delta < -limit),
        tuple(label for label, delta, _ in metrics if delta is None),
    )


def monitor(
    data: list[StoreWeek], currency: str, through: date, window: int, rules: Guardrails,
) -> MonitoringReport:
    if not 1 <= window <= 26:
        raise ValueError("Use 1 to 26 weeks per comparison window.")
    if not rules.max_profit_drop.is_finite() or rules.max_profit_drop < ZERO:
        raise ValueError("Use a nonnegative contribution tolerance.")
    if any(not value.is_finite() or not ZERO <= value <= 1 for value in (
        rules.max_units_drop_rate, rules.max_margin_drop, rules.max_stock_drop,
    )):
        raise ValueError("Use tolerances from 0% to 100% for volume, margin, and availability.")
    weeks = tuple(through - timedelta(weeks=offset) for offset in reversed(range(window * 2)))
    baseline_weeks, current_weeks = weeks[:window], weeks[window:]
    stores = defaultdict(dict)
    for row in data:
        if row.currency != currency or row.week not in weeks:
            continue
        if row.week in stores[row.store]:
            raise ValueError(f"Duplicate record for {row.store} on {row.week.isoformat()}.")
        stores[row.store][row.week] = row

    per_store, excluded = {}, {}
    matched = []
    for store, observations in sorted(stores.items()):
        missing = tuple(week for week in weeks if week not in observations)
        if missing:
            excluded[store] = missing
            continue
        matched.append(observations)
        per_store[store] = compare(
            performance([observations[week] for week in baseline_weeks], window),
            performance([observations[week] for week in current_weeks], window),
            rules,
        )
    weekly = {week: performance([store[week] for store in matched], 1) for week in weeks} if matched else {}
    cohort = None
    if matched:
        cohort = compare(
            performance([store[week] for store in matched for week in baseline_weeks], window),
            performance([store[week] for store in matched for week in current_weeks], window),
            rules,
        )
    return MonitoringReport(baseline_weeks, current_weeks, per_store, excluded, weekly, cohort)
