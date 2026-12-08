"""Streamlit views for portfolio planning, approval history, and pilot analysis."""

import os
import sqlite3
from decimal import Decimal, DecimalException
from pathlib import Path

import pandas as pd
import streamlit as st

from pricing.access import Access, require_reviewer
from pricing.pilot import (
    MAX_STORES, PilotCriteria, design_pilot, evaluate_baseline,
    outcome_template, plan_json, read_plan,
)
from pricing.pilot_power import plan_sample_size
from pricing.pilot_report import build_report, report_json
from pricing.portfolio import CURRENCIES, PortfolioPlan, fingerprint, hundredths, inspect_portfolio, optimise_portfolio
from pricing.reviews import DECISIONS, ReviewStore

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SAMPLE_PORTFOLIO = FIXTURES / "portfolio_uk.csv"


def read_text(upload, sample: Path) -> str:
    return upload.getvalue().decode("utf-8-sig") if upload is not None else sample.read_text(encoding="utf-8")


def portfolio_review(plan: PortfolioPlan, store: ReviewStore, access: Access) -> None:
    st.subheader("Batch review")
    plan_id = fingerprint(plan.snapshot())
    with st.form(f"portfolio_review_{plan_id}"):
        if access.reviewer_id:
            st.caption(f"Reviewer ID · {access.reviewer_id}")
        name = "" if access.reviewer_id else st.text_input("Reviewer", max_chars=80)
        options = DECISIONS if plan.changed else DECISIONS[1:]
        decision = st.radio("Batch decision", options, horizontal=True)
        note = st.text_area("Batch review note", max_chars=500)
        if st.form_submit_button("Save batch decision"):
            try:
                reviewer = require_reviewer(access)
                store.record(plan, decision, reviewer.reviewer_id or name, note)
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.success("Batch decision recorded.")
    history = store.history(plan)
    if history:
        st.dataframe(pd.DataFrame(history), hide_index=True, width="stretch")
    if history and history[0]["decision"] == "Approve" and plan.changed:
        def download_prices() -> str:
            require_reviewer(access)
            return store.approved_csv(plan)

        st.download_button(
            "Download approved price changes", download_prices,
            file_name=f"approved-prices-{plan_id[:12]}.csv", mime="text/csv",
        )
    else:
        st.caption("Approve this batch to enable the price-change export.")


