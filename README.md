# 📈 Stock Portfolio Analyst Agent

An AI-powered personal US stock portfolio analyst built with **Streamlit**, **yfinance**, and **Groq**.
Upload your transaction history as a CSV and get consolidated holdings, FIFO cost basis, performance
metrics (including XIRR), allocation charts, and an AI analyst you can chat with about your portfolio.

> **Disclaimer:** This application is for **educational and informational purposes only**. It does not
> constitute financial advice, and nothing it produces should be treated as a recommendation to buy,
> sell, or hold any security. Always do your own research or consult a licensed financial advisor.

## Features

- **CSV-only portfolio construction** — no manual stock entry. Your holdings are derived entirely from
  an uploaded transaction history CSV.
- **Robust CSV validation** — required columns, valid Buy/Sell types, positive numeric quantity/price,
  parseable dates, uppercase ticker normalization, and clear Streamlit error messages.
- **FIFO cost-basis accounting** — buy transactions create lots; sells consume the oldest lots first.
- **Live pricing via yfinance** — current price, market value, and unrealized P/L per holding, cached
  with `st.cache_data` to limit API calls.
- **Portfolio visualizations** — allocation pie chart and a holdings breakdown table (Plotly).
- **Historical performance** — total investment, total sell proceeds, current value, total return, and
  portfolio-level **XIRR** computed from the full lifetime cashflow timeline.
- **AI portfolio health summary** — a 2–3 sentence Groq-generated summary of your current holdings,
  including concentration-risk observations.
- **AI Analyst Chat** — ask free-form questions about your portfolio; the assistant is grounded in your
  actual transactions, computed holdings, and performance metrics, and will fetch recent yfinance price
  data when you ask about day-to-day price moves.
- **Graceful degradation** — the app never crashes if a CSV hasn't been uploaded yet, a price fetch
  fails, XIRR can't be computed, or `GROQ_API_KEY` is missing (AI features show a warning instead).

## Folder Structure

```
stock-analyst-agent/
│
├── app.py                          # Streamlit entry point — page config, tabs, session state
│
├── pyproject.toml                  # uv-managed project config and dependencies
├── uv.lock                         # uv lockfile
├── README.md
├── .env.example                    # Template for required environment variables
├── .gitignore
│
├── utils/
│   ├── __init__.py
│   ├── data_processing.py          # CSV validation, cleaning, normalization
│   ├── portfolio_math.py           # FIFO holdings, XIRR, totals, yfinance price fetching
│   └── llm_agent.py                # Groq client wrapper, prompt construction
│
└── components/
    ├── __init__.py
    ├── data_upload_tab.py          # Tab 1: Data Upload
    ├── portfolio_view_tab.py       # Tab 2: Consolidated Portfolio View
    ├── historical_performance_tab.py  # Tab 3: Historical Performance
    └── ai_chat_tab.py              # Tab 4: AI Analyst Chat
```

## CSV Format

Required headers (case-sensitive column names, values are case-insensitive where noted):

| Column            | Description                                    |
|-------------------|-------------------------------------------------|
| `ticker`          | US stock ticker symbol, e.g. `AAPL`, `MSFT`     |
| `date`            | Transaction date (any common date format)       |
| `transaction_type`| `Buy` or `Sell` (case-insensitive)              |
| `quantity`        | Number of shares (positive number)              |
| `price`           | Price per share (positive number)               |

### Sample CSV

```csv
ticker,date,transaction_type,quantity,price
AAPL,2023-01-10,Buy,10,145.00
MSFT,2023-02-15,Buy,5,250.00
AAPL,2023-06-20,Sell,3,180.00
NVDA,2023-09-01,Buy,4,470.00
```

## Setup Instructions (uv only)

This project uses [uv](https://docs.astral.sh/uv/) exclusively for environment and package management.
Do not use `pip`, `venv`, `conda`, or `poetry`.

1. **Install uv** (if you don't already have it):

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. **Clone/enter the project directory** (already scaffolded in this repo):

   ```bash
   cd stock-analyst-agent
   ```

3. **Sync dependencies** (creates `.venv` automatically from `pyproject.toml` / `uv.lock`):

   ```bash
   uv sync
   ```

   If you are setting this project up from scratch, dependencies were added with:

   ```bash
   uv init stock-analyst-agent
   uv add streamlit pandas numpy yfinance plotly groq python-dotenv scipy
   ```

4. **Configure environment variables** — see below.

5. **Run the app**:

   ```bash
   uv run streamlit run app.py
   ```

## Environment Variables

Copy `.env.example` to `.env` and fill in your Groq API key:

```bash
cp .env.example .env
```

```
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.1-8b-instant
```

- `GROQ_API_KEY` — required for AI features (portfolio summary + chat). Get one at
  [console.groq.com](https://console.groq.com/). If missing, the app still runs — AI sections show a
  warning instead of crashing.
- `GROQ_MODEL` — optional, defaults to `llama-3.1-8b-instant`. Any available Groq chat model works.

`utils/llm_agent.py` loads these via `python-dotenv`; the API key is never hardcoded.

## Notes on FIFO Cost Basis

Holdings are computed by replaying every transaction in date order, per ticker:

- Each **Buy** adds a new lot `(quantity, price)`.
- Each **Sell** consumes shares from the **oldest open lot first**, partially consuming a lot if needed.
- A ticker's current quantity and average cost basis are derived from whatever lots remain open after
  all transactions are processed. Average cost basis = remaining cost basis ÷ remaining quantity.
- If a position is fully sold, it does not appear in the current holdings table.
- If a sell quantity exceeds shares available at that point in time, the app surfaces a clear error and
  caps the sell at the available quantity so downstream totals stay consistent.

## Notes on XIRR Calculation

Portfolio-level XIRR is computed from the full lifetime cashflow timeline:

- Every **Buy** is a negative cashflow on its transaction date.
- Every **Sell** is a positive cashflow on its transaction date.
- The **current portfolio value** is appended as a final positive cashflow dated today, representing a
  hypothetical liquidation.

The solver searches for a discount rate that sets the net present value of all cashflows to zero, using
`scipy.optimize.brentq` over a bracketed search range. If cashflows don't have both a negative and a
positive value, or no root can be bracketed (e.g. extremely short history, degenerate cashflows), the
app reports XIRR as "N/A" rather than raising an error.

## Edge Cases Handled

- Empty CSV / missing required columns / invalid dates / invalid transaction types
- Zero or negative quantity/price
- Sell-before-buy and sell-quantity-exceeds-holdings (flagged as errors)
- Fully sold positions excluded from current holdings
- Failed yfinance price fetches (flagged per-ticker, doesn't crash the app)
- Missing `GROQ_API_KEY` (AI sections degrade gracefully with a warning)
- XIRR not computable (reported as "N/A")
- Duplicate transaction rows (de-duplicated with a warning)
- Mixed-case tickers and transaction types (normalized automatically)

## Disclaimer

This application and all AI-generated content within it are provided **for educational and
informational purposes only**. Nothing in this app constitutes financial, investment, tax, or legal
advice. The AI Analyst does not have access to live news or analyst opinions — it only reasons over
your uploaded transactions and data fetched from yfinance. Always consult a qualified professional
before making investment decisions.
