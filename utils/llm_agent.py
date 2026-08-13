"""Reusable Groq LLM client wrapper: prompt construction, summaries, and chat."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

DEFAULT_MODEL = "llama-3.1-8b-instant"

DISCLAIMER = (
    "This analysis is for informational and educational purposes only and is not "
    "financial advice. It is not a recommendation to buy or sell any security."
)

SYSTEM_PROMPT = (
    "You are a careful, data-grounded US stock portfolio analyst assistant. "
    "You are given a user's actual transaction history, computed current holdings, "
    "and computed performance metrics. Rules you must always follow:\n"
    "1. Base every claim ONLY on the data provided in the context or explicitly fetched "
    "from yfinance in this conversation. Never invent news, events, or reasons for price "
    "moves that are not backed by the supplied data.\n"
    "2. If asked why a stock or portfolio moved and no price-move data is provided, say you "
    "don't have enough information rather than guessing at a cause.\n"
    "3. Never give explicit buy/sell/hold recommendations. You may describe general risk "
    "observations (e.g. concentration risk) framed neutrally.\n"
    "4. Be concise and practical — prefer short paragraphs or bullet points.\n"
    "5. Always make clear your output is informational, not financial advice.\n"
)


class GroqAgentError(Exception):
    pass


def get_api_key() -> str | None:
    return os.environ.get("GROQ_API_KEY") or None


def get_model_name() -> str:
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL)


def _get_client() -> Groq:
    api_key = get_api_key()
    if not api_key:
        raise GroqAgentError(
            "GROQ_API_KEY is not set. Add it to your .env file or environment "
            "variables to enable AI features."
        )
    return Groq(api_key=api_key)


def _chat_completion(messages: list[dict], temperature: float = 0.3, max_tokens: int = 700) -> str:
    client = _get_client()
    try:
        completion = client.chat.completions.create(
            model=get_model_name(),
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:  # noqa: BLE001 - surface any provider/network error uniformly
        raise GroqAgentError(f"Groq API call failed: {exc}") from exc

    if not completion.choices:
        raise GroqAgentError("Groq returned an empty response.")

    content = (completion.choices[0].message.content or "").strip()
    if not content:
        raise GroqAgentError("Groq returned an empty response.")

    return content


def generate_portfolio_summary(portfolio_context: str) -> str:
    """Generate a 2-3 sentence AI summary of current portfolio health."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Using ONLY the portfolio data below, write a 2-3 sentence summary of the "
                "portfolio's current health. Mention concentration risk if one or a few "
                "stocks dominate the allocation, and reference the overall unrealized "
                "gain/loss picture and total current value.\n\n"
                f"PORTFOLIO DATA:\n{portfolio_context}"
            ),
        },
    ]
    return _chat_completion(messages, temperature=0.3, max_tokens=300)


def generate_chat_response(
    chat_history: list[dict], portfolio_context: str, extra_market_context: str = ""
) -> str:
    """Generate a chat response grounded in portfolio context and optional market data."""
    context_block = f"PORTFOLIO DATA:\n{portfolio_context}"
    if extra_market_context:
        context_block += f"\n\nRECENT MARKET DATA (fetched via yfinance):\n{extra_market_context}"

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": context_block},
    ]
    messages.extend(chat_history)

    return _chat_completion(messages, temperature=0.4, max_tokens=700)
