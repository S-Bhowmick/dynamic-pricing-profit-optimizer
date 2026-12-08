# Retail pricing case study

A retailer is considering dropping an item’s price from £12.00 to £11.40 to sell more units. The pricing engine estimates that the discount would add £25.98 in weekly revenue and reduce weekly contribution profit by £14.01. The base case instead recommends £13.20, but some tested assumptions erase the projected gain. That gives a pricing manager a candidate to test and a reason to keep the change limited to a pilot.

## Compare the price options

The synthetic UK example starts with 100 units per week, £5.00 variable cost per unit, 20% illustrative VAT, and an assumed price elasticity of −1.5. Prices include VAT. Revenue and contribution calculations exclude it. The retailer requires at least 45% contribution margin and caps single price changes at 10%.

| Price | Expected units per week | Revenue excluding VAT | Contribution after variable costs | Change in contribution |
|---|---:|---:|---:|---:|
| £12.00, current | 100.00 | £1,000.00 | £500.00 | £0.00 |
| £11.40, proposed discount | 108.00 | £1,025.98 | £485.99 | −£14.01 |
| £13.20, highest-contribution eligible price | 86.68 | £953.46 | £520.07 | +£20.07 |
| £14.00, exceeds the price-change cap | 79.36 | £925.82 | £529.04 | +£29.04 |

The discount generates more revenue, but the extra volume comes with variable costs. The engine also excludes the £14.00 option even though it has the highest projected contribution in the table. When the team varies elasticity by up to 0.5 and unit cost by ±10%, the £13.20 option produces changes in contribution from **−£12.81 to +£50.00** versus holding £12.00 under the same assumptions. This range comes from four stress cases, with gains in three. [Open the standalone demo file](demo/index.html)

## Check the forecasting evidence

The forecasting model was tested on **1,600 weekly observations** across four rolling test blocks covering 100 food SKUs in one US store from the M5 competition dataset. Both models were scored on the same observations, with historical prices used as the planned prices. The boosted model was consistently more accurate than the seasonal baseline across these blocks.

| Held-out forecast metric | Seasonal baseline | Gradient boosting |
|---|---:|---:|
| Mean absolute error per SKU-week | 8.70 units | 4.58 units |
| Weighted absolute percentage error | 78.49% | 41.32% |
| Mean forecast bias per SKU-week | +1.68 units | −0.07 units |

The nominal 90% prediction interval covered 89.94% of held-out observations. This measures forecast performance at recorded prices. A separate price-response model found an observational elasticity of −1.97 after accounting for SKU-store and retail-week effects, compared with −1.67 using SKU-store effects alone. The estimates use weeks with positive sales and can be affected by stockouts, promotions, or prices set in anticipation of demand. The UK example uses its own illustrative elasticity and costs. [Modelling methods and reproduction steps](demand-models.md)

## Decide how to roll out

- **Select an affordable batch.** In the synthetic portfolio, a two-change cap and a 97% minimum volume floor yield two changes and an estimated **£22.07** increase in weekly contribution. The app records the review against the exact inputs and exports changed prices after approval. [Portfolio and approval guide](portfolio-pilot.md)
- **Use a holdout and check the guardrails.** In the synthetic eight-store pilot, the measured change against the holdout is **+£77.19 per store-week** in contribution with a 95% interval of **£47.33 to £107.05**. Units fall by **5.50 per store-week**, breaching the default threshold of five. A pricing manager following those guardrails would pause expansion and investigate the volume loss. [Pilot design and outcome inputs](portfolio-pilot.md#design-and-measure-a-pilot)
- **Monitor stores individually.** In the separate synthetic monitoring example, matched weekly contribution rises by **£202.50**, but Leeds breaches all four guardrails and Manchester is excluded for incomplete data. The portfolio average alone would miss both findings. [Monitoring guide](monitoring.md)

The M5 results support historical demand forecasting in the tested sample. The UK figures illustrate how pricing decisions and guardrails work. Any claim about incremental profit in a real business would require actual costs, reliable availability data, and a controlled rollout.
