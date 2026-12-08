"""Streamlit workspace for reviewing weekly pricing scenarios."""

import hashlib
import json
import re
from decimal import Decimal, DecimalException
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from pricing.access_ui import dashboard_access
from pricing.business_ui import pilot_workspace, portfolio_workspace
from pricing.engine import PricingInputs, Scenario, display_amount, evaluate, recommend
from pricing.monitoring_ui import monitoring_workspace, price_check_workspace
from pricing.sensitivity import stress_price

ROOT = Path(__file__).resolve().parent
DEMO = json.loads((ROOT / "fixtures/uk_demo.json").read_text(encoding="utf-8"))
ZERO = Decimal("0")
CURRENCY_SYMBOLS = {"GBP": "£", "USD": "$", "EUR": "€"}
RULES = {
    "minimum_margin": "Below margin floor",
    "maximum_price_change": "Above permitted change",
    "minimum_price": "Below price floor",
    "maximum_price": "Above price ceiling",
    "price_ending": "Price ending not permitted",
}
TEAL = "#176b59"
SLATE = "#779088"
GREY = "#c3cbc5"

st.set_page_config(page_title="Pricing Decision Lab", page_icon="📈", layout="wide")


def money(value: Decimal | float, currency: str) -> str:
    symbol = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    rounded = Decimal(display_amount(Decimal(str(value))))
    sign = "−" if rounded < 0 else ""
    return f"{sign}{symbol}{abs(rounded):,.2f}"


def candidate_chart(table: pd.DataFrame, currency: str):
    bars = alt.Chart(table).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X(
            "Price label:N", sort=None, title="Selling price",
            axis=alt.Axis(labelAngle=0 if len(table) <= 8 else -45),
        ),
        y=alt.Y("Profit change:Q", title=f"Weekly profit change ({currency})"),
        color=alt.Color(
            "Status:N",
            scale=alt.Scale(domain=["Recommended", "Current", "Eligible", "Restricted"],
                            range=[TEAL, SLATE, "#649d8f", GREY]),
            legend=alt.Legend(orient="bottom", title=None),
        ),
        tooltip=[
            alt.Tooltip("Price label:N", title="Selling price"),
            alt.Tooltip("Profit change:Q", format="+,.2f"),
            alt.Tooltip("Status:N"),
            alt.Tooltip("Rules:N"),
        ],
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#779088").encode(y="zero:Q")
    return (bars + zero).properties(height=260).configure_view(stroke=None)


def review(decision_key: str, recommendation: Scenario, currency: str) -> None:
    st.subheader("Review recommendation")
    with st.form(f"review_{decision_key}"):
        decision = st.radio("Decision", ["Accept", "Keep current price", "Decline"], horizontal=True)
        note = st.text_input("Review note", max_chars=300, placeholder="Optional")
        if st.form_submit_button("Save review"):
            st.session_state.review = {
                "key": decision_key, "decision": decision, "note": note,
            }

    saved = st.session_state.get("review")
    if saved and saved["key"] == decision_key:
        st.success(f"Saved for {money(recommendation.price, currency)} · {saved['decision']}")
        if saved["note"]:
            st.text(saved["note"])
    st.caption("Reviews are saved in this session. Your selling prices are updated in your own system.")


