"""Personal US Stock Portfolio Analyst Agent — Streamlit entry point."""

from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

from components import ai_chat_tab, data_upload_tab, historical_performance_tab, portfolio_view_tab

load_dotenv()

st.set_page_config(
    page_title="Stock Portfolio Analyst Agent",
    page_icon="📈",
    layout="wide",
)


def init_session_state() -> None:
    st.session_state.setdefault("transactions", None)
    st.session_state.setdefault("chat_messages", [])
    st.session_state.setdefault("last_portfolio_summary", None)


def main() -> None:
    init_session_state()

    st.title("📈 Stock Portfolio Analyst Agent")
    st.caption(
        "Upload your transaction history to see consolidated holdings, performance, "
        "and AI-powered analysis. Educational use only — not financial advice."
    )

    tab_upload, tab_portfolio, tab_history, tab_chat = st.tabs(
        [
            "📤 Data Upload",
            "📊 Consolidated Portfolio View",
            "📈 Historical Performance",
            "🤖 AI Analyst Chat",
        ]
    )

    with tab_upload:
        data_upload_tab.render()

    with tab_portfolio:
        portfolio_view_tab.render()

    with tab_history:
        historical_performance_tab.render()

    with tab_chat:
        ai_chat_tab.render()


if __name__ == "__main__":
    main()
