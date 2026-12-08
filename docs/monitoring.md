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
