"""FIFO cost-basis accounting, portfolio performance metrics, XIRR, and yfinance price fetching."""

from __future__ import annotations

from collections import deque, namedtuple
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
from scipy.optimize import brentq

Lot = namedtuple("Lot", ["quantity", "price"])


# ---------------------------------------------------------------------------
# FIFO holdings
# ---------------------------------------------------------------------------

def calculate_fifo_holdings(transactions: pd.DataFrame) -> tuple[dict[str, deque], list[str]]:
    """Process transactions in date order per ticker using FIFO lot matching.

    Returns:
        (open_lots, errors) where open_lots maps ticker -> deque[Lot] of remaining
        (unsold) buy lots, and errors describes any sell-exceeds-holdings problems.
    """
    errors: list[str] = []
    open_lots: dict[str, deque] = {}

    for ticker, group in transactions.sort_values("date").groupby("ticker"):
        lots: deque = deque()
        for _, txn in group.iterrows():
            qty = float(txn["quantity"])
            price = float(txn["price"])
            date_str = pd.Timestamp(txn["date"]).strftime("%Y-%m-%d")

            if txn["transaction_type"] == "Buy":
                lots.append(Lot(qty, price))
            else:  # Sell
                remaining_available = sum(lot.quantity for lot in lots)
                if qty > remaining_available + 1e-9:
                    errors.append(
                        f"{ticker}: attempted to sell {qty:g} shares on {date_str}, "
                        f"but only {remaining_available:g} shares were held at that point."
                    )
                    # Consume whatever is available so downstream math stays consistent.
                    qty = remaining_available
                to_sell = qty
                while to_sell > 1e-9 and lots:
                    lot = lots[0]
                    if lot.quantity <= to_sell + 1e-9:
                        to_sell -= lot.quantity
                        lots.popleft()
                    else:
                        lots[0] = Lot(lot.quantity - to_sell, lot.price)
                        to_sell = 0.0

        open_lots[ticker] = lots

    return open_lots, errors