def pricing_workspace(can_review: bool) -> None:
    with st.sidebar:
        st.header("Scenario inputs")
        market = st.selectbox("Market preset", ["UK retail demo", "Custom market"])
        if market == "UK retail demo":
            currency = "GBP"
            tax_basis = "Tax-inclusive"
            st.caption("GBP · Tax-inclusive selling prices · Illustrative data")
        else:
            currency = st.selectbox("Currency", ["GBP", "USD", "EUR", "CAD", "AUD", "BDT"])
            tax_basis = st.radio("Price entry", ["Tax-exclusive", "Tax-inclusive"], horizontal=True)
        sample = DEMO["pricing"]
        key = "uk" if market == "UK retail demo" else f"custom_{currency}_{tax_basis}"
        if market == "Custom market":
            st.caption("Starts with illustrative inputs. Enter prices, costs, and tax settings for your business.")
        st.markdown("**Demand & costs**")
        current = st.number_input(
            "Current selling price", min_value=0.01, max_value=1e8, value=float(sample["current_price"]),
            format="%.2f", key=f"{key}_price",
        )
        units = st.number_input(
            "Weekly units at current price", min_value=0.0, max_value=1e9,
            value=float(sample["weekly_units"]), key=f"{key}_units",
        )
        elasticity = st.number_input(
            "Assumed price elasticity", min_value=-10.0, max_value=0.0,
            value=float(sample["elasticity"]), step=0.1, key=f"{key}_elasticity",
            help="A value of −1.5 implies about 1.5% fewer units for a 1% price increase, near the current price.",
        )
        cost_known = st.checkbox("I have a variable cost estimate", value=True, key=f"{key}_cost_known")
        cost = st.number_input(
            "Variable cost per unit", min_value=0.0, max_value=1e8, value=float(sample["unit_cost"]),
            disabled=not cost_known, key=f"{key}_cost", help="Include costs that vary with each sale.",
        )
        tax = st.number_input(
            "VAT or sales tax (%)", min_value=0.0, max_value=100.0,
            value=20.0 if market == "UK retail demo" else 0.0, step=0.5, key=f"{key}_tax",
        )
        candidates = st.text_input(
            "Candidate selling prices", value=", ".join(DEMO["candidate_prices"]), max_chars=600,
            key=f"{key}_candidates", help="Enter up to 30 positive prices separated by commas.",
        )
        with st.expander("Business rules", expanded=True):
            margin = st.number_input(
                "Minimum contribution margin (%)", min_value=0.0, max_value=100.0,
                value=45.0, disabled=not cost_known, step=1.0, key=f"{key}_margin",
            )
            max_change = st.number_input(
                "Maximum price change (%)", min_value=0.0, max_value=100.0,
                value=10.0, step=1.0, key=f"{key}_change",
            )
            floor = st.text_input("Price floor", placeholder="Optional", max_chars=16, key=f"{key}_floor")
            ceiling = st.text_input(
                "Price ceiling", placeholder="Optional", max_chars=16, key=f"{key}_ceiling"
            )
            endings = st.text_input(
                "Allowed price endings", placeholder="e.g. 49, 99", max_chars=80, key=f"{key}_endings"
            )
            inventory = st.text_input(
                "Available units this week", placeholder="Optional", max_chars=16, key=f"{key}_inventory"
            )
        with st.expander("Sensitivity assumptions"):
            elasticity_spread = st.number_input(
                "Elasticity variation (±)", min_value=0.0, max_value=10.0, value=0.5,
                step=0.1, key=f"{key}_espread",
            )
            cost_spread = st.number_input(
                "Variable cost variation (± %)", min_value=0.0, max_value=100.0,
                value=10.0, step=1.0, key=f"{key}_cspread",
            )

    try:
        text_prices = candidates.split(",") if candidates.strip() else []
        if len(text_prices) > 30:
            raise ValueError("Enter at most 30 candidate prices.")
        parsed_endings = [ending.strip() for ending in endings.split(",")] if endings.strip() else []
        if any(not re.fullmatch(r"[0-9]{2}", ending) for ending in parsed_endings):
            raise ValueError("Enter two digits per price ending, separated by commas.")

        tax_rate = Decimal(str(tax)) / 100
        inputs = PricingInputs(
            current_price=Decimal(str(current)), weekly_units=Decimal(str(units)),
            elasticity=Decimal(str(elasticity)), unit_cost=Decimal(str(cost)) if cost_known else ZERO,
            tax_rate=tax_rate if tax_basis == "Tax-inclusive" else ZERO,
            minimum_margin=Decimal(str(margin)) / 100 if cost_known else ZERO,
            maximum_price_change=Decimal(str(max_change)) / 100,
            available_units=Decimal(inventory) if inventory.strip() else None,
            minimum_price=Decimal(floor) if floor.strip() else None,
            maximum_price=Decimal(ceiling) if ceiling.strip() else None,
            price_endings=tuple(int(ending) for ending in parsed_endings),
        )
        scenarios = evaluate(inputs, [Decimal(price) for price in text_prices])
    except (DecimalException, ValueError) as error:
        st.error(str(error) if isinstance(error, ValueError) else "Enter valid prices, limits, and units.")
        return

    baseline = scenarios[0]
    choice = recommend(scenarios) if cost_known else None
    shown = choice or baseline
    metrics = st.columns(4)
    price_label = "Recommended price" if choice else "Current price"
    metrics[0].metric(price_label, money(shown.price, currency), border=True)
    profit = money(shown.contribution_profit, currency) if cost_known else "Unavailable"
    profit_delta = money(shown.contribution_profit - baseline.contribution_profit, currency) if choice else None
    metrics[1].metric("Weekly contribution", profit, profit_delta, border=True)
    units_delta = float(shown.expected_units - baseline.expected_units) if choice else None
    metrics[2].metric("Weekly units", f"{shown.expected_units:,.1f}", units_delta, border=True)
    revenue_delta = money(shown.revenue_ex_tax - baseline.revenue_ex_tax, currency) if choice else None
    metrics[3].metric("Revenue excluding tax", money(shown.revenue_ex_tax, currency), revenue_delta, border=True)

    if not cost_known:
        st.info("Add a variable cost estimate to calculate contribution profit and recommend a price.")
    elif choice is None:
        st.warning("No price satisfies the business rules and matches or improves current contribution.")
    elif choice is baseline:
        st.info("Keep the current price. It gives the highest estimated contribution among eligible options.")

    st.subheader("Compare selling prices")
    sorted_scenarios = sorted(scenarios, key=lambda item: item.price)
    table = pd.DataFrame([{
        "Price label": money(item.price, currency),
        "Price": float(item.price),
        "Customer price": float(display_amount(item.price * (1 + tax_rate))) if tax_basis == "Tax-exclusive" else float(item.price),
        "Expected units": float(display_amount(item.expected_units)),
        "Revenue excluding tax": float(display_amount(item.revenue_ex_tax)),
        "Contribution profit": float(display_amount(item.contribution_profit)),
        "Profit change": float(display_amount(item.contribution_profit - baseline.contribution_profit)),
        "Status": "Restricted" if item.rules_failed else (
            "Current" if item is baseline else "Recommended" if item is choice else "Eligible"
        ),
        "Rules": ", ".join(RULES[rule] for rule in item.rules_failed) or "Pass",
    } for item in sorted_scenarios])

    if cost_known:
        st.altair_chart(candidate_chart(table, currency), width="stretch")
    if not cost_known:
        table = table.drop(columns=["Contribution profit", "Profit change"])
    if tax_basis == "Tax-inclusive":
        table = table.drop(columns=["Customer price"])
    table = table.drop(columns=["Price label"])
    money_columns = [column for column in table.columns if column not in ("Expected units", "Rules", "Status")]
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            **{column: st.column_config.NumberColumn(format="%.2f") for column in money_columns},
            "Rules": st.column_config.TextColumn(width="large"),
            "Expected units": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    st.caption(f"{currency} · {tax_basis} price entry · Contribution uses revenue excluding tax.")
    st.download_button("Download scenarios", table.assign(Currency=currency, **{"Price basis": tax_basis}).to_csv(index=False),
                       file_name="pricing-scenarios.csv", mime="text/csv")

    if not cost_known:
        return

    st.subheader("Sensitivity analysis")
    tested_price = st.selectbox("Price to stress test", [item.price for item in sorted_scenarios],
                                index=sorted_scenarios.index(shown),
                                format_func=lambda price: money(price, currency))
    bounds = stress_price(
        inputs, tested_price, Decimal(str(elasticity_spread)), Decimal(str(cost_spread)) / 100,
    )
    exposure, profitable, feasible = st.columns(3)
    exposure.metric("Weekly profit change range",
                    f"{money(bounds.low_profit_change, currency)} to {money(bounds.high_profit_change, currency)}")
    profitable.metric("Profitable cases", f"{bounds.profitable_cases} / {bounds.total_cases}")
    feasible.metric("Cases passing rules", f"{bounds.feasible_cases} / {bounds.total_cases}")
    if tested_price != baseline.price and bounds.low_profit_change <= ZERO:
        st.warning("The tested price does not improve profit under every stress case.")
    st.caption(f"Stress cases vary elasticity by ±{elasticity_spread:g} and unit cost by ±{cost_spread:g}%. "
               "They give a scenario range. A case counts as profitable when it beats holding the current price.")

    if choice and can_review:
        review_key = hashlib.sha256(repr((
            market, currency, tax_basis, tax_rate, inputs, scenarios, elasticity_spread, cost_spread,
        )).encode()).hexdigest()[:16]
        review(review_key, choice, currency)