def portfolio_workspace(access: Access) -> None:
    st.subheader("Portfolio pricing")
    st.write("Choose a price for each SKU-store while protecting total volume and limiting changes.")
    upload = st.file_uploader("Portfolio input CSV", type=["csv"])
    st.download_button(
        "Download portfolio template", SAMPLE_PORTFOLIO.read_bytes(),
        file_name="portfolio-template.csv", mime="text/csv",
    )
    if upload is None:
        st.caption("Using the synthetic UK portfolio.")
    store = ReviewStore(Path(os.environ.get(
        "PRICING_REVIEW_DB", str(FIXTURES.parent / "data/processed/portfolio_reviews.sqlite3")
    )))
    try:
        imported = inspect_portfolio(read_text(upload, SAMPLE_PORTFOLIO))
        if upload is not None:
            errors, warnings = imported.errors, imported.warnings
            st.caption(f"Structurally valid rows: {len(imported.products)} · "
                       f"Errors: {len(errors)} · Warnings: {len(warnings)}")
            if errors or warnings:
                st.dataframe(pd.DataFrame([
                    {"Severity": severity, "CSV row": str(issue.line) if issue.line else "File",
                     "Issue": issue.message}
                    for severity, issues in (("Error", errors), ("Warning", warnings))
                    for issue in issues
                ]), hide_index=True, width="stretch")
        if imported.errors:
            raise ValueError("Fix the CSV errors and upload the corrected file before optimising the batch.")
        products = list(imported.products)
        left, right = st.columns(2)
        max_changes = left.number_input(
            "Maximum price changes", min_value=0, max_value=len(products), value=min(2, len(products)),
        )
        retention = right.number_input(
            "Minimum expected volume retained (%)", min_value=0.0, max_value=100.0, value=97.0, step=1.0,
        )
        plan = optimise_portfolio(
            products, max_changes=max_changes, minimum_volume_ratio=Decimal(str(retention)) / 100,
        )
        if plan is None:
            st.warning("No batch satisfies the SKU rules, volume floor, change cap, and contribution requirement.")
        else:
            currency = products[0].currency
            current_volume, current_profit = plan.totals("current")
            new_volume, new_profit = plan.totals("selected")
            volume_share = f"{new_volume / current_volume:.1%}" if current_volume else "Unavailable"
            profit, volume, changes = st.columns(3)
            profit.metric("Weekly contribution", f"{currency} {new_profit:,.2f}",
                          f"{new_profit - current_profit:+,.2f}", border=True)
            volume.metric("Weekly units", f"{new_volume:,.2f}", volume_share, delta_color="off", border=True)
            changes.metric("Price changes", f"{len(plan.changed)} / {max_changes}", border=True)
            st.dataframe(pd.DataFrame([{
                "SKU": item.product.sku, "Store": item.product.store,
                "Price basis": item.product.price_basis,
                "Current price": float(item.current.price), "Selected price": float(item.selected.price),
                "Units": hundredths(item.selected.expected_units) / 100,
                "Contribution change": (
                    hundredths(item.selected.contribution_profit) - hundredths(item.current.contribution_profit)
                ) / 100,
            } for item in plan.decisions]), hide_index=True, width="stretch")
            st.caption("Each SKU's demand estimate uses its own price. Shared rules apply across the portfolio.")
            if access.role == "reviewer":
                portfolio_review(plan, store, access)
            else:
                st.caption("A reviewer can record a decision and export approved changes.")
    except (OSError, ValueError, DecimalException) as error:
        st.error(str(error) if isinstance(error, ValueError) else "Could not read or solve the portfolio.")
    except sqlite3.Error:
        st.error("Could not access the local portfolio review database.")

    if access.role != "reviewer":
        return
    with st.expander("Recent audit history"):
        try:
            records = store.recent()
            if records:
                st.dataframe(pd.DataFrame(records), hide_index=True, width="stretch")
                review_id = st.selectbox("Review record", [record["id"] for record in records])
                def download_snapshot() -> str:
                    require_reviewer(access)
                    return store.snapshot_for_review(review_id)

                st.download_button(
                    "Download reviewed inputs and result", download_snapshot,
                    file_name=f"portfolio-review-{review_id}.json", mime="application/json",
                )
            else:
                st.caption("Saved batch decisions will appear here.")
        except (sqlite3.Error, OSError) as error:
            st.error(f"Could not load audit history. ({type(error).__name__})")


def pilot_sample_size() -> None:
    with st.expander("Plan sample size"):
        st.caption("Estimate the store count for a balanced treatment and holdout pilot.")
        left, middle, right = st.columns(3)
        effect = left.number_input("Minimum worthwhile profit change", min_value=.01, value=50.0,
                                   help="Contribution change per store-week in the pilot currency.")
        spread = middle.number_input("Store-level standard deviation", min_value=.01, value=100.0,
                                     help="Variation across stores in their pre-to-post changes in weekly contribution.")
        available = right.number_input("Available stores", min_value=0, max_value=MAX_STORES, value=8)
        power = left.slider("Target power (%)", min_value=50, max_value=99, value=80)
        alpha = middle.slider("Significance level (%)", min_value=1, max_value=10, value=5)
        attrition = right.slider("Expected store dropout (%)", min_value=0, max_value=50, value=10)
        size = plan_sample_size(effect=effect, store_sd=spread, available_stores=available,
                                target_power=power / 100, alpha=alpha / 100, attrition=attrition / 100)
        left, middle, right = st.columns(3)
        left.metric("Stores to analyse", f"{2 * size.analysed_per_arm:,}" if size.analysed_per_arm else "Over limit")
        middle.metric("Stores to recruit", f"{2 * size.recruit_per_arm:,}" if size.recruit_per_arm else "Over limit")
        right.metric("Power with available stores",
                     f"{size.estimated_power:.1%}" if size.estimated_power is not None else "Unavailable")
        if not size.recruit_per_arm or 2 * size.recruit_per_arm > MAX_STORES:
            st.warning(f"The target design exceeds the planner's {MAX_STORES}-store limit.")
        elif 2 * size.recruit_per_arm > available:
            st.info(f"The design needs {2 * size.recruit_per_arm - available} more stores under these assumptions.")
        st.caption("Totals cover both groups. This estimate assumes independent stores, comparable variance "
                   "across groups, and a two-sided test. The defaults are illustrative.")


