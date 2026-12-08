# Portfolio pricing and controlled pilots

Run the [dashboard](dashboard.md) and choose **Portfolio** or **Controlled pilot**. Both tabs include synthetic UK examples. The portfolio uses a GBP product catalogue and configurable tax treatment. The pilot uses eight synthetic stores assigned to treatment or holdout.

## Build a portfolio batch

Download the CSV template, enter one row per SKU-store, and upload it. A batch uses one currency and accepts up to 200 SKU-store rows and 30 candidate prices per row.

| Field | Meaning |
|---|---|
| `sku`, `store`, `currency` | Unique SKU-store pair and a supported ISO currency code. |
| `price_basis`, `current_price`, `candidate_prices` | Enter `inclusive` or `exclusive`, the current price, and alternatives separated by `\|`. Candidate and current prices use the same basis. Blank candidates allow the current price only. |
| `weekly_units`, `elasticity`, `unit_cost` | Expected units at the current price, a nonpositive price elasticity, and per-unit variable cost. Include relevant fees in the cost. |
| `tax_rate`, `minimum_margin`, `maximum_price_change` | Rates as decimal fractions. For example, `0.20` is 20%. Tax is removed from revenue when prices are entered tax-inclusive. |
| `available_units`, `minimum_price`, `maximum_price`, `price_endings` | Optional availability cap and per-SKU price rules. Use two-digit endings separated by `\|`, for example `49\|99`. |

After upload, check the row count and the preflight table. Errors identify the CSV line or a file-wide problem such as mixed currencies. Correct and re-upload the file before solving. Warnings flag missing stock limits, current prices that break rules, and products without an eligible alternative. Review these before relying on the result.

Set the maximum number of changes and the minimum share of baseline volume to retain. The solver selects one eligible price for each SKU-store and maximises total expected contribution. It enforces the two shared constraints and requires total contribution to match or exceed the current-price baseline. At equal profit it favours fewer price changes. It evaluates contribution to the nearest minor currency unit and volume to the nearest hundredth of a unit per SKU before summing. It withholds a plan if the constraints are infeasible or optimality cannot be verified within the solve window.

The default batch selects two changes, coffee at £11.50 and oats at £4.20. Estimated volume is 495.65 units against a 510-unit baseline, and estimated contribution increases from £1,732.75 to £1,754.82. These are scenario outputs. Demand responds to each SKU's own price in this model. A category pilot should use an outcome scope that includes relevant substitutes so the measured result can capture switching within that scope.

## Approve and export

Enter a reviewer name and save **Approve**, **Hold**, or **Decline**. The local SQLite history stores each decision with the UTC timestamp and the exact assumptions, constraints, and selected prices. **Recent audit history** exposes the latest 25 recorded decisions and lets you download their snapshots.

The export contains changed SKU-store rows only, with old and new prices, currency, tax rate, and price basis. It checks that the exact plan's latest decision is Approve when downloaded. A later Hold or Decline blocks new exports of that plan. Previously downloaded CSV files can still be used, so reconcile any exported files with the latest decision before loading them into a pricing system.

The review database defaults to `data/processed/portfolio_reviews.sqlite3`. Set `PRICING_REVIEW_DB` to use a different local database or persistent volume. In local demo mode, reviewer names are entered by users and anyone with access to the dashboard can see its audit history. For a shared pilot workspace, configure [reviewer access](reviewer-access.md). See [audit backups](audit-backups.md) for the snapshot and recovery commands.

## Design and measure a pilot

Use **Controlled pilot → Plan sample size** before assigning stores. Enter the smallest meaningful weekly contribution change per store and the standard deviation across stores of their changes between two comparable pre-pilot windows. Match those windows to the pilot's intended baseline and follow-up lengths. Use the same currency for both inputs. The planner estimates power for a balanced two-sided test on independent store-level changes with a common variance. It reserves whole stores for expected dropout and reports when the design exceeds the 200-store limit.

For example, an effect of £50 with a £100 standard deviation at 80% target power and 5% significance needs 64 analysable stores per arm. With a 10% dropout allowance, recruit 72 per arm. Those figures illustrate the calculator. Estimate the variation from comparable stores before using it for a live trial. Size separately for guardrail outcomes if they drive the rollout decision.

1. Fix the participating stores, treatment week, baseline and follow-up windows, outcome scope, and guardrails before rollout. Enter store IDs and a seed to generate a reproducible assignment with at least three stores per group. Set the minimum contribution gain, maximum units loss, and maximum in-stock rate drop in **Set outcome criteria**. Download and retain the plan. Apply the reviewed pricing policy to treatment stores and keep the existing policy in holdout stores for the planned window.
2. Before prices change, use **Check baseline before rollout** to download the baseline template and upload the pre-treatment store-weeks. Review the treatment and holdout means for contribution, units, and in-stock rate. The standardised difference divides the group gap by the pooled spread of store averages. It is unavailable when there is no within-group spread. Use the comparison to understand the groups you will measure and retain the saved assignment.
3. Download the outcome CSV template. Fill every assigned store-week using the same product scope and accounting rules. Record contribution profit net of sales tax and variable costs, units sold, and an in-stock rate from 0 to 1. Confirm treatment adherence, overlapping promotions, and potential spillovers before interpreting results.
4. Reload the saved plan and upload outcomes. The analysis averages baseline and follow-up weeks within each store, then subtracts the holdout group's average change from the treatment group's average change. It reports effects per store-week, an approximate Welch 95% interval for contribution using stores as the unit of inference, and checks the point estimates against the contribution target and guardrails in the saved plan. The analysis does not offer threshold editing. Older plans are still readable and show effect estimates without a criteria assessment.

The synthetic demo shows +£77.19 contribution per store-week (95% interval £47.33 to £107.05), −5.50 units, and −0.46 percentage points in stock. It breaches the default unit guardrail of a maximum loss of five units per store-week. The example exercises the workflow. For a live decision, size the pilot for the smallest effect worth detecting and review the guardrails alongside the uncertainty interval.


## Keep a review record

After analysis, use **Download pilot results** to save the plan, outcome estimates, contribution interval, baseline comparison, and criteria assessment together. The JSON includes a schema version and a SHA-256 fingerprint of the CSV text after normalising line endings and removing an optional byte-order mark. Keep the original CSV with the export in your team's data store. The report includes store assignments and summary outcomes, so use storage appropriate for your pilot data.

To reproduce a result from the saved plan and CSV, run:

```sh
python -m pricing.pilot_report fixtures/pilot_uk_plan.json fixtures/pilot_uk_outcomes.csv
```

Use your own plan and outcome paths for a live pilot. Compare the fingerprint in the regenerated report with the review copy to confirm that the same CSV text was used.