def probability(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:.1%}"


def forecast_by_sku(series: list[dict]) -> None:
    rows = []
    for item in series:
        baseline = item["seasonal_baseline"]["mae_units"]
        boosted = item["gradient_boosting"]["mae_units"]
        rows.append({
            "SKU-store": item["series_id"],
            "Weeks tested": item["test_rows"],
            "Baseline MAE": baseline,
            "Boosted MAE": boosted,
            "Change in MAE": boosted - baseline,
            "Boosted bias": item["gradient_boosting"]["bias_units"],
            "Interval coverage": probability(item["interval_coverage"]),
        })
    table = pd.DataFrame(rows).sort_values("Change in MAE", ascending=False, kind="stable")
    higher_error = table["Change in MAE"] > 1e-9
    with st.expander("Forecast accuracy by SKU-store"):
        st.caption(f"Boosting had higher mean absolute error for {higher_error.sum():,} of {len(table):,} series.")
        if st.checkbox("Show only series where boosting had higher error"):
            table = table.loc[higher_error]
        if table.empty:
            st.info("No series had higher mean absolute error under boosting.")
            return
        st.dataframe(
            table, hide_index=True, width="stretch",
            column_config={
                label: st.column_config.NumberColumn(format="%.2f")
                for label in ("Baseline MAE", "Boosted MAE", "Change in MAE", "Boosted bias")
            },
        )
        st.caption("Errors and bias are in units per SKU-week. Positive error changes favour the baseline. "
                   "Check the number of weeks before drawing conclusions about individual series.")