def summarize_open_positions(open_lots: dict[str, deque]) -> pd.DataFrame:
    """Collapse remaining FIFO lots into one row per ticker with quantity and avg cost basis."""
    rows = []
    for ticker, lots in open_lots.items():
        total_qty = sum(lot.quantity for lot in lots)
        if total_qty <= 1e-9:
            continue
        total_cost = sum(lot.quantity * lot.price for lot in lots)
        rows.append(
            {
                "ticker": ticker,
                "quantity": total_qty,
                "avg_cost_basis": total_cost / total_qty,
                "remaining_cost_basis": total_cost,
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# yfinance price fetching (cached)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def fetch_current_prices(tickers: tuple[str, ...]) -> dict[str, float | None]:
    """Fetch the latest available closing price for each ticker. Returns None on failure."""
    prices: dict[str, float | None] = {}
    for ticker in tickers:
        prices[ticker] = _fetch_single_price(ticker)
    return prices


def _fetch_single_price(ticker: str) -> float | None:
    try:
        hist = yf.Ticker(ticker).history(period="5d")
        if hist is None or hist.empty:
            return None
        return float(hist["Close"].dropna().iloc[-1])
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def fetch_price_history(ticker: str, period: str = "5d") -> pd.DataFrame | None:
    """Fetch recent price history for a ticker (used for day-move / AI chat context)."""
    try:
        hist = yf.Ticker(ticker).history(period=period)
        if hist is None or hist.empty:
            return None
        return hist
    except Exception:
        return None


def get_last_price_and_prev_close(ticker: str) -> tuple[float | None, float | None]:
    """Return (latest_close, previous_close) for a ticker, or (None, None) on failure."""
    hist = fetch_price_history(ticker, period="5d")
    if hist is None or len(hist) < 1:
        return None, None
    closes = hist["Close"].dropna()
    if len(closes) == 0:
        return None, None
    last = float(closes.iloc[-1])
    prev = float(closes.iloc[-2]) if len(closes) >= 2 else None
    return last, prev


# ---------------------------------------------------------------------------
# Current holdings table
# ---------------------------------------------------------------------------

def build_current_holdings(transactions: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Build the consolidated current-holdings table with live prices and unrealized P/L."""
    open_lots, errors = calculate_fifo_holdings(transactions)
    positions = summarize_open_positions(open_lots)

    if positions.empty:
        return pd.DataFrame(
            columns=[
                "Ticker",
                "Quantity",
                "Avg Cost Basis",
                "Current Price",
                "Market Value",
                "Unrealized P/L ($)",
                "Unrealized P/L (%)",
            ]
        ), errors

    tickers = tuple(sorted(positions["ticker"].unique()))
    prices = fetch_current_prices(tickers)

    positions["current_price"] = positions["ticker"].map(prices)
    price_fetch_failures = positions.loc[positions["current_price"].isna(), "ticker"].tolist()
    for t in price_fetch_failures:
        errors.append(f"Could not fetch a current price for {t} from yfinance.")

    positions["market_value"] = positions["quantity"] * positions["current_price"]
    positions["unrealized_pl"] = positions["market_value"] - positions["remaining_cost_basis"]
    positions["unrealized_pl_pct"] = np.where(
        positions["remaining_cost_basis"] > 0,
        positions["unrealized_pl"] / positions["remaining_cost_basis"] * 100,
        np.nan,
    )

    result = positions.rename(
        columns={
            "ticker": "Ticker",
            "quantity": "Quantity",
            "avg_cost_basis": "Avg Cost Basis",
            "current_price": "Current Price",
            "market_value": "Market Value",
            "unrealized_pl": "Unrealized P/L ($)",
            "unrealized_pl_pct": "Unrealized P/L (%)",
        }
    )[
        [
            "Ticker",
            "Quantity",
            "Avg Cost Basis",
            "Current Price",
            "Market Value",
            "Unrealized P/L ($)",
            "Unrealized P/L (%)",
        ]
    ].sort_values("Market Value", ascending=False, na_position="last").reset_index(drop=True)

    return result, errors


def add_allocation_pct(holdings: pd.DataFrame) -> pd.DataFrame:
    holdings = holdings.copy()
    total = holdings["Market Value"].sum()
    holdings["Allocation (%)"] = (
        holdings["Market Value"] / total * 100 if total else np.nan
    )
    return holdings


# ---------------------------------------------------------------------------
# Portfolio-level performance metrics
# ---------------------------------------------------------------------------

def total_investment(transactions: pd.DataFrame) -> float:
    buys = transactions[transactions["transaction_type"] == "Buy"]
    return float((buys["quantity"] * buys["price"]).sum())


def total_sells(transactions: pd.DataFrame) -> float:
    sells = transactions[transactions["transaction_type"] == "Sell"]
    return float((sells["quantity"] * sells["price"]).sum())


def compute_performance_summary(transactions: pd.DataFrame, current_value: float) -> dict:
    invested = total_investment(transactions)
    sold = total_sells(transactions)
    total_return = sold + current_value - invested
    total_return_pct = (total_return / invested * 100) if invested else np.nan
    return {
        "total_investment": invested,
        "total_sells": sold,
        "current_value": current_value,
        "total_return": total_return,
        "total_return_pct": total_return_pct,
    }


# ---------------------------------------------------------------------------
# XIRR
# ---------------------------------------------------------------------------

def calculate_xirr(cashflows: list[tuple[datetime, float]]) -> float | None:
    """Compute the XIRR for a list of (date, amount) cashflows.

    Buys/outflows should be negative, sells/inflows and the final valuation positive.
    Returns None if XIRR cannot be computed (e.g. no sign change, no convergence).
    """
    if len(cashflows) < 2:
        return None

    amounts = [amt for _, amt in cashflows]
    if not (any(a > 0 for a in amounts) and any(a < 0 for a in amounts)):
        return None

    dates = [pd.Timestamp(d) for d, _ in cashflows]
    t0 = min(dates)
    years = np.array([(d - t0).days / 365.0 for d in dates])
    amounts_arr = np.array(amounts, dtype=float)

    def npv(rate: float) -> float:
        if rate <= -1:
            return np.inf
        return float(np.sum(amounts_arr / (1.0 + rate) ** years))

    # Search for a bracketing sign change across a wide range of plausible rates.
    candidates = np.concatenate(
        [np.linspace(-0.99, 1, 100), np.linspace(1, 20, 50)]
    )
    prev_rate, prev_val = None, None
    bracket = None
    for rate in candidates:
        val = npv(rate)
        if np.isnan(val) or np.isinf(val):
            prev_rate, prev_val = rate, val
            continue
        if prev_val is not None and not np.isnan(prev_val) and not np.isinf(prev_val):
            if prev_val == 0:
                return float(prev_rate)
            if (prev_val < 0) != (val < 0):
                bracket = (prev_rate, rate)
                break
        prev_rate, prev_val = rate, val

    if bracket is None:
        return None

    try:
        result = brentq(npv, bracket[0], bracket[1], xtol=1e-8, maxiter=200)
        return float(result)
    except Exception:
        return None


def build_xirr_cashflows(
    transactions: pd.DataFrame, current_value: float, as_of: datetime | None = None
) -> list[tuple[datetime, float]]:
    as_of = as_of or datetime.now()
    flows: list[tuple[datetime, float]] = []
    for _, txn in transactions.iterrows():
        amount = txn["quantity"] * txn["price"]
        if txn["transaction_type"] == "Buy":
            flows.append((txn["date"], -amount))
        else:
            flows.append((txn["date"], amount))
    if current_value:
        flows.append((as_of, current_value))
    return flows
