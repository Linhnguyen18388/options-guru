"""
Tool implementations for Options Guru — the options analysis assistant.

Each function is callable by Claude via tool use. The TOOL_SCHEMAS list at the
bottom defines the JSON schemas Claude needs to call them.

Data sources:
  - [OPTIONS API]     options chains, Greeks, IV — configure in .env (coming soon)
  - yfinance          stock quotes, earnings dates, analyst ratings, news
  - Polygon.io        news feed, ticker details (optional, needs API key)
  - Brave Search      web search for market news and analysis
  - CNN Fear & Greed  market sentiment index (free, no key)
  - FRED API          macro indicators (free, optional key)

Pending:
  - Options data source: set OPTIONS_PROVIDER in .env once API is configured
"""

import csv
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "")
BRAVE_API_KEY = os.getenv("BRAVE_API_KEY", "")
MASSIVE_API_KEY = os.getenv("MASSIVE_API_KEY", "")
FRED_API_KEY = os.getenv("FRED_API_KEY", "")
OPTIONS_PROVIDER = os.getenv("OPTIONS_PROVIDER", "")  # e.g. "tradier", "tastytrade"

MASSIVE_BASE = "https://api.massive.com"
FRED_BASE = "https://api.stlouisfed.org/fred"

DATA_DIR = Path(__file__).parent.parent / "data"
IV_HISTORY_DIR = DATA_DIR / "iv_history"
IV_HISTORY_DIR.mkdir(parents=True, exist_ok=True)


# ── IV rank (computed from stored history) ────────────────────────────────

def _load_iv_history(ticker: str) -> list[float]:
    path = IV_HISTORY_DIR / f"{ticker.upper()}.csv"
    if not path.exists():
        return []
    values = []
    with open(path) as f:
        for row in csv.DictReader(f):
            try:
                values.append(float(row["iv"]))
            except (KeyError, ValueError):
                pass
    return values


def _save_iv_entry(ticker: str, iv: float):
    path = IV_HISTORY_DIR / f"{ticker.upper()}.csv"
    write_header = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(["date", "iv"])
        w.writerow([date.today().isoformat(), round(iv, 4)])


def tool_get_iv_rank(ticker: str) -> dict:
    """Compute IV rank from stored history. Logs current IV if available from options chain."""
    history = _load_iv_history(ticker.upper())
    if not history:
        return {
            "ticker": ticker.upper(),
            "rank": None,
            "current_iv": None,
            "note": "No IV history yet. IV rank will build up as you scan options over time.",
        }
    low, high = min(history), max(history)
    current = history[-1]
    rank = round((current - low) / (high - low) * 100, 1) if high != low else 50.0
    days = len(history)

    if rank >= 80:
        signal = "Very rich premium — excellent time to sell options."
    elif rank >= 60:
        signal = "Premium is high — good time to sell."
    elif rank >= 40:
        signal = "Neutral — selling is fine."
    elif rank >= 20:
        signal = "Low premium — thin income. Consider waiting."
    else:
        signal = "Very low IV — avoid selling premium right now."

    return {
        "ticker": ticker.upper(),
        "rank": rank,
        "current_iv": current,
        "iv_low_52w": low,
        "iv_high_52w": high,
        "history_days": days,
        "signal": signal,
    }


# ── Options scanning stubs — wire in new API here ─────────────────────────
# These return a clear "not yet configured" message until the options data
# source is set up. Replace the body of each function with real API calls
# once OPTIONS_PROVIDER and its credentials are added to .env.

_OPTIONS_NOT_CONFIGURED = (
    "Options scanning is not yet configured. "
    "Set OPTIONS_PROVIDER and the matching API key in .env to enable this."
)


