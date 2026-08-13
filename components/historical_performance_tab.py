"""UI for the Historical Performance tab: lifetime metrics, XIRR, transaction table, chart."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from utils.portfolio_math import (
    build_current_holdings,
    build_xirr_cashflows,
    calculate_xirr,
    compute_performance_summary,
)


def _fmt_usd(x) -> str:
    return "—" if x is None or x != x else f"${x:,.2f}"


def _fmt_pct(x) -> str:
    return "—" if x is None or x != x else f"{x:,.2f}%"


def render() -> None:
    st.header("Historical Performance")

    transactions = st.session_state.get("transactions")
    if transactions is None:
        st.info("Please upload a valid transaction CSV in the Data Upload tab first.")
        return

    with st.spinner("Calculating performance metrics..."):
        holdings, errors = build_current_holdings(transactions)
        current_value = float(holdings["Market Value"].sum()) if not holdings.empty else 0.0
        summary = compute_performance_summary(transactions, current_value)
        cashflows = build_xirr_cashflows(transactions, current_value)
        xirr = calculate_xirr(cashflows)

    for err in errors:
        st.error(err)

    st.subheader("Lifetime Metrics")
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Investment", _fmt_usd(summary["total_investment"]))
    c2.metric("Total Sells (Proceeds)", _fmt_usd(summary["total_sells"]))
    c3.metric("Current Portfolio Value", _fmt_usd(summary["current_value"]))

    c4, c5, c6 = st.columns(3)
    c4.metric("Total Return", _fmt_usd(summary["total_return"]))
    c5.metric("Total Return %", _fmt_pct(summary["total_return_pct"]))
    if xirr is not None:
        c6.metric("XIRR (Annualized)", _fmt_pct(xirr * 100))
    else:
        c6.metric("XIRR (Annualized)", "N/A")
        st.caption(
            "XIRR could not be computed for this transaction history "
            "(e.g. all cashflows point the same direction, or no convergence)."
        )

    st.subheader("Transaction History")
    display = transactions.copy()
    display["date"] = display["date"].dt.strftime("%Y-%m-%d")
    display["price"] = display["price"].map(_fmt_usd)
    display["quantity"] = transactions["quantity"].map(lambda x: f"{x:,.4f}".rstrip("0").rstrip("."))
    st.dataframe(
        display.rename(
            columns={
                "ticker": "Ticker",
                "date": "Date",
                "transaction_type": "Type",
                "quantity": "Quantity",
                "price": "Price",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    st.subheader("Cumulative Net Cash Flow")
    cf_df = transactions.copy().sort_values("date")
    cf_df["signed_amount"] = cf_df.apply(
        lambda r: -r["quantity"] * r["price"] if r["transaction_type"] == "Buy" else r["quantity"] * r["price"],
        axis=1,
    )
    cf_df["cumulative_cash_flow"] = cf_df["signed_amount"].cumsum()
    fig = px.line(
        cf_df,
        x="date",
        y="cumulative_cash_flow",
        markers=True,
        labels={"date": "Date", "cumulative_cash_flow": "Cumulative Net Cash Flow ($)"},
    )
    st.plotly_chart(fig, width="stretch")
