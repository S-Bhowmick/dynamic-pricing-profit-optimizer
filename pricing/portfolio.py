"""Select an auditable batch of prices under shared business constraints."""

import csv
import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, DecimalException, ROUND_CEILING

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from pricing.engine import PricingInputs, Scenario, display_amount, evaluate

CURRENCIES = ("GBP", "USD", "EUR", "CAD", "AUD", "BDT")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,79}")
REQUIRED = (
    "sku", "store", "currency", "price_basis", "current_price", "weekly_units",
    "elasticity", "unit_cost", "tax_rate", "minimum_margin", "maximum_price_change", "candidate_prices",
)
OPTIONAL = ("available_units", "minimum_price", "maximum_price", "price_endings")
EXPORT_FIELDS = ("sku", "store", "currency", "price_basis", "tax_rate", "old_price", "new_price")


@dataclass(frozen=True)
class Product:
    sku: str
    store: str
    currency: str
    price_basis: str
    tax_rate: Decimal
    inputs: PricingInputs
    candidates: tuple[Decimal, ...]


@dataclass(frozen=True)
class PriceDecision:
    product: Product
    current: Scenario
    selected: Scenario


@dataclass(frozen=True)
class PortfolioPlan:
    decisions: tuple[PriceDecision, ...]
    max_changes: int
    minimum_volume_ratio: Decimal

    @property
    def changed(self) -> tuple[PriceDecision, ...]:
        return tuple(d for d in self.decisions if d.current.price != d.selected.price)

    def totals(self, view: str) -> tuple[Decimal, Decimal]:
        scenarios = [getattr(decision, view) for decision in self.decisions]
        return (
            Decimal(sum(hundredths(s.expected_units) for s in scenarios)) / 100,
            Decimal(sum(hundredths(s.contribution_profit) for s in scenarios)) / 100,
        )

    def snapshot(self) -> str:
        """Canonical payload for a decision, including model inputs and every selected price."""
        return json.dumps(
            {"method": "discrete_constant_elasticity_v1", **asdict(self)},
            sort_keys=True, separators=(",", ":"), default=str,
        )


@dataclass(frozen=True)
class ImportIssue:
    line: int | None
    message: str

    def __str__(self) -> str:
        return f"Row {self.line}: {self.message}" if self.line is not None else self.message


@dataclass(frozen=True)
class PortfolioImport:
    products: tuple[Product, ...]
    errors: tuple[ImportIssue, ...]
    warnings: tuple[ImportIssue, ...]


def _decimal(value: str, column: str) -> Decimal:
    try:
        number = Decimal(value)
    except DecimalException as error:
        raise ValueError(f"{column} must be a number.") from error
    if not number.is_finite():
        raise ValueError(f"{column} must be finite.")
    return number


def _read_product(row: dict[str, str]) -> Product:
    sku, store, currency, basis = (row[key].strip() for key in REQUIRED[:4])
    if not IDENTIFIER.fullmatch(sku) or not IDENTIFIER.fullmatch(store):
        raise ValueError("SKU and store IDs must start with a letter or a number.")
    if currency not in CURRENCIES or basis not in ("inclusive", "exclusive"):
        raise ValueError("Use a supported currency code and inclusive or exclusive price basis.")
    tax = _decimal(row["tax_rate"], "tax_rate")
    if not 0 <= tax <= 1:
        raise ValueError("Tax rate must be between 0 and 1.")
    raw_candidates = row["candidate_prices"].split("|") if row["candidate_prices"].strip() else []
    if len(raw_candidates) > 30:
        raise ValueError("Enter at most 30 candidate prices per SKU.")
    candidates = tuple(_decimal(value, "candidate_prices") for value in raw_candidates)
    endings = row.get("price_endings", "").strip()
    endings = endings.split("|") if endings else []
    if any(not re.fullmatch(r"[0-9]{2}", value) for value in endings):
        raise ValueError("Each price ending must be written as two digits.")
    inputs = PricingInputs(
        **{name: _decimal(row[name], name) for name in (
            "current_price", "weekly_units", "elasticity", "unit_cost",
            "minimum_margin", "maximum_price_change",
        )},
        tax_rate=tax if basis == "inclusive" else Decimal(0),
        **{name: _decimal(row[name], name) for name in OPTIONAL[:3] if row.get(name, "").strip()},
        price_endings=tuple(int(ending) for ending in endings),
    )
    return Product(sku, store, currency, basis, tax, inputs, candidates)


