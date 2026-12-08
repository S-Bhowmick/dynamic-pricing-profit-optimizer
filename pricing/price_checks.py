"""Compare an approved price batch with a live catalogue snapshot."""

import csv
import io
from dataclasses import dataclass
from decimal import Decimal, DecimalException

from pricing.engine import CENT, display_amount
from pricing.portfolio import CURRENCIES, EXPORT_FIELDS, IDENTIFIER

KEY_FIELDS = ("sku", "store", "currency", "price_basis", "tax_rate")
APPLIED_FIELDS = (*KEY_FIELDS, "applied_price")


@dataclass(frozen=True)
class Price:
    currency: str
    basis: str
    tax: Decimal
    amount: Decimal
    previous_amount: Decimal | None = None


def _read_amount(value: str, field: str) -> Decimal:
    amount = Decimal(value)
    if not amount.is_finite() or not 0 < amount <= 10**12 or amount.quantize(CENT) != amount:
        raise ValueError(f"{field} must be a positive price in whole minor units.")
    return amount


def read_prices(text: str, *, approved: bool) -> dict[tuple[str, str], Price]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    required = EXPORT_FIELDS if approved else APPLIED_FIELDS
    price_field = "new_price" if approved else "applied_price"
    prices = {}
    try:
        header = reader.fieldnames or []
        missing = set(required) - set(header)
        if missing:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}.")
        if len(header) != len(set(header)):
            raise ValueError("CSV columns must be unique.")
        for row in reader:
            try:
                if None in row or any(row[field] is None for field in required):
                    raise ValueError("Unexpected CSV row length.")
                sku, store, currency, basis = (row[field].strip() for field in KEY_FIELDS[:4])
                if not IDENTIFIER.fullmatch(sku) or not IDENTIFIER.fullmatch(store):
                    raise ValueError("Use a valid SKU and store ID.")
                if currency not in CURRENCIES or basis not in ("inclusive", "exclusive"):
                    raise ValueError("Use a supported currency and inclusive or exclusive price basis.")
                tax = Decimal(row["tax_rate"])
                if not tax.is_finite() or not 0 <= tax <= 1:
                    raise ValueError("Tax rate must be between zero and one.")
                amount = _read_amount(row[price_field], price_field)
                previous = _read_amount(row["old_price"], "old_price") if approved else None
                if previous == amount:
                    raise ValueError("An approved change needs different old and new prices.")
                key = (sku, store)
                if key in prices:
                    raise ValueError("Duplicate SKU-store pair.")
            except DecimalException as error:
                raise ValueError(f"Row {reader.line_num}: enter a valid price and tax rate.") from error
            except ValueError as error:
                raise ValueError(f"Row {reader.line_num}: {error}") from error
            prices[key] = Price(currency, basis, tax, amount, previous)
    except csv.Error as error:
        raise ValueError(f"Malformed CSV near row {reader.line_num}: {error}") from error
    if approved and not prices:
        raise ValueError("The approved CSV contains no price changes.")
    return prices


def applied_template(approved: dict[tuple[str, str], Price]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(APPLIED_FIELDS)
    writer.writerows(
        (sku, store, price.currency, price.basis, price.tax, "")
        for (sku, store), price in sorted(approved.items())
    )
    return output.getvalue()


def _price_status(expected: Price | None, observed: Price | None) -> tuple[str, str]:
    if expected is None:
        return "Outside batch", "This SKU-store pair is outside the approved file."
    if observed is None:
        return "Missing", "This SKU-store pair is missing from the applied file."
    mismatches = [
        label for label, approved, applied in (
            ("currency", expected.currency, observed.currency),
            ("price basis", expected.basis, observed.basis),
            ("tax rate", expected.tax, observed.tax),
        )
        if approved != applied
    ]
    if mismatches:
        return "Different price settings", ", ".join(mismatches)
    if expected.amount != observed.amount:
        return "Different price", "Applied amount differs from the approved amount."
    return "Matched", ""


def reconcile_prices(
    approved: dict[tuple[str, str], Price], applied: dict[tuple[str, str], Price],
) -> list[dict[str, str]]:
    results = []
    for sku, store in sorted(approved.keys() | applied.keys()):
        expected, observed = approved.get((sku, store)), applied.get((sku, store))
        status, detail = _price_status(expected, observed)
        record = {"sku": sku, "store": store, "status": status, "detail": detail}
        for label, price in (("approved", expected), ("applied", observed)):
            record.update({
                f"{label}_price": display_amount(price.amount) if price else "",
                f"{label}_currency": price.currency if price else "",
                f"{label}_price_basis": price.basis if price else "",
                f"{label}_tax_rate": str(price.tax) if price else "",
            })
        results.append(record)
    return results


def rollback_candidates(
    approved: dict[tuple[str, str], Price], applied: dict[tuple[str, str], Price],
) -> list[dict[str, str]]:
    """Propose the original prices for rows still matching the approved change."""
    candidates = []
    for (sku, store), expected in sorted(approved.items()):
        status, _ = _price_status(expected, applied.get((sku, store)))
        if status != "Matched" or expected.previous_amount is None or expected.previous_amount == expected.amount:
            continue
        candidates.append({
            "sku": sku,
            "store": store,
            "currency": expected.currency,
            "price_basis": expected.basis,
            "tax_rate": str(expected.tax),
            "expected_current_price": display_amount(expected.amount),
            "rollback_price": display_amount(expected.previous_amount),
        })
    return candidates