def tool_scan_csp(ticker: str, max_capital: float = None) -> dict:
    """Scan cash-secured put opportunities."""
    if not OPTIONS_PROVIDER:
        return {"ticker": ticker, "candidates": [], "note": _OPTIONS_NOT_CONFIGURED}
    # TODO: implement with OPTIONS_PROVIDER
    return {"ticker": ticker, "candidates": [], "note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


def tool_scan_covered_calls(ticker: str) -> dict:
    """Scan covered call opportunities."""
    if not OPTIONS_PROVIDER:
        return {"ticker": ticker, "candidates": [], "note": _OPTIONS_NOT_CONFIGURED}
    return {"ticker": ticker, "candidates": [], "note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


def tool_scan_iron_condors(ticker: str) -> dict:
    """Scan iron condor opportunities."""
    if not OPTIONS_PROVIDER:
        return {"ticker": ticker, "candidates": [], "note": _OPTIONS_NOT_CONFIGURED}
    return {"ticker": ticker, "candidates": [], "note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


def tool_scan_strangles(ticker: str) -> dict:
    """Scan short strangle opportunities."""
    if not OPTIONS_PROVIDER:
        return {"ticker": ticker, "candidates": [], "note": _OPTIONS_NOT_CONFIGURED}
    return {"ticker": ticker, "candidates": [], "note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


def tool_scan_spreads(ticker: str, bias: str = "bullish") -> dict:
    """Scan bull call or bear put spreads."""
    if not OPTIONS_PROVIDER:
        return {"ticker": ticker, "candidates": [], "note": _OPTIONS_NOT_CONFIGURED}
    return {"ticker": ticker, "candidates": [], "note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


def tool_morning_scan(watchlist: str = "") -> dict:
    """Run a morning scan across a watchlist of tickers."""
    if not OPTIONS_PROVIDER:
        return {
            "note": _OPTIONS_NOT_CONFIGURED,
            "tip": "Once configured, provide a comma-separated watchlist: 'AAPL,TSLA,NVDA'",
        }
    return {"note": f"Provider '{OPTIONS_PROVIDER}' not yet implemented."}


# ── Market data tools (yfinance) ─────────────────────────────────────────

def tool_get_stock_quote(ticker: str) -> dict:
    """Get current stock price, daily change, volume, 52-week range."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker.upper())
        fi = t.fast_info
        info = t.info
        return {
            "ticker": ticker.upper(),
            "price": fi.last_price,
            "prev_close": fi.previous_close,
            "day_change": round(fi.last_price - fi.previous_close, 2),
            "day_change_pct": round((fi.last_price - fi.previous_close) / fi.previous_close * 100, 2),
            "day_high": fi.day_high,
            "day_low": fi.day_low,
            "volume": fi.three_month_average_volume,
            "market_cap": fi.market_cap,
            "week_52_high": fi.fifty_two_week_high,
            "week_52_low": fi.fifty_two_week_low,
            "sector": info.get("sector"),
            "analyst_target": info.get("targetMeanPrice"),
            "pe_ratio": info.get("trailingPE"),
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def tool_get_earnings_date(ticker: str) -> dict:
    """Get next earnings date and recent EPS history."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker.upper())
        cal = t.calendar
        earnings_dates = []
        if cal is not None and not cal.empty:
            if "Earnings Date" in cal.index:
                dates = cal.loc["Earnings Date"]
                earnings_dates = [str(d) for d in (dates if hasattr(dates, '__iter__') else [dates])]
        earnings_hist = t.earnings_history
        recent_eps = []
        if earnings_hist is not None and not earnings_hist.empty:
            for _, row in earnings_hist.tail(4).iterrows():
                recent_eps.append({
                    "date": str(row.name) if hasattr(row, 'name') else "",
                    "eps_estimate": row.get("epsEstimate"),
                    "eps_actual": row.get("epsActual"),
                    "surprise_pct": row.get("surprisePercent"),
                })
        return {
            "ticker": ticker.upper(),
            "next_earnings_dates": earnings_dates,
            "recent_eps": recent_eps,
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def tool_get_stock_news(ticker: str, limit: int = 5) -> dict:
    """Get recent news headlines for a stock."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker.upper())
        news = t.news or []
        items = []
        for item in news[:limit]:
            items.append({
                "title": item.get("title", ""),
                "publisher": item.get("publisher", ""),
                "link": item.get("link", ""),
                "published": datetime.fromtimestamp(
                    item.get("providerPublishTime", 0)
                ).strftime("%Y-%m-%d %H:%M") if item.get("providerPublishTime") else "",
            })
        return {"ticker": ticker.upper(), "news": items}
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def tool_get_market_overview() -> dict:
    """Get market overview: SPY, QQQ, IWM, VIX, and Fear & Greed index."""
    import requests

    result = {}

    try:
        import yfinance as yf
        symbols = {"SPY": "S&P 500 ETF", "QQQ": "Nasdaq ETF", "IWM": "Russell 2000 ETF", "^VIX": "VIX"}
        for sym, name in symbols.items():
            try:
                t = yf.Ticker(sym)
                fi = t.fast_info
                result[sym.replace("^", "")] = {
                    "name": name,
                    "price": fi.last_price,
                    "change_pct": round(
                        (fi.last_price - fi.previous_close) / fi.previous_close * 100, 2
                    ),
                }
            except Exception:
                pass
    except Exception:
        pass

    try:
        resp = requests.get(
            "https://production.dataviz.cnn.io/index/fearandgreed/graphdata",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=8,
        )
        if resp.status_code == 200:
            data = resp.json()
            fg = data.get("fear_and_greed", {})
            result["fear_and_greed"] = {
                "score": fg.get("score"),
                "rating": fg.get("rating"),
                "prev_close": fg.get("previous_close"),
                "prev_1_week": fg.get("previous_1_week"),
                "prev_1_month": fg.get("previous_1_month"),
            }
    except Exception:
        pass

    return result


def tool_get_macro_data() -> dict:
    """Fetch key U.S. macro indicators from FRED."""
    import requests

    if not FRED_API_KEY or FRED_API_KEY == "your_fred_key_here":
        return {"error": "FRED_API_KEY not set in .env — get a free key at fred.stlouisfed.org"}

    def _fetch(series_id, limit=2):
        resp = requests.get(
            f"{FRED_BASE}/series/observations",
            params={
                "series_id": series_id,
                "api_key": FRED_API_KEY,
                "file_type": "json",
                "sort_order": "desc",
                "limit": limit,
            },
            timeout=8,
        )
        resp.raise_for_status()
        return [o for o in resp.json().get("observations", []) if o.get("value") != "."]

    result = {}

    simple_series = {
        "FEDFUNDS": "Fed Funds Rate (%)",
        "T10Y2Y":   "10Y-2Y Yield Spread — positive = normal curve, negative = inverted (recession signal)",
        "T10YIE":   "10Y Breakeven Inflation (%)",
        "UNRATE":   "Unemployment Rate (%)",
        "UMCSENT":  "U. Michigan Consumer Sentiment (index)",
    }
    for series_id, label in simple_series.items():
        try:
            obs = _fetch(series_id, limit=2)
            if not obs:
                continue
            latest = float(obs[0]["value"])
            prior = float(obs[1]["value"]) if len(obs) > 1 else None
            result[series_id] = {
                "label": label,
                "value": latest,
                "date": obs[0]["date"],
                "change_from_prior": round(latest - prior, 3) if prior is not None else None,
            }
        except Exception:
            continue

    try:
        obs = _fetch("CPIAUCSL", limit=14)
        if len(obs) >= 13:
            latest_cpi = float(obs[0]["value"])
            year_ago_cpi = float(obs[12]["value"])
            yoy = round((latest_cpi - year_ago_cpi) / year_ago_cpi * 100, 2)
            result["CPIAUCSL"] = {
                "label": "CPI YoY inflation (%)",
                "value": yoy,
                "date": obs[0]["date"],
                "change_from_prior": None,
            }
    except Exception:
        pass

    return result


def tool_web_search(query: str) -> dict:
    """Search the web for market news, analysis, or trading information via Brave Search."""
    if not BRAVE_API_KEY or BRAVE_API_KEY in ("your_brave_key_here", ""):
        return {
            "note": "BRAVE_API_KEY not set — add it to .env for web search.",
            "results": [],
        }
    try:
        import requests
        resp = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "X-Subscription-Token": BRAVE_API_KEY,
            },
            params={"q": query, "count": 6, "search_lang": "en", "freshness": "pw"},
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
        results = []
        for r in data.get("web", {}).get("results", []):
            results.append({
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "description": r.get("description", "")[:400],
                "age": r.get("age", ""),
            })
        return {"query": query, "results": results}
    except Exception as e:
        return {"query": query, "error": str(e), "results": []}


def tool_get_options_chain(
    ticker: str,
    expiry: str = None,
    contract_type: str = None,
    strike_min: float = None,
    strike_max: float = None,
    limit: int = 50,
) -> dict:
    """
    Get a live options chain snapshot from Massive API.
    Returns greeks (delta, gamma, theta, vega), IV, OI, bid/ask, and break-even.
    Note: live bid/ask requires a paid Massive plan — current plan returns greeks + OI only,
    prices fall back to last trade / day close proxy.
    """
    if not MASSIVE_API_KEY:
        return {"note": "MASSIVE_API_KEY not set in .env"}
    try:
        import requests
        params = {"apiKey": MASSIVE_API_KEY, "limit": limit}
        if expiry:
            params["expiration_date"] = expiry
        if contract_type:
            params["contract_type"] = contract_type.lower()
        if strike_min is not None:
            params["strike_price.gte"] = strike_min
        if strike_max is not None:
            params["strike_price.lte"] = strike_max

        resp = requests.get(
            f"{MASSIVE_BASE}/v3/snapshot/options/{ticker.upper()}",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        contracts = []
        quote_data_available = False
        for r in data.get("results", []):
            details = r.get("details", {})
            greeks = r.get("greeks", {})
            quote = r.get("last_quote", {}) or {}
            trade = r.get("last_trade", {}) or {}
            day = r.get("day", {}) or {}

            bid = quote.get("bid")
            ask = quote.get("ask")
            mid = quote.get("midpoint")

            if bid is None and ask is None:
                last_trade_px = trade.get("price")
                day_close = day.get("close")
                day_vwap = day.get("vwap")
                proxy = last_trade_px or day_close or day_vwap
                if proxy:
                    mid = proxy
                    bid = round(proxy * 0.95, 2)
                    ask = round(proxy * 1.05, 2)
                price_source = "last_trade" if last_trade_px else ("day_close" if day_close else "day_vwap")
            else:
                quote_data_available = True
                price_source = "live_quote"

            iv = r.get("implied_volatility")

            # Log IV to history for ATM contracts (delta near 0.5 / -0.5)
            delta = greeks.get("delta")
            if iv and delta and abs(abs(delta) - 0.5) < 0.1:
                try:
                    _save_iv_entry(ticker, iv)
                except Exception:
                    pass

            contracts.append({
                "ticker": details.get("ticker", ""),
                "type": details.get("contract_type", ""),
                "strike": details.get("strike_price"),
                "expiry": details.get("expiration_date", ""),
                "bid": bid,
                "ask": ask,
                "mid": mid,
                "price_source": price_source,
                "iv": iv,
                "delta": delta,
                "gamma": greeks.get("gamma"),
                "theta": greeks.get("theta"),
                "vega": greeks.get("vega"),
                "open_interest": r.get("open_interest"),
                "volume": day.get("volume"),
                "day_close": day.get("close"),
                "break_even": r.get("break_even_price"),
                "underlying_price": (r.get("underlying_asset") or {}).get("price"),
            })

        note = None if quote_data_available else (
            "Live bid/ask not available on current Massive plan — "
            "prices shown are last trade / day close proxies."
        )
        return {
            "ticker": ticker.upper(),
            "contracts_returned": len(contracts),
            "contracts": contracts,
            "next_url": data.get("next_url"),
            "note": note,
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def tool_get_options_contracts(
    ticker: str,
    expiry: str = None,
    contract_type: str = None,
    strike: float = None,
    limit: int = 20,
) -> dict:
    """
    Get options contract reference data from Massive API — all listed
    contracts for a ticker with their expiry, strike, type, and exercise style.
    Useful for discovering available strikes and expiries.
    """
    if not MASSIVE_API_KEY:
        return {"note": "MASSIVE_API_KEY not set in .env"}
    try:
        import requests
        params = {"apiKey": MASSIVE_API_KEY, "underlying_ticker": ticker.upper(), "limit": limit}
        if expiry:
            params["expiration_date"] = expiry
        if contract_type:
            params["contract_type"] = contract_type.lower()
        if strike is not None:
            params["strike_price"] = strike

        resp = requests.get(
            f"{MASSIVE_BASE}/v3/reference/options/contracts",
            params=params,
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "ticker": ticker.upper(),
            "contracts": data.get("results", []),
            "count": len(data.get("results", [])),
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


def tool_get_polygon_news(ticker: str, limit: int = 5) -> dict:
    """Get news from Polygon.io for a ticker (requires POLYGON_API_KEY)."""
    if not POLYGON_API_KEY or POLYGON_API_KEY == "your_polygon_key_here":
        return {"note": "POLYGON_API_KEY not set — using yfinance news instead."}
    try:
        import requests
        resp = requests.get(
            "https://api.polygon.io/v2/reference/news",
            params={"ticker": ticker.upper(), "limit": limit, "apiKey": POLYGON_API_KEY},
            timeout=10,
        )
        data = resp.json()
        return {
            "ticker": ticker.upper(),
            "news": [
                {
                    "title": item.get("title", ""),
                    "publisher": item.get("publisher", {}).get("name", ""),
                    "published": item.get("published_utc", ""),
                    "url": item.get("article_url", ""),
                    "tickers": item.get("tickers", []),
                    "description": (item.get("description") or "")[:300],
                }
                for item in data.get("results", [])
            ],
        }
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}


# ── Tool registry ─────────────────────────────────────────────────────────

TOOL_REGISTRY = {
    "scan_csp": tool_scan_csp,
    "scan_covered_calls": tool_scan_covered_calls,
    "scan_iron_condors": tool_scan_iron_condors,
    "scan_strangles": tool_scan_strangles,
    "scan_spreads": tool_scan_spreads,
    "morning_scan": tool_morning_scan,
    "get_iv_rank": tool_get_iv_rank,
    "get_stock_quote": tool_get_stock_quote,
    "get_earnings_date": tool_get_earnings_date,
    "get_stock_news": tool_get_stock_news,
    "get_market_overview": tool_get_market_overview,
    "get_macro_data": tool_get_macro_data,
    "web_search": tool_web_search,
    "get_polygon_news": tool_get_polygon_news,
    "get_options_chain": tool_get_options_chain,
    "get_options_contracts": tool_get_options_contracts,
}


def execute_tool(name: str, inputs: dict) -> Any:
    fn = TOOL_REGISTRY.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    try:
        return fn(**inputs)
    except Exception as e:
        return {"error": f"Tool {name} failed: {e}"}


# ── Claude tool schemas ───────────────────────────────────────────────────

TOOL_SCHEMAS = [
    {
        "name": "scan_csp",
        "description": "Scan for cash-secured put opportunities on a ticker. Returns top candidates ranked by score, with premium, yield, break-even, and delta.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol, e.g. 'AAPL'"},
                "max_capital": {"type": "number", "description": "Max cash to commit (optional)."},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "scan_covered_calls",
        "description": "Scan for covered call opportunities on a ticker. Returns top candidates with premium, yield, and earnings warning flags.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol, e.g. 'AAPL'"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "scan_iron_condors",
        "description": "Scan for iron condor opportunities on a ticker. Returns top candidates with strikes, credit, max loss, and profit zone.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol, e.g. 'AAPL'"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "scan_strangles",
        "description": "Scan for short strangle opportunities. High IV environments only.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "scan_spreads",
        "description": "Scan for vertical spread opportunities (bull call or bear put spreads).",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
                "bias": {"type": "string", "enum": ["bullish", "bearish"], "description": "Directional bias"},
            },
            "required": ["ticker", "bias"],
        },
    },
    {
        "name": "morning_scan",
        "description": "Run a morning scan across a watchlist of tickers and rank opportunities by strategy and score.",
        "input_schema": {
            "type": "object",
            "properties": {
                "watchlist": {"type": "string", "description": "Comma-separated tickers, e.g. 'AAPL,TSLA,NVDA'"},
            },
            "required": [],
        },
    },
    {
        "name": "get_iv_rank",
        "description": "Get the IV rank (0-100) for a ticker based on stored history. Higher = richer premium, better time to sell options.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_stock_quote",
        "description": "Get current stock price, daily change, volume, 52-week high/low, P/E ratio, and analyst price target.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_earnings_date",
        "description": "Get the next earnings date for a stock and recent EPS history (beats/misses). Critical before selling options — never sell into earnings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_stock_news",
        "description": "Get recent news headlines for a stock from Yahoo Finance.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock symbol"},
                "limit": {"type": "integer", "description": "Number of articles (default 5)", "default": 5},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_market_overview",
        "description": "Get a market overview: SPY, QQQ, IWM performance, VIX level, and the CNN Fear & Greed Index.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_macro_data",
        "description": "Fetch key U.S. macroeconomic indicators from FRED: Fed funds rate, 10Y-2Y yield spread, CPI YoY, and unemployment rate.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "web_search",
        "description": "Search the web for market analysis, stock news, trading strategies, or any financial information.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query, e.g. 'NVDA options unusual activity today'"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_polygon_news",
        "description": "Get news from Polygon.io for a ticker (requires POLYGON_API_KEY in .env).",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_options_chain",
        "description": (
            "Get a live options chain snapshot from Massive API. "
            "Returns greeks (delta, gamma, theta, vega), IV, open interest, bid/ask, midpoint, "
            "volume, and break-even for every contract. Filter by expiry date, contract type "
            "(call/put), and strike range. Also automatically logs ATM IV to history for IV rank tracking."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Underlying stock symbol, e.g. 'AAPL'"},
                "expiry": {"type": "string", "description": "Expiry date filter YYYY-MM-DD"},
                "contract_type": {"type": "string", "enum": ["call", "put"]},
                "strike_min": {"type": "number", "description": "Minimum strike price filter"},
                "strike_max": {"type": "number", "description": "Maximum strike price filter"},
                "limit": {"type": "integer", "description": "Max contracts to return (default 50)", "default": 50},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_options_contracts",
        "description": (
            "Get options contract reference data from Massive API — lists all available contracts "
            "for a ticker with expiry dates, strikes, and exercise style. Use to explore what "
            "expiries and strikes exist before pulling the full chain."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Underlying stock symbol"},
                "expiry": {"type": "string", "description": "Filter by expiry date YYYY-MM-DD"},
                "contract_type": {"type": "string", "enum": ["call", "put"]},
                "strike": {"type": "number", "description": "Filter by exact strike price"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["ticker"],
        },
    },
]
