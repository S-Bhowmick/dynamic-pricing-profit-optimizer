"""Prepare a daily SKU-store panel from the Kaggle M5 competition CSV files."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

PRODUCT_FIELDS = ("id", "item_id", "dept_id", "cat_id", "store_id", "state_id")
EVENT_FIELDS = ("event_name_1", "event_type_1", "event_name_2", "event_type_2")
SNAP_FIELDS = ("snap_CA", "snap_TX", "snap_WI")
OUTPUT_FIELDS = (
    *PRODUCT_FIELDS, "d", "date", "wm_yr_wk", *EVENT_FIELDS, "snap",
    "units", "sell_price_usd", "has_price",
)


def require_columns(reader: csv.DictReader, columns: tuple[str, ...], path: Path) -> None:
    missing = sorted(set(columns) - set(reader.fieldnames or ()))
    if missing:
        raise ValueError(f"{path.name} is missing columns {', '.join(missing)}")


def load_calendar(path: Path, source_format: str) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        required = ("date", "wm_yr_wk", *EVENT_FIELDS, *SNAP_FIELDS)
        if source_format == "kaggle":
            required = ("d", *required)
        require_columns(reader, required, path)
        calendar = {}
        dates = set()
        for day_number, row in enumerate(reader, start=1):
            day_date = date.fromisoformat(row["date"])
            if source_format == "nixtla":
                if day_date != date(2011, 1, 29) + timedelta(days=day_number - 1):
                    raise ValueError(f"Unexpected calendar date for M5 day {day_number}")
                row["d"] = f"d_{day_number}"
            day = row["d"]
            for field in EVENT_FIELDS:
                if row[field] == "NA":
                    row[field] = ""
            if day in calendar or day_date in dates:
                raise ValueError(f"Duplicate calendar day or date for {day}")
            if not row["wm_yr_wk"] or any(row[field] not in ("0", "1") for field in SNAP_FIELDS):
                raise ValueError(f"Invalid week or SNAP values for {day}")
            calendar[day] = row
            dates.add(day_date)
    return calendar


def select_sales(path, calendar, store, category, limit, start, end, source_format):
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        require_columns(reader, PRODUCT_FIELDS if source_format == "kaggle" else PRODUCT_FIELDS[1:], path)
        days = [field for field in reader.fieldnames if re.fullmatch(r"d_\d+", field)]
        if not days:
            raise ValueError(f"{path.name} contains no daily sales columns")
        missing = set(days) - calendar.keys()
        if missing:
            raise ValueError(f"Calendar is missing {len(missing)} sales days, including {min(missing)}")
        days.sort(key=lambda day: calendar[day]["date"])
        days = [
            day for day in days
            if start <= date.fromisoformat(calendar[day]["date"]) <= end
        ]
        if not days:
            raise ValueError("The selected dates contain no daily sales columns")

        sales = {}
        split = path.stem.removeprefix("sales_train_")
        for row in reader:
            if row["store_id"] != store or (category and row["cat_id"] != category):
                continue
            key = (row["store_id"], row["item_id"])
            if key in sales:
                raise ValueError(f"Duplicate sales row for {key}")
            if source_format == "nixtla":
                row["id"] = f"{row['item_id']}_{row['store_id']}_{split}"
            if not all(row[field] for field in PRODUCT_FIELDS):
                raise ValueError(f"Missing product identifiers for {key}")
            if f"snap_{row['state_id']}" not in SNAP_FIELDS:
                raise ValueError(f"Unknown M5 state for {key}")
            sales[key] = row
            if len(sales) == limit:
                break
    if not sales:
        raise ValueError("No sales rows match the selected store and category")
    return days, sales


def load_prices(path, product_keys, weeks):
    prices = {}
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        require_columns(reader, ("store_id", "item_id", "wm_yr_wk", "sell_price"), path)
        for row in reader:
            product = (row["store_id"], row["item_id"])
            week = row["wm_yr_wk"]
            if product not in product_keys or week not in weeks:
                continue
            key = (*product, week)
            if key in prices:
                raise ValueError(f"Duplicate price row for {key}")
            try:
                price = Decimal(row["sell_price"])
            except InvalidOperation as error:
                raise ValueError(f"Invalid sell price for {key}") from error
            if not price.is_finite() or price <= 0:
                raise ValueError(f"Invalid sell price for {key}")
            prices[key] = row["sell_price"]
    return prices


def prepare_panel(raw_dir, output, *, store, category, limit, start, end, sales_file, source_format="kaggle"):
    """Write a validated panel atomically and return its coverage counts."""
    if limit < 1 or start > end:
        raise ValueError("Use a positive SKU limit and an ordered date range")
    source_paths = [raw_dir / name for name in ("calendar.csv", sales_file, "sell_prices.csv")]
    if output.resolve() in {path.resolve() for path in source_paths}:
        raise ValueError("Choose an output path outside the input files")

    calendar_file, sales_path, prices_file = source_paths
    calendar = load_calendar(calendar_file, source_format)
    days, sales = select_sales(sales_path, calendar, store, category, limit, start, end, source_format)
    weeks = {calendar[day]["wm_yr_wk"] for day in days}
    prices = load_prices(prices_file, sales.keys(), weeks)
    counts = Counter(rows=0, rows_missing_price=0, positive_sales_missing_price=0)

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8", dir=output.parent, delete=False
        ) as target:
            temp_path = Path(target.name)
            writer = csv.DictWriter(target, fieldnames=OUTPUT_FIELDS)
            writer.writeheader()
            for (store_id, item_id), row in sales.items():
                product = {field: row[field] for field in PRODUCT_FIELDS}
                for day in days:
                    event = calendar[day]
                    try:
                        units = int(row[day])
                    except (ValueError, TypeError) as error:
                        raise ValueError(f"Invalid sales units for {row['id']} on {day}") from error
                    if units < 0:
                        raise ValueError(f"Negative sales units for {row['id']} on {day}")
                    price = prices.get((store_id, item_id, event["wm_yr_wk"]), "")
                    counts["rows"] += 1
                    counts["rows_missing_price"] += not price
                    counts["positive_sales_missing_price"] += not price and units > 0
                    writer.writerow({
                        **product,
                        **{field: event[field] for field in ("d", "date", "wm_yr_wk", *EVENT_FIELDS)},
                        "snap": event[f"snap_{row['state_id']}"],
                        "units": units,
                        "sell_price_usd": price,
                        "has_price": int(bool(price)),
                    })
        temp_path.replace(output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    return {
        "output": str(output), "sales_file": sales_file, "source_format": source_format, "store": store,
        "category": category, "sku_store_series": len(sales),
        "first_date": calendar[days[0]]["date"], "last_date": calendar[days[-1]]["date"],
        "distinct_days": len(days), **counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/m5"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/m5_sample.csv"))
    parser.add_argument("--source-format", choices=("kaggle", "nixtla"), default="kaggle")
    parser.add_argument("--store", default="CA_1")
    parser.add_argument("--category", choices=("FOODS", "HOBBIES", "HOUSEHOLD"), default="FOODS")
    parser.add_argument("--limit", type=int, default=100, help="First N matching SKUs in file order")
    parser.add_argument("--start", type=date.fromisoformat, default=date.min)
    parser.add_argument("--end", type=date.fromisoformat, default=date.max)
    parser.add_argument(
        "--sales-file", choices=("sales_train_validation.csv", "sales_train_evaluation.csv"),
        default="sales_train_evaluation.csv",
    )
    args = parser.parse_args()
    try:
        summary = prepare_panel(
            args.raw_dir, args.output, store=args.store, category=args.category, limit=args.limit,
            start=args.start, end=args.end, sales_file=args.sales_file, source_format=args.source_format,
        )
    except (OSError, TypeError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
