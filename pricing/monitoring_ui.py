"""Streamlit view for observed post-rollout performance."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st

from pricing.access import Access, require_reviewer
from pricing.engine import display_amount
from pricing.monitoring import Comparison, Guardrails, Performance, monitor, read_store_weeks
from pricing.price_checks import applied_template, read_prices, reconcile_prices, rollback_candidates

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures/monitoring_uk.csv"


def date_range(weeks: tuple[date, ...]) -> str:
    return f"{weeks[0]:%d %b %Y} to {weeks[-1]:%d %b %Y}"


def percent(rate: Decimal | None) -> str:
    return "Unavailable" if rate is None else f"{rate:.1%}"


def percentage_points(rate: Decimal | None) -> str | None:
    return None if rate is None else f"{rate * 100:+.1f} pp"


def rows_for(store: str, comparison: Comparison) -> dict:
    baseline, current = comparison.baseline, comparison.current
    return {
        "Store": store,
        "Baseline contribution": float(display_amount(baseline.weekly_contribution)),
        "Current contribution": float(display_amount(current.weekly_contribution)),
        "Contribution change": float(display_amount(current.weekly_contribution - baseline.weekly_contribution)),
        "Baseline units": float(display_amount(baseline.weekly_units)),
        "Current units": float(display_amount(current.weekly_units)),
        "Unit change": percent(comparison.units_change_rate),
        "Margin change": percentage_points(comparison.margin_change) or "Unavailable",
        "In-stock change": percentage_points(current.in_stock - baseline.in_stock),
        "Breached guardrails": ", ".join(comparison.breaches) or "None",
        "Unavailable checks": ", ".join(comparison.unavailable) or "None",
    }


def trends(weekly: dict[date, Performance], currency: str) -> None:
    st.markdown("**Weekly trend for matched stores**")
    labels = (f"Contribution ({currency})", "Units", "Contribution margin (%)", "In-stock rate (%)")
    metric = st.selectbox("Trend metric", labels)
    values = []
    for week, result in weekly.items():
        margin = result.contribution_margin
        metrics = dict(zip(labels, (
            float(result.weekly_contribution), float(result.weekly_units),
            float(margin * 100) if margin is not None else None, float(result.in_stock * 100),
        )))
        values.append({"Week": pd.Timestamp(week), metric: metrics[metric]})
    frame = pd.DataFrame(values).set_index("Week")
    if frame[metric].notna().any():
        st.line_chart(frame, height=225)
    else:
        st.info("This trend is unavailable because the matched cohort has no recorded revenue.")


def monitoring_workspace() -> None:
    st.subheader("Rollout monitoring")
    st.write("Compare observed weekly results before and after a price rollout.")
    file = st.file_uploader("Monitoring store-week CSV", type=["csv"])
    st.download_button("Download monitoring template", SAMPLE.read_bytes(),
                       file_name="monitoring-template.csv", mime="text/csv")
    if file is None:
        st.caption("Using synthetic UK store results.")

    try:
        data = read_store_weeks(file.getvalue().decode("utf-8-sig") if file else SAMPLE.read_text(encoding="utf-8"))
        left, middle, right = st.columns(3)
        currency = left.selectbox("Monitoring currency", sorted({row.currency for row in data}))
        weeks = sorted({row.week for row in data if row.currency == currency}, reverse=True)
        through = middle.selectbox("Last completed week", weeks, format_func=lambda day: day.strftime("%d %b %Y"))
        window = right.number_input("Weeks per period", min_value=1, max_value=26, value=2)
        with st.expander("Monitoring thresholds"):
            a, b = st.columns(2)
            profit_limit = a.number_input(
                f"Maximum weekly contribution loss ({currency})", min_value=0.0, value=0.0, step=10.0,
            )
            units_limit = b.number_input("Maximum units decline (%)", min_value=0.0, max_value=100.0, value=5.0)
            margin_limit = a.number_input(
                "Maximum margin decline (percentage points)", min_value=0.0, max_value=100.0, value=2.0,
            )
            stock_limit = b.number_input(
                "Maximum in-stock decline (percentage points)", min_value=0.0, max_value=100.0, value=2.0,
            )
        report = monitor(data, currency, through, window, Guardrails(
            Decimal(str(profit_limit)), Decimal(str(units_limit)) / 100,
            Decimal(str(margin_limit)) / 100, Decimal(str(stock_limit)) / 100,
        ))
    except (ValueError, OSError, OverflowError) as error:
        st.error(str(error))
        return

    st.caption(
        f"Baseline week starts · {date_range(report.baseline_weeks)}  |  "
        f"Current week starts · {date_range(report.current_weeks)}"
    )
    if report.excluded:
        count = len(report.excluded)
        with st.expander(f"Data coverage · {count} excluded {'store' if count == 1 else 'stores'}", expanded=True):
            st.caption("Comparisons require every week in both periods. Missing rows are shown below.")
            st.dataframe(pd.DataFrame([
                {"Store": store, "Missing weeks": ", ".join(week.isoformat() for week in missing)}
                for store, missing in report.excluded.items()
            ]), hide_index=True, width="stretch")
    cohort = report.cohort
    if cohort is None:
        st.warning("No stores have complete coverage for both periods. Choose different weeks or supply missing rows.")
        return

    cards = st.columns(4)
    cards[0].metric("Weekly contribution", f"{currency} {cohort.current.weekly_contribution:,.2f}",
                    f"{cohort.current.weekly_contribution - cohort.baseline.weekly_contribution:+,.2f}", border=True)
    cards[1].metric("Weekly units", f"{cohort.current.weekly_units:,.1f}",
                    None if cohort.units_change_rate is None else f"{cohort.units_change_rate:+.1%}", border=True)
    cards[2].metric("Contribution margin", percent(cohort.current.contribution_margin),
                    percentage_points(cohort.margin_change), border=True)
    cards[3].metric("In-stock rate", percent(cohort.current.in_stock),
                    percentage_points(cohort.current.in_stock - cohort.baseline.in_stock), border=True)
    st.caption(f"{len(report.per_store)} matched stores. Changes compare observed periods. "
               "Use the Controlled pilot tab to measure effects against a holdout.")
    if cohort.breaches:
        st.warning(f"Matched portfolio breaches: {', '.join(cohort.breaches)}.")
    if cohort.unavailable:
        st.info(f"Matched portfolio checks unavailable: {', '.join(cohort.unavailable)}.")

    st.subheader("Store guardrails")
    at_risk = sum(bool(result.breaches) for result in report.per_store.values())
    if at_risk:
        st.warning(f"{at_risk} of {len(report.per_store)} matched stores breached one or more guardrails.")
    else:
        st.info("No matched stores breached the available guardrail checks.")
    table = pd.DataFrame([rows_for(store, result) for store, result in report.per_store.items()])
    st.dataframe(table, width="stretch", hide_index=True)
    export = pd.concat([
        pd.DataFrame([rows_for("Matched portfolio", cohort)]).assign(Scope="Portfolio"),
        table.assign(Scope="Store"),
    ], ignore_index=True).assign(
        Currency=currency,
        Baseline_from=report.baseline_weeks[0], Baseline_through=report.baseline_weeks[-1],
        Current_from=report.current_weeks[0], Current_through=through,
        Max_weekly_contribution_loss=profit_limit, Max_units_decline_pct=units_limit,
        Max_margin_decline_pp=margin_limit, Max_in_stock_decline_pp=stock_limit,
    )
    st.download_button("Download monitoring report", export.to_csv(index=False),
                       file_name="rollout-monitoring.csv", mime="text/csv")
    trends(report.weekly, currency)


def price_check_workspace(access: Access) -> None:
    with st.expander("Check applied prices"):
        st.write("Compare an approved price export with a snapshot from the same rollout and sales channel.")
        approved_file = st.file_uploader("Approved price changes CSV", type=["csv"])
        if approved_file is None:
            return
        try:
            approved = read_prices(approved_file.getvalue().decode("utf-8-sig"), approved=True)
        except ValueError as error:
            st.error(f"Approved file: {error}")
            return
        st.download_button(
            "Download applied price template", applied_template(approved),
            file_name="applied-prices-template.csv", mime="text/csv",
        )
        applied_file = st.file_uploader("Applied prices CSV", type=["csv"])
        if applied_file is None:
            return
        try:
            applied = read_prices(applied_file.getvalue().decode("utf-8-sig"), approved=False)
        except ValueError as error:
            st.error(f"Applied file: {error}")
            return
        table = pd.DataFrame(reconcile_prices(approved, applied))
        matches = int(table["status"].eq("Matched").sum())
        outside = int(table["status"].eq("Outside batch").sum())
        discrepancy = len(approved) - matches
        left, middle, right = st.columns(3)
        left.metric("Matched approved prices", f"{matches} / {len(approved)}")
        middle.metric("Approved prices to check", discrepancy)
        right.metric("Applied rows outside batch", outside)
        if discrepancy:
            st.warning("Check missing prices, amount differences, and price settings before interpreting the rollout.")
        st.dataframe(table, hide_index=True, width="stretch", column_order=(
            "sku", "store", "status", "approved_price", "applied_price", "detail",
            "approved_currency", "applied_currency", "approved_price_basis", "applied_price_basis",
            "approved_tax_rate", "applied_tax_rate",
        ))
        st.download_button(
            "Download price reconciliation", table.to_csv(index=False),
            file_name="price-reconciliation.csv", mime="text/csv",
        )

        if access.role == "reviewer":
            st.markdown("**Rollback candidates**")
            candidates = rollback_candidates(approved, applied)
            if not candidates:
                st.caption("The supplied catalogue has no exact matches eligible for rollback.")
                return
            rollback = pd.DataFrame(candidates)
            st.dataframe(rollback, hide_index=True, width="stretch")
            st.caption("Check the expected current price and price settings against a fresh catalogue before applying the previous price.")

            def download_rollback() -> str:
                require_reviewer(access)
                return rollback.to_csv(index=False)

            st.download_button(
                "Download rollback candidates", download_rollback,
                file_name="rollback-candidates.csv", mime="text/csv",
            )