def model_evidence() -> None:
    st.subheader("Model evidence")
    file = st.file_uploader("Upload model report (JSON)", type=["json"])
    default_path = ROOT / "data/processed/model_report.json"
    if file is None and not default_path.is_file():
        st.info("Generate a report with `python -m pricing.demand`, or upload an existing report here.")
        return
    try:
        report = json.loads(file.getvalue() if file else default_path.read_bytes())
        provenance = report.get("provenance")
        if provenance:
            source = {
                "m5": "M5 competition data", "synthetic": "Synthetic data",
            }.get(provenance.get("data_source"), "Unspecified data source")
            st.caption(
                f"{source} · {provenance['sku_store_series']:,} SKU-store series · "
                f"Retail weeks {provenance['first_week']} to {provenance['last_week']}"
            )
            with st.expander("Report provenance"):
                fold_settings = provenance["backtest"]
                st.write(f"Backtest configuration: {fold_settings['folds']} folds, "
                         f"{fold_settings['weeks_per_fold']} weeks per fold.")
                st.caption("Input panel SHA-256")
                st.code(provenance["panel_sha256"], language=None)
                st.json(provenance["versions"], expanded=False)
        else:
            st.caption("This report has no recorded dataset provenance.")
        st.caption("Forecast metrics compare predictions with observed unit sales at recorded prices.")
        forecast = report["forecast"]
        baseline = forecast["seasonal_baseline"]
        boosted = forecast["gradient_boosting"]
        coverage = forecast["observed_interval_coverage"]
        folds = [{
            "Week of": fold["first_test_week"],
            "Seasonal baseline": fold["seasonal_baseline"]["mae_units"],
            "Gradient boosting": fold["gradient_boosting"]["mae_units"],
        } for fold in forecast["folds"]]
        categories = report["elasticity"]
        if not isinstance(categories, dict):
            raise ValueError("Elasticity entries must be keyed by category")
        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("Forecasts tested", f"{forecast['test_rows']:,}")
        col_b.metric("Baseline WAPE", probability(baseline["wape"]))
        col_c.metric("Gradient boosting WAPE", probability(boosted["wape"]))
        col_d.metric("90% interval coverage", probability(coverage))
        if folds:
            st.markdown("**Mean absolute error by test block**")
            st.line_chart(pd.DataFrame(folds).set_index("Week of"), height=235)
        if forecast.get("by_series"):
            forecast_by_sku(forecast["by_series"])
        if not categories:
            st.info("This report has no category elasticity results.")
            return
        st.subheader("Historical price response")
        category = st.selectbox("Product category", sorted(categories))
        evidence = categories[category]
        if evidence["status"] == "observational_estimate":
            low, high = evidence["sku_clustered_95pct_interval"]
            estimates = st.columns(3)
            estimates[0].metric("SKU and week effects", f"{evidence['sku_and_week_fixed_effects']:.2f}")
            estimates[1].metric("SKU effects only", f"{evidence['sku_fixed_effects_only']:.2f}")
            estimates[2].metric("95% interval", f"{low:.2f} to {high:.2f}")
        else:
            st.info("The selected category has insufficient evidence for this model specification.")
        st.caption("These are observational estimates from positive-sales weeks. Promotions, inventory and pricing decisions can influence the estimates.")
        support = evidence["price_support"]
        if support:
            sku = st.selectbox("SKU-store price history", sorted(support))
            levels = support[sku]
            if levels["distinct_prices"]:
                st.write(
                    f"{int(levels['distinct_prices'])} observed prices · "
                    f"{money(levels['minimum_price'], 'USD')} to {money(levels['maximum_price'], 'USD')} · "
                    f"{int(levels['weeks'])} positive-sales weeks"
                )
            else:
                st.write("No observed price support in positive-sales weeks.")
    except (KeyError, ValueError, TypeError, OSError, AttributeError) as error:
        st.error(f"Could not read the model report. Use a JSON report generated by pricing.demand. ({error})")


access = dashboard_access()
st.title("Pricing Decision Lab")
st.write("Compare weekly price changes before committing to them.")
simulator, evidence, portfolio, pilot, monitoring = st.tabs([
    "Price simulator", "Model evidence", "Portfolio", "Controlled pilot", "Monitoring",
])
with simulator:
    pricing_workspace(access.role == "reviewer")
with evidence:
    model_evidence()
with portfolio:
    portfolio_workspace(access)
with pilot:
    pilot_workspace()
with monitoring:
    monitoring_workspace()
    price_check_workspace(access)
