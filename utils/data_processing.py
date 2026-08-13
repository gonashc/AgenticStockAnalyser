"""CSV validation, cleaning, and normalization for uploaded transaction history."""

from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = ["ticker", "date", "transaction_type", "quantity", "price"]
VALID_TRANSACTION_TYPES = {"BUY", "SELL"}


def validate_and_clean_csv(
    raw_df: pd.DataFrame,
) -> tuple[pd.DataFrame | None, list[str], list[str]]:
    """Validate an uploaded transaction CSV and return a cleaned dataframe.

    Returns:
        (cleaned_df, errors, warnings). cleaned_df is None if validation fails.
        When errors is non-empty, cleaned_df is always None.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if raw_df is None or raw_df.empty:
        errors.append("The uploaded CSV is empty. Please upload a file with transaction rows.")
        return None, errors, warnings

    df = raw_df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        errors.append(
            "Missing required column(s): "
            + ", ".join(missing)
            + f". Expected headers: {', '.join(REQUIRED_COLUMNS)}"
        )
        return None, errors, warnings

    df = df[REQUIRED_COLUMNS].copy()

    # Drop fully blank rows.
    df = df.dropna(how="all")
    if df.empty:
        errors.append("The uploaded CSV has no transaction rows after removing blank lines.")
        return None, errors, warnings

    df = df.reset_index(drop=True)
    df["row_num"] = df.index + 2  # +2 accounts for header row and 1-based numbering

    # --- Ticker ---
    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    bad_ticker_rows = df.loc[
        df["ticker"].isin(["", "NAN", "NONE"]) | df["ticker"].isna(), "row_num"
    ].tolist()
    if bad_ticker_rows:
        errors.append(f"Missing ticker symbol on row(s): {_fmt_rows(bad_ticker_rows)}")

    # --- Transaction type ---
    df["transaction_type"] = df["transaction_type"].astype(str).str.strip().str.upper()
    bad_type_rows = df.loc[~df["transaction_type"].isin(VALID_TRANSACTION_TYPES), "row_num"].tolist()
    if bad_type_rows:
        errors.append(
            f"transaction_type must be 'Buy' or 'Sell' (case-insensitive) on row(s): "
            f"{_fmt_rows(bad_type_rows)}"
        )
    df["transaction_type"] = df["transaction_type"].str.capitalize()

    # --- Quantity ---
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    bad_qty_rows = df.loc[df["quantity"].isna() | (df["quantity"] <= 0), "row_num"].tolist()
    if bad_qty_rows:
        errors.append(f"quantity must be a positive number on row(s): {_fmt_rows(bad_qty_rows)}")

    # --- Price ---
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    bad_price_rows = df.loc[df["price"].isna() | (df["price"] <= 0), "row_num"].tolist()
    if bad_price_rows:
        errors.append(f"price must be a positive number on row(s): {_fmt_rows(bad_price_rows)}")

    # --- Date ---
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    bad_date_rows = df.loc[df["date"].isna(), "row_num"].tolist()
    if bad_date_rows:
        errors.append(f"date could not be parsed on row(s): {_fmt_rows(bad_date_rows)}")

    if errors:
        return None, errors, warnings

    df = df.drop(columns=["row_num"])

    # --- Duplicate rows ---
    dup_mask = df.duplicated(keep="first")
    n_dupes = int(dup_mask.sum())
    if n_dupes:
        warnings.append(
            f"Removed {n_dupes} exact duplicate transaction row(s) found in the upload."
        )
        df = df.loc[~dup_mask].reset_index(drop=True)

    df = df.sort_values(["date", "ticker"], kind="stable").reset_index(drop=True)
    df["quantity"] = df["quantity"].astype(float)
    df["price"] = df["price"].astype(float)

    return df, errors, warnings


def _fmt_rows(rows: list[int], limit: int = 15) -> str:
    rows = sorted(set(rows))
    if len(rows) <= limit:
        return ", ".join(str(r) for r in rows)
    shown = ", ".join(str(r) for r in rows[:limit])
    return f"{shown}, and {len(rows) - limit} more"


def get_upload_stats(df: pd.DataFrame) -> dict:
    """Compute basic summary stats for the Data Upload tab."""
    return {
        "num_transactions": len(df),
        "num_unique_tickers": df["ticker"].nunique(),
        "date_min": df["date"].min(),
        "date_max": df["date"].max(),
        "num_buys": int((df["transaction_type"] == "Buy").sum()),
        "num_sells": int((df["transaction_type"] == "Sell").sum()),
    }
