"""UI for the AI Analyst Chat tab: interactive chat grounded in portfolio data."""

from __future__ import annotations

import streamlit as st

from utils.llm_agent import GroqAgentError, generate_chat_response, get_api_key
from utils.portfolio_math import (
    add_allocation_pct,
    build_current_holdings,
    build_xirr_cashflows,
    calculate_xirr,
    compute_performance_summary,
    get_last_price_and_prev_close,
)

MOVE_KEYWORDS = (
    "today",
    "down",
    "up",
    "move",
    "moving",
    "drop",
    "fell",
    "fall",
    "rally",
    "surge",
    "spike",
    "why is",
    "why did",
    "gain today",
    "lose today",
)


def _fmt_usd(x) -> str:
    return "—" if x is None or x != x else f"${x:,.2f}"


def _fmt_pct(x) -> str:
    return "—" if x is None or x != x else f"{x:,.2f}%"


def _build_portfolio_context(transactions) -> tuple[str, list[str]]:
    holdings, errors = build_current_holdings(transactions)
    current_value = float(holdings["Market Value"].sum()) if not holdings.empty else 0.0
    summary = compute_performance_summary(transactions, current_value)
    xirr = calculate_xirr(build_xirr_cashflows(transactions, current_value))

    lines = [
        "PERFORMANCE METRICS:",
        f"- Total Investment: {_fmt_usd(summary['total_investment'])}",
        f"- Total Sells (proceeds): {_fmt_usd(summary['total_sells'])}",
        f"- Current Portfolio Value: {_fmt_usd(summary['current_value'])}",
        f"- Total Return: {_fmt_usd(summary['total_return'])} ({_fmt_pct(summary['total_return_pct'])})",
        f"- XIRR: {_fmt_pct(xirr * 100) if xirr is not None else 'Not computable'}",
        "",
    ]

    if holdings.empty:
        lines.append("CURRENT HOLDINGS: none (all positions fully sold, or no data).")
    else:
        holdings = add_allocation_pct(holdings)
        lines.append("CURRENT HOLDINGS:")
        for _, row in holdings.iterrows():
            lines.append(
                f"- {row['Ticker']}: qty {row['Quantity']:.4g}, "
                f"avg cost basis {_fmt_usd(row['Avg Cost Basis'])}, "
                f"current price {_fmt_usd(row['Current Price'])}, "
                f"market value {_fmt_usd(row['Market Value'])}, "
                f"allocation {_fmt_pct(row['Allocation (%)'])}, "
                f"unrealized P/L {_fmt_usd(row['Unrealized P/L ($)'])} "
                f"({_fmt_pct(row['Unrealized P/L (%)'])})"
            )

    lines.append("")
    lines.append(f"TRANSACTION HISTORY ({len(transactions)} rows):")
    for _, txn in transactions.sort_values("date").iterrows():
        lines.append(
            f"- {txn['date'].date()} {txn['transaction_type']} {txn['ticker']} "
            f"{txn['quantity']:.4g} @ {_fmt_usd(txn['price'])}"
        )

    return "\n".join(lines), errors


def _maybe_fetch_market_move_context(user_message: str, holdings_tickers: list[str]) -> str:
    text = user_message.lower()
    if not any(kw in text for kw in MOVE_KEYWORDS):
        return ""
    if not holdings_tickers:
        return ""

    lines = ["Latest close vs. previous close for current holdings:"]
    for ticker in holdings_tickers:
        last, prev = get_last_price_and_prev_close(ticker)
        if last is None or prev is None:
            lines.append(f"- {ticker}: price movement data unavailable from yfinance.")
            continue
        change = last - prev
        change_pct = (change / prev * 100) if prev else float("nan")
        lines.append(
            f"- {ticker}: previous close {_fmt_usd(prev)} → latest close {_fmt_usd(last)} "
            f"({change:+.2f}, {change_pct:+.2f}%)"
        )
    return "\n".join(lines)


def render() -> None:
    st.header("AI Analyst Chat")

    transactions = st.session_state.get("transactions")
    if transactions is None:
        st.info("Please upload a valid transaction CSV in the Data Upload tab first.")
        return

    if not get_api_key():
        st.warning(
            "GROQ_API_KEY is not set, so the AI chat is unavailable. "
            "Add it to your .env file to enable this feature."
        )
        return

    st.caption(
        "Ask about your holdings, performance, or concentration risk. "
        "Responses are informational only and not financial advice."
    )

    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = []

    for msg in st.session_state["chat_messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_message = st.chat_input("Ask about your portfolio...")
    if not user_message:
        return

    st.session_state["chat_messages"].append({"role": "user", "content": user_message})
    with st.chat_message("user"):
        st.markdown(user_message)

    portfolio_context, errors = _build_portfolio_context(transactions)
    for err in errors:
        st.error(err)

    holdings, _ = build_current_holdings(transactions)
    holdings_tickers = holdings["Ticker"].tolist() if not holdings.empty else []
    market_context = _maybe_fetch_market_move_context(user_message, holdings_tickers)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                reply = generate_chat_response(
                    st.session_state["chat_messages"], portfolio_context, market_context
                )
            except GroqAgentError as exc:
                reply = f"⚠️ {exc}"
        st.markdown(reply)

    st.session_state["chat_messages"].append({"role": "assistant", "content": reply})
