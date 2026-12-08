# M5 data pipeline

The pipeline produces an auditable daily sales and price panel for a single store and category. Use it to prepare inputs for demand forecasting and elasticity analysis. The default sample takes the first 100 matching `FOODS` SKUs at store `CA_1` in source file order. This deterministic sample is for development and can be biased toward the departments listed first.

## Download the competition data

Use the [M5 Forecasting – Accuracy competition data page](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data) to obtain `calendar.csv`, `sell_prices.csv`, and `sales_train_evaluation.csv`. With your Kaggle CLI already authenticated and competition access enabled, run:

```sh
mkdir -p data/raw/m5
kaggle competitions download -c m5-forecasting-accuracy -p data/raw/m5
unzip -n data/raw/m5/m5-forecasting-accuracy.zip -d data/raw/m5
python -m pricing.m5
```

Keep credentials, downloaded data, and generated panels out of Git. The default input and output directories are ignored.

## Reproduce with the Nixtla archive

The [Nixtla M5 archive](https://github.com/Nixtla/m5-forecasts/tree/main/datasets) distributes a variant of the competition CSVs. Its sales file omits `id`, and its calendar omits `d`. The explicit Nixtla mode reconstructs the series identifier and verifies the calendar dates are consecutive from the known M5 start date before mapping them to `d_1`, `d_2`, and so on.

```sh
mkdir -p data/raw/m5
curl -fL https://raw.githubusercontent.com/Nixtla/m5-forecasts/main/datasets/m5.zip \
  -o data/raw/m5/nixtla-m5.zip
unzip -n data/raw/m5/nixtla-m5.zip calendar.csv sell_prices.csv sales_train_evaluation.csv \
  -d data/raw/m5
python -m pricing.m5 --source-format nixtla
```

Use separate input directories if keeping both variants on disk.

## Change the sample

```sh
python -m pricing.m5 --store TX_1 --category HOUSEHOLD --limit 50 \
  --start 2015-01-01 --end 2016-03-31 --output data/processed/m5_tx_sample.csv
```

Add `--source-format nixtla` for the Nixtla files. To use the shorter competition training history, supply `--sales-file sales_train_validation.csv` and ensure that CSV is extracted.

## Output and quality checks

| Input | Join or validation |
|---|---|
| Daily unit sales | Convert the wide day columns to one row per item, store, and date. Reject duplicate series in the selected rows and invalid units. |
| Calendar | Map each sales day to a date, retail week, events, and the store state's SNAP indicator. Reject missing sales days and duplicate calendar keys. |
| Weekly selling prices | Join by store, item, and retail week. Reject duplicate selected prices and invalid amounts. |

The command writes a CSV and prints a JSON summary. Its `rows_missing_price` count includes days with no weekly price record. Those rows retain their recorded sales and have a blank `sell_price_usd` plus `has_price=0`. Review `positive_sales_missing_price` before fitting a price-response model. A missing price does not establish why a product was unavailable, and recorded zero sales cannot establish that inventory was available. The source supplies US selling prices and no verified unit costs.

A failed run leaves any existing output intact. The pipeline uses the Python standard library and keeps memory use bounded by the SKU sample and available history. CSV is the handoff format for this milestone so the sample can be inspected without installing a database.

## Verified sample

A local run against the Nixtla archive generated 194,100 rows across 100 food SKUs at `CA_1` and 1,941 dates (2011-01-29 through 2016-05-22). There were 25,389 rows without a joined price, all with zero recorded sales. The archive used for this run had SHA-256 `cc704ba15d6802f8262e6ec7d4c6041e4ad6366a94365e8c84f721e450eed774`.
