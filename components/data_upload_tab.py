"""UI for the Data Upload tab: CSV upload, validation, cleaned preview, and stats."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.data_processing import get_upload_stats, validate_and_clean_csv

SAMPLE_CSV = (
    "ticker,date,transaction_type,quantity,price\n"
    "AAPL,2023-01-10,Buy,10,145.00\n"
    "MSFT,2023-02-15,Buy,5,250.00\n"
    "AAPL,2023-06-20,Sell,3,180.00\n"
    "NVDA,2023-09-01,Buy,4,470.00\n"
)


def render() -> None:
    st.header("Data Upload")
    st.markdown(
        "Upload your stock transaction history as a CSV with the following columns: "
        "`ticker, date, transaction_type, quantity, price`."
    )

    with st.expander("Need an example? See sample CSV format"):
        st.code(SAMPLE_CSV, language="csv")
        st.download_button(
            "Download sample CSV",
            data=SAMPLE_CSV,
            file_name="sample_transactions.csv",
            mime="text/csv",
        )

    uploaded_file = st.file_uploader("Upload transaction history CSV", type=["csv"])

    if uploaded_file is None:
        st.info("Please upload a CSV file to build your portfolio.")
        return

    try:
        raw_df = pd.read_csv(uploaded_file)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not read the uploaded file as CSV: {exc}")
        return

    cleaned_df, errors, warnings = validate_and_clean_csv(raw_df)

    if errors:
        st.error("The uploaded CSV has validation errors and cannot be processed:")
        for err in errors:
            st.error(f"- {err}")
        st.session_state.pop("transactions", None)
        return

    for w in warnings:
        st.warning(w)

    st.session_state["transactions"] = cleaned_df
    st.success("CSV uploaded and validated successfully.")

    stats = get_upload_stats(cleaned_df)
    st.subheader("Upload Summary")
    c1, c2, c3 = st.columns(3)
    c1.metric("Transactions", stats["num_transactions"])
    c2.metric("Unique Tickers", stats["num_unique_tickers"])
    c3.metric(
        "Date Range",
        f"{stats['date_min'].date()} → {stats['date_max'].date()}",
    )
    c4, c5 = st.columns(2)
    c4.metric("Buy Transactions", stats["num_buys"])
    c5.metric("Sell Transactions", stats["num_sells"])

    st.subheader("Cleaned Transaction Data")
    display_df = cleaned_df.copy()
    display_df["date"] = display_df["date"].dt.strftime("%Y-%m-%d")
    st.dataframe(display_df, width="stretch", hide_index=True)