def inspect_portfolio(text: str) -> PortfolioImport:
    """Report CSV issues without sending a partially valid batch to the solver."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    products = []
    errors = []
    warnings = []
    keys = {}
    row_count = 0
    try:
        header = next((row for row in reader if row), [])
        missing = set(REQUIRED) - set(header)
        if missing:
            return PortfolioImport((), (ImportIssue(None, f"Missing CSV columns: {', '.join(sorted(missing))}"),), ())
        if len(set(header)) != len(header):
            return PortfolioImport((), (ImportIssue(None, "Portfolio columns must be unique."),), ())

        while True:
            line = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if not values:
                continue
            row_count += 1
            if row_count > 200:
                errors.append(ImportIssue(line, "A batch can contain at most 200 SKU-store rows."))
                break
            row = dict(zip(header, values))
            try:
                if len(values) > len(header) or not set(REQUIRED).issubset(row):
                    raise ValueError("Unexpected CSV row length.")
                item = _read_product(row)
                key = (item.sku, item.store)
                if key in keys:
                    raise ValueError(f"The SKU-store pair is duplicated from row {keys[key]}.")
                keys[key] = line
                current, *alternatives = evaluate(item.inputs, list(item.candidates))
            except ValueError as error:
                errors.append(ImportIssue(line, str(error)))
                continue
            except DecimalException:
                errors.append(ImportIssue(line, "The values exceed the supported calculation precision."))
                continue
            products.append(item)
            if item.inputs.available_units is None:
                warnings.append(ImportIssue(line, "Inventory is blank. The sales estimate assumes uncapped stock."))
            if current.rules_failed:
                warnings.append(ImportIssue(line, "The current price breaks at least one pricing rule."))
            if not any(not price.rules_failed for price in alternatives):
                warnings.append(ImportIssue(line, "No eligible alternative price. Check the candidates and pricing rules."))
    except csv.Error as error:
        errors.append(ImportIssue(reader.line_num or None, f"Malformed CSV: {error}"))

    if not row_count and not errors:
        errors.append(ImportIssue(None, "The portfolio contains no SKU-store rows."))
    if len({item.currency for item in products}) > 1:
        errors.append(ImportIssue(None, "Use one currency per portfolio batch."))
    ordered = tuple(sorted(products, key=lambda item: (item.store, item.sku)))
    return PortfolioImport(ordered, tuple(errors), tuple(warnings))


def read_portfolio(text: str) -> list[Product]:
    result = inspect_portfolio(text)
    if result.errors:
        raise ValueError(str(result.errors[0]))
    return list(result.products)


def hundredths(number: Decimal) -> int:
    return int(Decimal(display_amount(number)) * 100)


def optimise_portfolio(
    products: list[Product], *, max_changes: int, minimum_volume_ratio: Decimal
) -> PortfolioPlan | None:
    """Maximise profit in minor units, then break ties by preferring fewer price changes."""
    if not products or not 0 <= max_changes <= len(products):
        raise ValueError("Use a nonempty portfolio and a change cap between zero and its size.")
    if not minimum_volume_ratio.is_finite() or not 0 <= minimum_volume_ratio <= 1:
        raise ValueError("Minimum volume ratio must be between zero and one.")
    if len({(item.store, item.sku) for item in products}) != len(products):
        raise ValueError("The portfolio contains duplicate SKU-store pairs.")
    if len({item.currency for item in products}) != 1:
        raise ValueError("Use one currency per portfolio batch.")

    baselines = []
    options = []
    row_indices = []
    column_indices = []
    for product_index, item in enumerate(products):
        baseline, *alternatives = evaluate(item.inputs, list(item.candidates))
        eligible = [s for s in (baseline, *alternatives) if not s.rules_failed]
        if not eligible:
            return None
        baselines.append(baseline)
        for scenario in eligible:
            row_indices.append(product_index)
            column_indices.append(len(options))
            options.append((product_index, scenario))

    changes = np.array([int(s.price != baselines[i].price) for i, s in options], dtype=np.int64)
    profits = [hundredths(s.contribution_profit) - hundredths(baselines[i].contribution_profit) for i, s in options]
    volumes = [hundredths(s.expected_units) for _, s in options]
    if sum(abs(value) for value in profits) > 10**11 or sum(volumes) > 10**11:
        raise ValueError("Batch totals exceed solver precision limits. Use a smaller batch.")
    current_volume = sum(hundredths(s.expected_units) for s in baselines)
    minimum_volume = int((current_volume * minimum_volume_ratio).to_integral_value(rounding=ROUND_CEILING))

    choices = coo_matrix(
        (np.ones(len(options)), (row_indices, column_indices)), shape=(len(products), len(options))
    ).tocsc()
    shared_rules = LinearConstraint(
        np.array([changes, volumes, profits]),
        [-np.inf, minimum_volume, 0], [max_changes, np.inf, np.inf],
    )
    result = milp(
        c=-(len(products) + 1) * np.array(profits) + changes,
        integrality=np.ones(len(options)),
        bounds=Bounds(0, 1),
        constraints=[LinearConstraint(choices, 1, 1), shared_rules],
        options={"mip_rel_gap": 0, "time_limit": 20},
    )
    if result.status == 2:
        return None
    if not result.success or result.x is None:
        raise ValueError("The solver could not verify an optimal plan. Try a smaller batch.")
    selected = [options[index] for index in np.flatnonzero(result.x > 0.5)]
    if [index for index, _ in selected] != list(range(len(products))):
        raise ValueError("The solver returned an incomplete selection.")
    decisions = tuple(
        PriceDecision(products[index], baselines[index], scenario) for index, scenario in selected
    )
    plan = PortfolioPlan(decisions, max_changes, minimum_volume_ratio)
    selected_volume, selected_profit = plan.totals("selected")
    if (len(plan.changed) > max_changes or hundredths(selected_volume) < minimum_volume
            or selected_profit < plan.totals("current")[1]):
        raise ValueError("The selected batch does not satisfy the portfolio constraints.")
    return plan


def fingerprint(snapshot: str) -> str:
    return hashlib.sha256(snapshot.encode("utf-8")).hexdigest()


def prices_csv(plan: PortfolioPlan) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(EXPORT_FIELDS)
    for change in plan.changed:
        item = change.product
        writer.writerow((
            item.sku, item.store, item.currency, item.price_basis, item.tax_rate,
            display_amount(change.current.price), display_amount(change.selected.price),
        ))
    return output.getvalue()
