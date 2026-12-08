# Monitor a pricing rollout

Open **Monitoring** in the [dashboard](dashboard.md). Upload completed store-week results or explore the synthetic UK example. Use the same store definitions, currency, product scope, and accounting rules across both periods.

## Data and comparison

| Field | Definition |
|---|---|
| `store` | Store identifier. Use a consistent identifier throughout the upload. |
| `week_start` | Weekly period start in YYYY-MM-DD format. Use a consistent starting weekday per currency. |
| `currency` | GBP, USD, EUR, CAD, AUD, or BDT. Results are calculated one currency at a time. |
| `revenue_ex_tax` | Actual revenue excluding applicable sales tax. |
| `contribution_profit` | Revenue less the variable costs attributable to sales. Negative contribution is supported. |
| `units` | Actual units sold in the reporting week. |
| `in_stock_rate` | Share of time or product checks in stock, between 0 and 1. Keep the definition consistent. |

Select the last completed week and the number of weeks per period. For a rollout, select the last follow-up week so the split between the two consecutive windows aligns with the rollout date. The dashboard compares stores present in every week of both windows. The coverage panel identifies stores seen in the selected windows that are missing one or more rows. A store absent from both windows requires checking against your rollout roster.

Weekly contribution and units are totals across the matched stores divided by the number of weeks. Contribution margin is total contribution divided by total tax-exclusive revenue. In-stock rate averages store-week rates equally. Unit change is unavailable when baseline units are zero. Margin change is unavailable when either period's revenue is zero.

## Guardrails and export

Set how much contribution, units, margin, or in-stock rate can fall. The app evaluates the limits for the matched portfolio and for each store. Contribution thresholds use absolute currency per week, unit thresholds use relative percentages, and margin and availability thresholds use percentage points. The CSV export includes the matched portfolio, store metrics, breaches, comparison dates, and thresholds.

In the synthetic example, matched weekly contribution rises from **£2,575.00 to £2,777.50**. Leeds breaches all four default guardrails. The aggregate in-stock rate also breaches its guardrail. Manchester is excluded because it is missing the week beginning 26 October 2026.

The report describes observed changes. Seasonality, promotions, and inventory can influence results. Use the [controlled pilot](portfolio-pilot.md) for a comparison against a holdout.


## Check that approved prices went live

In **Monitoring → Check applied prices**, upload an approved price-change export from the portfolio review. Download the applied price template or align your catalogue export to its columns. Use one row per SKU-store from a single snapshot, for the same rollout date and sales channel. Keep the SKU and store IDs exactly as they appear in the approval file.

Record the catalogue selling price as `applied_price` with its currency, tax rate as a decimal fraction, and `inclusive` or `exclusive` price basis. Compare the results by SKU-store. Amounts are compared only where currency, price basis, and tax rate match. Rows outside the approved batch are listed for reference. An entire catalogue can include these rows legitimately.

Download the reconciliation CSV to review missing and mismatched prices with the rollout team. The tool compares the two files supplied. For a pilot, retain dated catalogue snapshots and confirm the snapshots represent the prices customers were offered.


### Prepare a rollback

Reviewers can download a rollback candidate file after reconciliation. It includes rows where the applied snapshot exactly matches the approved price and settings. Each row contains the previous selling price and the expected current price. Use a fresh snapshot from the same market and channel before applying a rollback. Confirm that the current amount, currency, tax basis, and tax rate still match the candidate. The export is a review aid for your pricing team. Apply any approved rollback through your own pricing system.
