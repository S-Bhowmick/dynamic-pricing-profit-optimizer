# Release notes

The Dynamic Pricing & Profit Optimization Engine helps retail teams compare price options by their effects on sales, revenue, and contribution profit. The release includes a browser demo, a Streamlit dashboard, and command-line tools for data ingestion, modelling, and pilot reports.

## What you can try

| Workflow | What to look for |
|---|---|
| [Browser demo](demo/index.html) | Open the standalone HTML file. In the synthetic UK example, a discount to £11.40 adds £25.98 in expected weekly revenue and reduces contribution by £14.01. |
| [Forecast evaluation](demand-models.md) | Compare the seasonal baseline with gradient boosting, inspect results by SKU-store, and trace the report to its input panel and backtest settings. |
| [Portfolio and pilot](portfolio-pilot.md) | Optimise a batch under shared limits, record an approval, size a store pilot, save its criteria, and compare outcomes with a holdout. |
| [Rollout monitoring](monitoring.md) | Review store-level guardrails, compare catalogue prices with an approved batch, and prepare rollback candidates for rows that still match. |

## Set up a pilot workspace

1. [Run the dashboard](../README.md#quickstart) or [build the Docker image](container.md) and try the bundled UK examples.
2. For shared use, [configure reviewer sign-in](reviewer-access.md) and retain the audit database on persistent storage. [Verify and rehearse recovery](audit-backups.md) with a test review before loading retailer data.
3. Use the retailer's actual costs, stock, and catalogue settings. Validate the uploaded portfolio, agree the pilot's contribution and operating criteria, and keep the original plan and outcome files with the review report.

## Evidence and scope

The published M5 benchmark covers 100 food SKU-store series in one US store. It measures forecast accuracy at historical prices. The UK pricing, portfolio, and pilot examples use synthetic data. A live retailer pilot is the next validation milestone for any claim about realised profit. The dashboard exports decisions and rollback candidates for review in the retailer's pricing system.
