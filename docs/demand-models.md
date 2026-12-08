# Weekly forecasts and price elasticity

Use the forecasting report to compare methods for planning weekly sales. Use the elasticity report to decide where there is enough price history to investigate a pricing change.

## Run the report

From the repository root, create the M5 sample using the [data guide](m5-data.md), then run:

```sh
python -m pip install -r requirements-models.txt
python -m pricing.demand --data-source m5
python -m unittest discover -s tests -p 'test_demand.py' -v
```

The command writes `data/processed/model_report.json`. It records the SHA-256 of the input CSV, the span of complete priced retail weeks and the SKU-store series count, the backtest settings, and the runtime versions. Use `--data-source m5` for competition data or `--data-source synthetic` for generated data. The source label reflects the operator's selection. The file hash lets reviewers compare the exact input bytes. Use `--panel` and `--output` for custom paths and `--folds` and `--weeks-per-fold` to change the evaluation window. The simulator and the data ingestion command still run with Python's standard library.

## Forecast design

- The target is weekly observed units sold. The panel includes complete seven-day retail weeks with a consistent recorded selling price. Complete priced weeks with zero sales count toward forecasting.
- The baseline uses units from 52 weeks earlier. If that history is missing it uses the four-week average when available, then the previous week's units. Both methods are scored on the same eligible series-weeks.
- The gradient-boosted model uses scikit-learn's histogram-based Poisson regressor. Inputs include calendar-aligned sales lags, a trailing four-week average, seasonal features, and the planned selling price relative to the previous week's price. Historical held-out prices stand in for planned prices that would be available at decision time.
- Each fold fits on earlier weeks, calibrates a nominal 90% interval on the following eight weeks, and scores one-week-ahead predictions across a subsequent test block. The fit stays fixed during each test block. Each week's forecast can use sales observed through the preceding week. Interval coverage is empirical and can vary by product and period.
- The report also trains on all eligible history and forecasts the week following the last complete priced week. It holds that week's reference prices fixed for active products. The final two partial daily observations in the default M5 sample are excluded from fitting. This is a historical demonstration.

## Compare performance by SKU-store

The **Model evidence → Forecast accuracy by SKU-store** table compares both models on the same held-out weeks for each series. Start with series where boosting has higher mean absolute error and use the weeks tested, signed bias, and interval coverage to decide what merits investigation. The report JSON also includes weighted absolute percentage error and total observed units for each series. WAPE is unavailable when a series has zero total observed units. Treat rankings from short histories as descriptive.

## Price-response design

Each category gets a pooled log-log regression using complete priced weeks with positive sales. SKU-store fixed effects account for persistent differences between series. Retail-week fixed effects account for shared calendar and market effects. Standard errors are clustered by SKU-store. The report includes a SKU-only estimate on the same sample as a sensitivity check.

The report gives each SKU's positive-sales week count, number of observed prices, and minimum and maximum observed price. Ten series with within-series price variation and 26 observed weeks are minimum screening thresholds for fitting each pooled model. A candidate outside the observed range calls for extrapolation, and a candidate inside the range can still fall in a gap in observed prices. These diagnostics do not validate the effect of a price change.

The fitted slope describes the association between price and observed units in positive-sales weeks. Stockouts, simultaneous promotions, and prices set in anticipation of demand can bias it. Excluding zero-sales weeks also changes the estimand. Validate price changes in a controlled pilot before treating the slope as causal. The pricing simulator continues to use explicitly supplied elasticity and costs.

## Verified M5 backtest

The default sample uses 100 food SKU-store series from `CA_1`. The panel contains 24,073 complete priced SKU-weeks. Four rolling test blocks scored 1,600 forecasts, covering retail weeks starting 30 January through 14 May 2016.

| Forecast | Mean absolute error, units per SKU-week | WAPE | Mean bias, units per SKU-week |
|---|---:|---:|---:|
| Seasonal baseline | 8.70 | 78.49% | +1.68 |
| Gradient boosting | 4.58 | 41.32% | −0.07 |

WAPE is total absolute error divided by total observed units. Bias is predicted minus observed units. The model's nominal 90% interval covered 89.94% of the held-out observations.

Among 18,714 positive-sales SKU-weeks, 85 series showed at least two prices. The pooled estimate was −1.97 with SKU-store and week fixed effects (clustered 95% interval −2.51 to −1.42), and −1.67 with SKU-store effects alone. The estimate's shift when common week effects are included is a reason to validate before using it in pricing decisions.

## Test the pipeline offline

With the modelling dependencies installed, run the integration test without downloading M5:

```sh
python -m unittest discover -s tests -p test_model_pipeline.py -v
```

It generates synthetic M5-format files in a temporary directory and runs the ingestion and modelling commands. It checks missing price handling, backtest and next-week forecast coverage, and recovery of the price-response coefficient used to generate the synthetic sales. The historical performance figures above come from the M5 sample.
