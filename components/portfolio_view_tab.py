"""UI for the Consolidated Portfolio View tab: allocation, holdings table, AI summary."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from utils.llm_agent import GroqAgentError, generate_portfolio_summary, get_api_key
from utils.portfolio_math import add_allocation_pct, build_current_holdings


def _fmt_usd(x) -> str:
    return "—" if x is None or x != x else f"${x:,.2f}"


def _fmt_pct(x) -> str:
    return "—" if x is None or x != x else f"{x:,.2f}%"


def render() -> None:
    st.header("Consolidated Portfolio View")

    transactions = st.session_state.get("transactions")
    if transactions is None:
        st.info("Please upload a valid transaction CSV in the Data Upload tab first.")
        return

    with st.spinner("Calculating FIFO holdings and fetching current prices..."):
        holdings, errors = build_current_holdings(transactions)

    for err in errors:
        st.error(err)

    if holdings.empty:
        st.warning("No open holdings found — all positions may have been fully sold.")
        return

    holdings = add_allocation_pct(holdings)
    total_value = holdings["Market Value"].sum()

    st.subheader("Portfolio Allocation")
    col_chart, col_metric = st.columns([2, 1])
    with col_chart:
        fig = px.pie(
            holdings,
            names="Ticker",
            values="Market Value",
            hole=0.4,
        )
        fig.update_traces(textinfo="label+percent")
        st.plotly_chart(fig, width="stretch")
    with col_metric:
        st.metric("Total Current Portfolio Value", _fmt_usd(total_value))
        total_pl = holdings["Unrealized P/L ($)"].sum()
        st.metric("Total Unrealized P/L", _fmt_usd(total_pl))

    st.subheader("Holdings Breakdown")
    display = holdings.copy()
    for col in ["Avg Cost Basis", "Current Price", "Market Value", "Unrealized P/L ($)"]:
        display[col] = display[col].map(_fmt_usd)
    for col in ["Unrealized P/L (%)", "Allocation (%)"]:
        display[col] = display[col].map(_fmt_pct)
    display["Quantity"] = holdings["Quantity"].map(lambda x: f"{x:,.4f}".rstrip("0").rstrip("."))
    st.dataframe(display, width="stretch", hide_index=True)

    st.subheader("AI Portfolio Health Summary")
    if not get_api_key():
        st.warning(
            "GROQ_API_KEY is not set, so the AI portfolio summary is unavailable. "
            "Add it to your .env file to enable this feature."
        )
        return

    if st.button("Generate AI Summary", key="gen_portfolio_summary"):
        context_lines = [f"Total Current Portfolio Value: {_fmt_usd(total_value)}"]
        for _, row in holdings.iterrows():
            context_lines.append(
                f"- {row['Ticker']}: allocation {row['Allocation (%)']:.2f}%, "
                f"market value {_fmt_usd(row['Market Value'])}, "
                f"unrealized P/L {_fmt_usd(row['Unrealized P/L ($)'])} "
                f"({row['Unrealized P/L (%)']:.2f}%)"
            )
        portfolio_context = "\n".join(context_lines)

        with st.spinner("Asking Groq for a portfolio health summary..."):
            try:
                summary = generate_portfolio_summary(portfolio_context)
                st.session_state["last_portfolio_summary"] = summary
            except GroqAgentError as exc:
                st.error(str(exc))

    if st.session_state.get("last_portfolio_summary"):
        st.info(st.session_state["last_portfolio_summary"])