def show_baseline_balance(balance: dict, currency: str) -> None:
    labels = {
        "contribution_profit": f"Weekly contribution per store ({currency})",
        "units": "Weekly units per store",
        "in_stock_rate": "In-stock rate",
    }
    table = []
    for metric, values in balance.items():
        treatment, holdout, difference = (
            values["treatment_mean"], values["holdout_mean"], values["difference"],
        )
        if metric == "in_stock_rate":
            treatment, holdout, difference = f"{treatment:.2%}", f"{holdout:.2%}", f"{difference * 100:+.2f} pp"
        else:
            treatment, holdout, difference = f"{treatment:,.2f}", f"{holdout:,.2f}", f"{difference:+,.2f}"
        standardised = values["standardised_difference"]
        table.append({
            "Measure": labels[metric], "Treatment": treatment, "Holdout": holdout,
            "Difference": difference,
            "Standardised difference": f"{standardised:+.2f}" if standardised is not None else "Unavailable",
        })
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    st.caption("Each store has equal weight. The standardised difference divides the gap by the pooled "
               "spread across stores in the two groups. Interpret these comparisons with the store counts.")


def pilot_workspace() -> None:
    st.subheader("Controlled pricing pilot")
    st.write("Assign stores to treatment and holdout groups, then compare changes in weekly outcomes.")
    pilot_sample_size()
    mode = st.radio("Pilot plan", ["Synthetic UK example", "Design a pilot", "Load a saved plan"], horizontal=True)
    try:
        if mode == "Design a pilot":
            stores = st.text_area("Store IDs", placeholder="One store ID per line")
            first, second, third = st.columns(3)
            start = first.date_input("First treatment week", value=None)
            baseline = second.number_input("Baseline weeks", min_value=2, max_value=26, value=4)
            followup = third.number_input("Follow-up weeks", min_value=2, max_value=26, value=4)
            seed = first.number_input("Assignment seed", min_value=0, max_value=10**9, value=24)
            currency = second.selectbox("Pilot currency", CURRENCIES)
            with st.expander("Set outcome criteria", expanded=True):
                profit, units, stock = st.columns(3)
                criteria = PilotCriteria(
                    minimum_profit_gain=profit.number_input(
                        "Minimum profit gain per store-week", min_value=0.0, value=50.0, step=5.0,
                    ),
                    maximum_units_loss=units.number_input(
                        "Maximum units loss per store-week", min_value=0.0, value=5.0, step=1.0,
                    ),
                    maximum_stock_drop_pp=stock.number_input(
                        "Maximum in-stock rate drop (pp)", min_value=0.0, max_value=100.0, value=2.0, step=0.5,
                    ),
                )
            if not stores.strip() or start is None:
                st.caption("Enter six or more store IDs and the first treatment week to generate a pilot plan.")
                return
            plan = design_pilot(
                [store.strip() for store in stores.splitlines() if store.strip()],
                start, baseline, followup, currency, seed, criteria,
            )
        elif mode == "Load a saved plan":
            assignment = st.file_uploader("Saved pilot plan (JSON)", type=["json"])
            if assignment is None:
                return
            plan = read_plan(assignment.getvalue().decode("utf-8-sig"))
        else:
            plan = read_plan((FIXTURES / "pilot_uk_plan.json").read_text(encoding="utf-8"))
            st.caption("The stores, assignments, and outcome values are synthetic.")

        st.dataframe(pd.DataFrame([
            {"Store": store, "Group": group} for store, group in sorted(plan.assignments.items())
        ]), hide_index=True, width="stretch", height=200)
        st.caption(f"First treatment week {plan.start:%d %b %Y} · "
                   f"{plan.baseline_weeks} baseline weeks · {plan.followup_weeks} follow-up weeks")
        one, two = st.columns(2)
        one.download_button("Download pilot plan", plan_json(plan), file_name="pilot-plan.json", mime="application/json")
        two.download_button("Download outcomes template", outcome_template(plan),
                            file_name="pilot-outcomes-template.csv", mime="text/csv")
        if plan.criteria:
            st.caption(
                f"Saved outcome criteria · at least {plan.currency} {plan.criteria.minimum_profit_gain:,.2f} "
                f"more contribution per store-week · at most {plan.criteria.maximum_units_loss:g} fewer units "
                f"per store-week · at most {plan.criteria.maximum_stock_drop_pp:g} pp lower in-stock rate"
            )
        else:
            st.info("This plan has no saved outcome criteria. Results are reported without a threshold assessment.")
        if mode != "Synthetic UK example":
            with st.expander("Check baseline before rollout"):
                st.download_button("Download baseline template", outcome_template(plan, baseline_only=True),
                                   file_name="pilot-baseline-template.csv", mime="text/csv")
                baseline_upload = st.file_uploader("Baseline store-week CSV", type=["csv"])
                if baseline_upload is not None:
                    try:
                        balance = evaluate_baseline(plan, baseline_upload.getvalue().decode("utf-8-sig"))
                        show_baseline_balance(balance, plan.currency)
                    except ValueError as error:
                        st.error(str(error))
        if mode == "Design a pilot":
            st.caption("Download the plan, then load the saved copy when the outcomes are ready.")
            return
        outcomes = st.file_uploader("Completed store-week outcomes CSV", type=["csv"])
        if outcomes is None and mode != "Synthetic UK example":
            return
        record = build_report(plan, read_text(outcomes, FIXTURES / "pilot_uk_outcomes.csv"))
        report = record["analysis"]
        effect = report["incremental"]
        st.subheader("Results against the holdout")
        profit, units, stock = st.columns(3)
        contribution = effect["contribution_profit"]
        profit.metric("Contribution per store-week", f"{plan.currency} {contribution:+,.2f}", border=True)
        units.metric("Units per store-week", f"{effect['units']:+,.2f}", border=True)
        stock.metric("In-stock rate", f"{effect['in_stock_rate'] * 100:+.2f} pp", border=True)
        interval = report["profit_95pct_interval"]
        if interval is not None:
            st.caption(
                f"Contribution 95% interval · {plan.currency} {interval[0]:,.2f} to {interval[1]:,.2f} per store-week"
            )
        else:
            st.caption("The contribution interval is unavailable because changes did not vary within either group.")
        failed = report["criteria_breaches"]
        if failed:
            st.warning(f"Point estimates missed the saved criteria for {', '.join(failed)}.")
        elif failed == []:
            st.info("Point estimates meet the saved contribution, units, and in-stock criteria.")
        with st.expander("Baseline balance"):
            show_baseline_balance(report["baseline_balance"], plan.currency)
        st.caption(f"{report['treatment_stores']} treatment stores · {report['holdout_stores']} holdout stores. "
                   "Each effect compares the groups' average change from the baseline to the follow-up.")
        st.download_button(
            "Download pilot results", report_json(record),
            file_name="pilot-results.json", mime="application/json",
        )
    except (OSError, ValueError, OverflowError) as error:
        st.error(str(error))
