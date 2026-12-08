# Dynamic Pricing & Profit Optimization Engine

[![Python checks](https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer/actions/workflows/ci.yml)

## Try the browser demo

Save the [standalone demo HTML](docs/demo/index.html) and open it in a browser. The file contains the synthetic inputs, interface, and results. It runs offline and needs no Python installation.

1. Start with **Base assumptions** and inspect **£11.40**. Expected weekly revenue rises by **£25.98** while contribution profit falls by **£14.01** versus the current £12.00 price.
2. Select **£13.20**, the engine's recommendation in the base case. Review the range from **−£12.81 to +£50.00** in the stress cases before marking the price for review.
3. Switch to **More price-sensitive shoppers** or **Limited stock** to see how an input assumption changes the decision.

The demo uses three presets and records review choices on the page for the current session. Use the Streamlit quickstart below for custom data, portfolio approvals, and rollout monitoring.

## Business problem

A discount can increase sales volume and revenue while reducing the amount the business earns after variable costs. This project helps retail and e-commerce teams compare weekly price options and see the assumptions and business rules behind each recommendation. The [business case study](docs/case-study.md) follows a proposed discount from scenario analysis through pilot review and rollout monitoring.

## Milestone 1 — Pricing simulator

The simulator compares a product’s current price with supplied candidate prices. It reports expected units, tax-exclusive revenue, contribution profit, and any failed rules. It recommends the highest-profit feasible price when it matches or improves on the current result. A feasible current price wins ties. If no feasible option meets the current result, the recommendation is empty.

### Synthetic UK example

| Customer price | Expected weekly units | Revenue excluding VAT | Contribution profit | Profit change |
|---|---:|---:|---:|---:|
| £12.00 (current) | 100.00 | £1,000.00 | £500.00 | £0.00 |
| £11.40 | 108.00 | £1,025.98 | £485.99 | −£14.01 |
| £13.20 (recommended) | 86.68 | £953.46 | £520.07 | +£20.07 |

The example assumes a 20% VAT rate, £5.00 variable cost per unit, a 45% minimum contribution margin, a 10% maximum price change, and a demand elasticity of −1.5. These inputs are illustrative.

See the [release notes](docs/release-notes.md) for the available workflows and a pilot setup checklist.

## Quickstart

With Git and Python 3.12 installed, clone the project, create a virtual environment and install the dependencies.

```sh
git clone https://github.com/S-Bhowmick/dynamic-pricing-profit-optimizer.git
cd dynamic-pricing-profit-optimizer
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-models.txt -r requirements-dashboard.txt
python -m streamlit run dashboard.py
```

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`.

Open the local URL printed by Streamlit, typically `http://localhost:8501`. The **Price simulator**, **Portfolio**, **Controlled pilot**, and **Monitoring** tabs open with bundled synthetic examples. The **Model evidence** tab shows the [M5 report instructions](docs/demand-models.md) until you generate or upload a report.

See the [dashboard guide](docs/dashboard.md) for market settings, the [portfolio and pilot guide](docs/portfolio-pilot.md) for batch approvals and holdout measurement, and the [monitoring guide](docs/monitoring.md) for observed store performance. For a shared pilot deployment, see the [Docker guide](docs/container.md) and [reviewer access guide](docs/reviewer-access.md).

## Run the checks

From the activated virtual environment, check the installed dependencies, run the test suite, and check that the CLI returns the UK demo recommendation.

```sh
python -m pip check
python -m unittest discover -s tests -v
python -m pricing fixtures/uk_demo.json
```

Repository maintainers can run both the Python and container checks on demand from **Actions → Python checks → Run workflow**.

The CLI example uses the Python standard library. It returns `13.20` as the recommended price in GBP. Copy the example JSON to try another scenario. Use decimal strings for monetary amounts and rates, specify one currency throughout, and set the input tax rate to zero when the entered prices already exclude tax.

## Rebuild the browser demo

Run `python -m demo.build` after editing the UK demo fixture, pricing logic, or HTML template. The generated file is `docs/demo/index.html`. Run `python -m demo.build --check` to verify that the checked-in page matches its sources.

## Method

- Expected units equal current weekly units multiplied by the candidate-to-current price ratio raised to the assumed elasticity.
- Net selling price equals the customer price divided by one plus the tax rate.
- Contribution profit equals expected units multiplied by net selling price less variable cost per unit. Include relevant per-unit variable costs in the supplied cost input.
- Contribution margin is measured against net selling price. The maximum price change is measured relative to the current customer price.
- The engine compares unrounded estimates. The CLI rounds displayed amounts to two decimal places.

## Data and roadmap

The [data pipeline guide](docs/m5-data.md) covers the M5 sales and price panel. The [demand modelling guide](docs/demand-models.md) shows how to reproduce weekly forecast backtests and review observational elasticity estimates.

1. **Pricing simulator.** A reproducible synthetic UK example, rule checks, tests, and a GitHub Actions workflow.
2. **Kaggle M5 data pipeline.** Joins historical sales, calendar events, and weekly selling prices. The CLI reports price coverage and keeps raw downloads out of Git via the default data paths. [Kaggle M5 data](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data)
3. **Demand and elasticity models.** Compares seasonal and gradient-boosted forecasts using rolling validation and reports historical price support and observational elasticity. M5 profit simulations will require illustrative costs because the dataset lacks verified unit costs.
4. **Business dashboard.** Compares price scenarios and sensitivity cases, supports UK and custom market settings, and records session-level reviews.
5. **Pilot and portfolio optimization.** Selects batches under shared constraints, records approval history, exports approved price changes, and measures pilot outcomes against a holdout.
6. **Rollout monitoring.** Compares matched store-weeks and reports guardrail breaches, missing data, and performance trends.

## Repository structure

| Path | Purpose |
|---|---|
| `dashboard.py` | Streamlit price simulator and evidence review |
| `demo/`, `docs/demo/index.html` | Browser demo generator and standalone HTML |
| `pricing/` | Scenario engine, M5 ingestion, demand models, portfolio optimizer, and pilot analysis |
| `docs/case-study.md` | Business decision, forecast evidence, and rollout results |
| `docs/m5-data.md` | Data acquisition, panel structure, and validation |
| `docs/demand-models.md` | Forecast backtesting and elasticity results |
| `docs/portfolio-pilot.md` | Portfolio inputs, approval history, and pilot measurement |
| `docs/monitoring.md` | Rollout outcomes, coverage and guardrails |
| `fixtures/uk_demo.json` | Reproducible synthetic UK pricing inputs |
| `tests/` | Checks for demand response, VAT, pricing rules, and M5 joins |
| `.github/workflows/ci.yml` | Automated tests and demo smoke check |
