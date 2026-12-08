# Dynamic Pricing & Profit Optimization Engine

## Business problem

A discount can increase sales volume and revenue while reducing the amount the business earns after variable costs. This project helps retail and e-commerce teams compare weekly price options and see the assumptions and business rules behind each recommendation.

## Milestone 1 — Pricing simulator

The simulator compares a product’s current price with supplied candidate prices. It reports expected units, tax-exclusive revenue, contribution profit, and any failed rules. It recommends the highest-profit feasible price when it matches or improves on the current result. A feasible current price wins ties. If no feasible option meets the current result, the recommendation is empty.

### Synthetic UK example

| Customer price | Expected weekly units | Revenue excluding VAT | Contribution profit | Profit change |
|---|---:|---:|---:|---:|
| £12.00 (current) | 100.00 | £1,000.00 | £500.00 | £0.00 |
| £11.40 | 108.00 | £1,025.98 | £485.99 | −£14.01 |
| £13.20 (recommended) | 86.68 | £953.46 | £520.07 | +£20.07 |

The example assumes a 20% VAT rate, £5.00 variable cost per unit, a 45% minimum contribution margin, a 10% maximum price change, and a demand elasticity of −1.5. These inputs are illustrative.

## Business dashboard

Compare weekly price scenarios, stress-test contribution profit, and review forecast evidence in the Streamlit dashboard.

```sh
python -m pip install -r requirements-dashboard.txt
python -m streamlit run dashboard.py
```

The UK example opens with illustrative inputs. See the [dashboard guide](docs/dashboard.md) for market settings and scenario review, and the [portfolio and pilot guide](docs/portfolio-pilot.md) for batch approvals, exports, and holdout measurement. After rollout, use the [monitoring guide](docs/monitoring.md) to track observed store performance.

## Run locally

Use Python 3.12. The simulator uses the standard library. The full test suite also needs the modelling and dashboard dependencies.

```sh
python -m pricing fixtures/uk_demo.json
python -m pip install -r requirements-models.txt -r requirements-dashboard.txt
python -m unittest discover -s tests -v
```

Copy the example JSON to explore a different scenario. Use decimal strings for prices and rates. This milestone supports GBP, USD, and EUR amounts in pence or cents. For a tax-exclusive price input, set the tax rate to zero. Represent all candidate prices and costs in the same currency.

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
| `pricing/` | Scenario engine, M5 ingestion, demand models, portfolio optimizer, and pilot analysis |
| `docs/m5-data.md` | Data acquisition, panel structure, and validation |
| `docs/demand-models.md` | Forecast backtesting and elasticity results |
| `docs/portfolio-pilot.md` | Portfolio inputs, approval history, and pilot measurement |
| `docs/monitoring.md` | Rollout outcomes, coverage and guardrails |
| `fixtures/uk_demo.json` | Reproducible synthetic UK pricing inputs |
| `tests/` | Checks for demand response, VAT, pricing rules, and M5 joins |
| `.github/workflows/ci.yml` | Automated tests and demo smoke check |
