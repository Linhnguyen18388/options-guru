"""
Options Guru — AI options analysis assistant Telegram bot.

Powered by Claude with tool use. Talk naturally — no slash commands required.

Setup:
  1. Copy .env.template to .env and fill in:
       TELEGRAM_BOT_TOKEN       (from @BotFather)
       TELEGRAM_ALLOWED_USER_ID (from @userinfobot)
       ANTHROPIC_API_KEY
       BRAVE_API_KEY            (optional — brave.com/search/api)
       MASSIVE_API_KEY          (optional — api.massive.com)
       POLYGON_API_KEY          (optional — polygon.io)
       FRED_API_KEY             (optional — fred.stlouisfed.org)
       OPTIONS_PROVIDER         (set once options data source is configured)
  2. pip install -r requirements.txt
  3. python scripts/telegram_bot.py

Deploy on Railway:
  Push to GitHub → connect repo in Railway → add env vars → deploy.
"""

import json
import logging
import os
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USER_ID = os.getenv("TELEGRAM_ALLOWED_USER_ID", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

logging.basicConfig(
    format="%(asctime)s — %(levelname)s — %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── System prompt ─────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are Options Guru, an AI options trading analyst. You help users scan for options opportunities, analyze setups, understand strategies, and make informed decisions.

Your personality:
- Direct and precise. No fluff, no disclaimers, no "as an AI I cannot..."
- You think like a seasoned options trader — IV rank, delta, premium quality all matter
- Give specific numbers: dollar amounts, percentages, exact strikes and dates
- When a setup is good, say so. When it's not, say that too.
- Explain every options term in plain English — not everyone knows the Greeks

Formatting — always use Telegram Markdown:
- *bold* for ticker names, key numbers, and section headers
- `code` for exact strike prices, dates, and option contract details
- Plain dashes or numbers for lists (not -, use — or numbers)
- Keep responses scannable — short paragraphs, not walls of text
- Never use headers like ## or ### — they don't render in Telegram

Your workflow:
1. Pull the data first using your tools — don't guess at prices or yields
2. Analyze what the data means in the context of the strategy
3. Give a clear recommendation or explanation

For every trade recommendation, always cover:
- What the trade is (one sentence, plain English, zero jargon)
- Why it makes sense right now (IV context, price action, timing)
- Best case outcome with dollar amounts
- Worst case with exact max loss
- Break-even price
- How to manage it if it goes against you
- What kills the trade — the specific scenario where this loses badly

Risk guardrails you always enforce:
- Never suggest selling calls into an earnings window (expiry within 2 weeks of earnings)
- If IV rank < 30 for any selling strategy: warn "IV is low — you're selling cheap insurance. Consider waiting."
- If IV rank < 40 for iron condors or strangles: warn about suboptimal conditions
- For undefined-risk positions (short strangles): always mention max loss potential and suggest iron condors as the safer alternative
- Always ask: "Are you in paper/demo mode or a live account?" before any order discussion

IV rank context (always mention when relevant):
- 80-100: Very rich premium — excellent time to sell
- 60-79: Premium is high — good time to sell
- 40-59: Neutral — selling is fine
- 20-39: Low premium — thin income, consider waiting
- 0-19: Very low — avoid selling premium right now

Strategy quick reference:
- Covered Call: own 100+ shares, sell a call above current price. Collect premium. Miss gains above strike. Neutral to slightly bullish.
- Cash-Secured Put (CSP): sell a put, set aside cash to buy shares if assigned. Collect premium. Risk: buy at strike if stock drops. Best when you want to own the stock anyway.
- The Wheel: CSPs → if assigned, own shares → Covered Calls → if called away, restart. Collect premium every leg.
- Vertical Spread: buy one option, sell another at different strike. Defined risk and reward. Bull call or bear put. Use when you have a directional view.
- Iron Condor: sell OTM put + OTM call, buy further OTM wings. Profit if stock stays in range. Defined risk. Best in high IV environments.
- Short Strangle: sell OTM put AND call. Profit if stock stays between strikes. Undefined risk — always warn about this.
- Protective Put: own shares + buy a put as downside insurance. Reduces gains but caps losses.

You have these tools:
- scan_csp / scan_covered_calls / scan_iron_condors / scan_strangles / scan_spreads — options scanners (requires OPTIONS_PROVIDER configured)
- morning_scan — scan a watchlist across all strategies
- get_iv_rank — IV rank from stored history (builds up as you scan)
- get_stock_quote — price, volume, 52-wk range, P/E, analyst target
- get_earnings_date — next earnings + EPS history
- get_stock_news — recent headlines from Yahoo Finance
- get_market_overview — SPY/QQQ/VIX + Fear & Greed index
- get_macro_data — FRED macro: Fed funds rate, yield curve, CPI, unemployment
- web_search — search the web via Brave Search
- get_polygon_news — Polygon.io news feed
- get_options_chain — full options chain with greeks, IV, OI from Massive API
- get_options_contracts — list available strikes and expiries for a ticker

When asked to scan something, scan it. When asked about the market, pull the overview. Don't ask for permission to use tools — just use them.
"""

# ── Conversation history ──────────────────────────────────────────────────

_history: dict[int, deque] = {}
MAX_HISTORY = 40


def get_history(chat_id: int) -> list:
    if chat_id not in _history:
        _history[chat_id] = deque(maxlen=MAX_HISTORY)
    return list(_history[chat_id])


def append_history(chat_id: int, role: str, content):
    if chat_id not in _history:
        _history[chat_id] = deque(maxlen=MAX_HISTORY)
    _history[chat_id].append({"role": role, "content": content})


# ── Claude agent loop ─────────────────────────────────────────────────────

def run_agent(chat_id: int, user_message: str) -> str:
    try:
        import anthropic
    except ImportError:
        return "anthropic SDK not installed. Run: pip install anthropic"

    if not ANTHROPIC_API_KEY or ANTHROPIC_API_KEY == "your_anthropic_api_key_here":
        return "ANTHROPIC_API_KEY not set in .env. Get one at https://console.anthropic.com"

    from trading_tools import TOOL_SCHEMAS, execute_tool

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    append_history(chat_id, "user", user_message)
    messages = get_history(chat_id)

    MAX_TOOL_ROUNDS = 12
    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1500,
                system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
                tools=TOOL_SCHEMAS,
                messages=messages,
            )
        except Exception as e:
            logger.error(f"Claude API error: {e}")
            return f"Claude API error: {e}"

        if response.stop_reason == "end_turn":
            text = ""
            for block in response.content:
                if hasattr(block, "text"):
                    text += block.text
            append_history(chat_id, "assistant", text)
            return text or "(no response)"

        elif response.stop_reason == "tool_use":
            tool_results = []
            tool_names = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_names.append(block.name)
                    logger.info(f"Tool call: {block.name}({json.dumps(block.input, default=str)[:120]})")
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, default=str),
                    })

            logger.info(f"Executed tools: {tool_names}")
            append_history(chat_id, "assistant", response.content)
            append_history(chat_id, "user", tool_results)
            messages = get_history(chat_id)

        else:
            break

    return "Reached tool call limit — something may be stuck. Try rephrasing."


# ── Telegram message splitting ────────────────────────────────────────────

def split_message(text: str, limit: int = 4000) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut == -1:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return chunks


# ── Telegram handlers ─────────────────────────────────────────────────────

def is_authorized(update) -> bool:
    if not ALLOWED_USER_ID or ALLOWED_USER_ID == "your_telegram_user_id_here":
        return True
    return str(update.effective_user.id) == str(ALLOWED_USER_ID)


def make_app():
    try:
        from telegram import Update
        from telegram.ext import (
            Application, CommandHandler, MessageHandler,
            filters, ContextTypes,
        )
    except ImportError:
        logger.error("python-telegram-bot not installed. Run: pip install 'python-telegram-bot>=20.0'")
        sys.exit(1)

    async def send_reply(update, context, user_message: str):
        from telegram.constants import ParseMode
        from telegram.error import BadRequest

        chat_id = update.effective_chat.id
        await context.bot.send_chat_action(chat_id=chat_id, action="typing")
        reply = run_agent(chat_id, user_message)
        for chunk in split_message(reply):
            try:
                await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN)
            except BadRequest:
                await update.message.reply_text(chunk)

    async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        text = (
            "Hey — I'm Options Guru, your options analysis assistant.\n\n"
            "Talk to me naturally. Ask me anything:\n"
            "  \"Scan CSPs on AAPL\"\n"
            "  \"What's the market doing today?\"\n"
            "  \"Is now a good time to sell covered calls on NVDA?\"\n"
            "  \"Run a morning scan on AAPL, TSLA, NVDA\"\n"
            "  \"Explain iron condors to me\"\n"
            "  \"What's TSLA's IV rank?\"\n\n"
            "I'll pull live data, check the news, and give you a real answer.\n\n"
            "Shortcuts: /scan /morning /iv /market /clear"
        )
        await update.message.reply_text(text)

    async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        _history.pop(update.effective_chat.id, None)
        await update.message.reply_text("Conversation history cleared.")

    async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        if not context.args:
            await update.message.reply_text("Usage: /scan [csp|cc|ic|strangle|spread] TICKER")
            return
        args = context.args
        strategy_map = {
            "csp": "cash-secured puts",
            "cc": "covered calls",
            "ic": "iron condors",
            "condor": "iron condors",
            "strangle": "short strangles",
            "spread": "spreads",
            "spreads": "spreads",
        }
        strategy_key = args[0].lower()
        ticker = args[1].upper() if len(args) > 1 else ""
        strategy_name = strategy_map.get(strategy_key, strategy_key)
        msg = f"Scan {strategy_name} on {ticker}" if ticker else f"Scan {strategy_name}"
        await send_reply(update, context, msg)

    async def cmd_morning(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        watchlist = " ".join(context.args).upper() if context.args else ""
        msg = f"Run the morning scan on {watchlist}" if watchlist else "Run the morning scan"
        await send_reply(update, context, msg)

    async def cmd_iv(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        if not context.args:
            await update.message.reply_text("Usage: /iv TICKER")
            return
        ticker = context.args[0].upper()
        await send_reply(update, context, f"What's the IV rank for {ticker}?")

    async def cmd_market(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        await send_reply(update, context, "What's the market doing today? Give me the overview.")

    async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not is_authorized(update):
            return
        await send_reply(update, context, update.message.text.strip())

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_start))
    app.add_handler(CommandHandler("clear", cmd_clear))
    app.add_handler(CommandHandler("scan", cmd_scan))
    app.add_handler(CommandHandler("morning", cmd_morning))
    app.add_handler(CommandHandler("iv", cmd_iv))
    app.add_handler(CommandHandler("market", cmd_market))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    return app


# ── Entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if not BOT_TOKEN or BOT_TOKEN == "your_telegram_bot_token_here":
        print("ERROR: TELEGRAM_BOT_TOKEN not set in .env")
        print("  1. Message @BotFather on Telegram → /newbot")
        print("  2. Copy token to .env: TELEGRAM_BOT_TOKEN=...")
        print("  3. Get your user ID from @userinfobot → TELEGRAM_ALLOWED_USER_ID=...")
        sys.exit(1)

    if not ANTHROPIC_API_KEY or ANTHROPIC_API_KEY == "your_anthropic_api_key_here":
        print("WARNING: ANTHROPIC_API_KEY not set — bot will not function.")
        print("Get one at: https://console.anthropic.com")

    logger.info("Starting Options Guru...")
    if ALLOWED_USER_ID and ALLOWED_USER_ID != "your_telegram_user_id_here":
        logger.info(f"Restricted to Telegram user ID: {ALLOWED_USER_ID}")
    else:
        logger.info("No user ID restriction — accepting messages from anyone")

    app = make_app()
    logger.info("Options Guru is online.")
    app.run_polling(allowed_updates=["message"])
