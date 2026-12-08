# Dynamic Pricing & Profit Optimization Engine

[![Python checks](https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer/actions/workflows/ci.yml)

**Would I cut a £12.00 price to £11.40?** In the example I built, the discount sells eight more units a week and brings in **£25.98 more revenue**, yet leaves **£14.01 less contribution profit** after variable costs. That’s the trade-off I wanted this project to make visible.

| Selling price | Expected weekly units | Revenue excluding VAT | Weekly contribution |
|---|---:|---:|---:|
| £12.00, current price | 100.00 | £1,000.00 | £500.00 |
| £11.40, proposed discount | 108.00 | £1,025.98 | £485.99 |
| £13.20, engine recommendation | 86.68 | £953.46 | £520.07 |

The £13.20 recommendation depends on the assumptions. When I vary unit cost and price sensitivity, the projected change in weekly contribution ranges from a **£12.81 loss to a £50.00 gain**. I’d test the price with a holdout before rolling it out. The example uses synthetic UK retail data. [Read the case study](docs/case-study.md)

## Try the decision

Download the [standalone HTML demo](docs/demo/index.html) using GitHub’s **Download raw file** button, then open it in your browser. It runs offline. Start with £11.40, compare it with £13.20, then switch to **More price-sensitive shoppers** to see the recommendation change.

The full dashboard lets you upload a batch of SKU-store prices, set margin and volume limits, and review the proposed changes. An approved batch can be exported for use in a pricing system. After rollout, the dashboard can compare what went live with the approved prices and flag stores where sales, margin, or stock availability fell beyond the pilot’s limits.

## What the M5 backtest showed

I tested one-week-ahead sales forecasts on **1,600 held-out SKU-weeks** across 100 food products at one US store. Gradient boosting brought mean absolute error down from **8.70 to 4.58 units per SKU-week**. The seasonal baseline still had lower error on **9 of the 100** series. The dashboard lets you filter to those products and inspect the difference.

The backtest measures forecasts at recorded prices. The elasticity analysis uses historical price changes, where promotions, stockouts, and pricing decisions can affect the estimate. I used separate assumptions in the UK example. A live retailer pilot is still needed to measure realised profit lift. [Data preparation](docs/m5-data.md) · [Model methods and results](docs/demand-models.md)

## Run it locally

Use Git and Python 3.12.

```sh
git clone https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer.git
cd dynamic-pricing-profit-optimizer
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-models.txt -r requirements-dashboard.txt
python -m streamlit run dashboard.py
```

In Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the environment steps.

Open the address Streamlit prints, usually `http://localhost:8501`. The pricing, portfolio, pilot, and monitoring demos come with the checkout. To see the M5 results in **Model evidence**, [generate or upload a model report](docs/demand-models.md#run-the-report).

### Checks

```sh
python -m pip check
python -m unittest discover -s tests -v
python -m pricing fixtures/uk_demo.json
python -m demo.build --check
```

The CLI demo should recommend `13.20` in GBP. To regenerate the browser demo after changing its inputs or template, run `python -m demo.build`. Maintainers can also run the Python and container jobs from **Actions → Python checks → Run workflow**.

## Project guides

- [Dashboard inputs and pricing rules](docs/dashboard.md)
- [Portfolio approvals and pilot design](docs/portfolio-pilot.md)
- [Rollout monitoring and rollback files](docs/monitoring.md)
- [Docker setup](docs/container.md), [reviewer sign-in](docs/reviewer-access.md), and [audit backups](docs/audit-backups.md)
- [Release notes and pilot setup checklist](docs/release-notes.md)
