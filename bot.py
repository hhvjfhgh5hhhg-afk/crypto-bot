import os
import time
import math
import sqlite3
import logging
import threading
import html
from datetime import datetime, timezone

import requests
import telebot
from telebot import types
from flask import Flask

# ============================================================
# 1. CONFIGURATION
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID_RAW = os.getenv("ADMIN_ID", "7246722315").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing.")

try:
    ADMIN_ID = int(ADMIN_ID_RAW)
except ValueError:
    ADMIN_ID = 7246722315

BYBIT_URL = "https://api.bybit.com"
FNG_URL = "https://api.alternative.me/fng/"

DB_FILE = "signals.db"

TIMEFRAMES = {
    "1d": ("D", 86400000),
    "4h": ("240", 14400000),
    "1h": ("60", 3600000),
    "15m": ("15", 900000)
}

RISK_PERCENT = 1.0
MIN_RISK_DISTANCE = 0.003

FEE_RATE = 0.0010
SLIPPAGE_RATE = 0.0004

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

session = requests.Session()
session.headers.update({
    "User-Agent": "QuantitativeAnalysisBot/2.0"
})

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
server = Flask(__name__)

@server.route('/')
def health_check():
    return "Institutional Quantitative Terminal is Online 24/7.", 200

def run_flask_server():
    port = int(os.environ.get("PORT", 8080))
    server.run(host="0.0.0.0", port=port)

# ============================================================
# 2. DATABASE
# ============================================================

def db_connect():
    conn = sqlite3.connect(DB_FILE, timeout=20)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn

def init_db():
    with db_connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            direction TEXT NOT NULL,
            entry REAL NOT NULL,
            stop_loss REAL NOT NULL,
            tp1 REAL NOT NULL,
            tp2 REAL NOT NULL,
            quantity REAL NOT NULL,
            risk_usd REAL NOT NULL,
            score REAL NOT NULL,
            status TEXT NOT NULL,
            pnl REAL DEFAULT 0,
            created_at TEXT NOT NULL,
            closed_at TEXT
        )
        """)

init_db()

def save_signal(data):
    try:
        with db_connect() as conn:
            cur = conn.execute("""
            INSERT INTO signals (
                symbol, direction, entry, stop_loss,
                tp1, tp2, quantity, risk_usd,
                score, status, pnl, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', 0, ?)
            """, (
                data["symbol"],
                data["direction"],
                data["entry"],
                data["sl"],
                data["tp1"],
                data["tp2"],
                data["quantity"],
                data["risk_usd"],
                data["score"],
                datetime.now(timezone.utc).isoformat()
            ))
            return cur.lastrowid
    except Exception as exc:
        logging.error("DB Save Error: %s", exc)
        return None

def get_stats():
    try:
        with db_connect() as conn:
            rows = conn.execute("""
                SELECT status, pnl
                FROM signals
                WHERE status IN ('WIN', 'LOSS')
            """).fetchall()

            opened = conn.execute("""
                SELECT COUNT(*)
                FROM signals
                WHERE status = 'OPEN'
            """).fetchone()[0]

        wins = [r[1] for r in rows if r[0] == "WIN"]
        losses = [abs(r[1]) for r in rows if r[0] == "LOSS"]

        total = len(rows)
        win_rate = (len(wins) / total * 100) if total else 0

        gross_profit = sum(wins)
        gross_loss = sum(losses)
        pf = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 0)

        return {
            "total": total,
            "open": opened,
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": win_rate,
            "profit_factor": pf,
            "pnl": sum(r[1] for r in rows)
        }
    except Exception as exc:
        logging.error("DB Stats Error: %s", exc)
        return None

# ============================================================
# 3. API HELPERS
# ============================================================

def api_get(path, params=None):
    response = session.get(BYBIT_URL + path, params=params, timeout=12)
    response.raise_for_status()
    data = response.json()
    if data.get("retCode") != 0:
        raise RuntimeError(f"Bybit API error: {data.get('retMsg')}")
    return data.get("result", {})

# ============================================================
# 4. MARKET DATA
# ============================================================

def fetch_klines(symbol, interval="1h", limit=250):
    if interval not in TIMEFRAMES:
        raise ValueError("Unsupported timeframe")

    bybit_interval, duration = TIMEFRAMES[interval]
    pair = f"{symbol.upper()}USDT"

    result = api_get(
        "/v5/market/kline",
        {
            "category": "linear",
            "symbol": pair,
            "interval": bybit_interval,
            "limit": limit
        }
    )

    raw = result.get("list", [])
    if not raw:
        return []

    now_ms = int(time.time() * 1000)
    candles = []

    for row in raw:
        open_time = int(row[0])
        # فیلتر قطعی کندل‌های باز
        if open_time + duration > now_ms:
            continue

        candles.append({
            "time": open_time,
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[5]),
            "turnover": float(row[6])
        })

    candles.sort(key=lambda x: x["time"])
    return candles

def fetch_ticker(symbol):
    pair = f"{symbol.upper()}USDT"
    result = api_get("/v5/market/tickers", {"category": "linear", "symbol": pair})
    rows = result.get("list", [])
    if not rows:
        raise RuntimeError("Ticker unavailable")

    row = rows[0]
    return {
        "price": float(row["lastPrice"]),
        "funding": float(row.get("fundingRate", 0)) * 100,
        "oi_value": float(row.get("openInterestValue", 0)),
        "turnover": float(row.get("turnover24h", 0))
    }

def fetch_order_flow(symbol):
    pair = f"{symbol.upper()}USDT"
    result = api_get("/v5/market/recent-trade", {"category": "linear", "symbol": pair, "limit": 1000})
    trades = result.get("list", [])
    if not trades:
        return None

    buy_volume = 0.0
    sell_volume = 0.0

    for trade in trades:
        volume = float(trade["size"])
        if trade["side"] == "Buy":
            buy_volume += volume
        elif trade["side"] == "Sell":
            sell_volume += volume

    delta = buy_volume - sell_volume
    total = buy_volume + sell_volume

    if total == 0:
        return None

    return {
        "buy": buy_volume,
        "sell": sell_volume,
        "delta": delta,
        "buy_ratio": (buy_volume / total) * 100,
        "sample": len(trades)
    }

def fetch_fear_greed():
    try:
        response = session.get(FNG_URL, params={"limit": 1}, timeout=6)
        response.raise_for_status()
        data = response.json()["data"][0]
        return {
            "value": int(data["value"]),
            "label": data["value_classification"]
        }
    except Exception as exc:
        logging.warning("FNG unavailable: %s", exc)
        return {"value": None, "label": "نامشخص"}

# ============================================================
# 5. INDICATORS
# ============================================================

def calculate_ema(values, period):
    if len(values) < period:
        return None
    multiplier = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for value in values[period:]:
        ema = (value - ema) * multiplier + ema
    return ema

def calculate_ema_series(values, period):
    if len(values) < period:
        return [None] * len(values)
    result = [None] * len(values)
    ema = sum(values[:period]) / period
    result[period - 1] = ema
    multiplier = 2 / (period + 1)
    for i in range(period, len(values)):
        ema = (values[i] - ema) * multiplier + ema
        result[i] = ema
    return result

def calculate_rsi(values, period=14):
    if len(values) < period + 1:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(changes)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_gain == 0 and avg_loss == 0:
        return 50.0
    if avg_loss == 0:
        return 100.0
    if avg_gain == 0:
        return 0.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def calculate_atr(candles, period=14):
    if len(candles) < period + 1:
        return None
    tr_values = []
    for i in range(1, len(candles)):
        current = candles[i]
        previous = candles[i - 1]
        tr = max(
            current["high"] - current["low"],
            abs(current["high"] - previous["close"]),
            abs(current["low"] - previous["close"])
        )
        tr_values.append(tr)

    atr = sum(tr_values[:period]) / period
    for tr in tr_values[period:]:
        atr = (atr * (period - 1) + tr) / period
    return atr

# ============================================================
# 6. MARKET STRUCTURE (SMC)
# ============================================================

def analyze_structure(candles):
    if len(candles) < 40:
        return None

    atr = calculate_atr(candles)
    if not atr or atr <= 0:
        return None

    highs = []
    lows = []

    for i in range(2, len(candles) - 2):
        current = candles[i]
        if (current["high"] > candles[i-1]["high"] and current["high"] > candles[i-2]["high"] and
            current["high"] > candles[i+1]["high"] and current["high"] > candles[i+2]["high"]):
            highs.append((i, current["high"]))

        if (current["low"] < candles[i-1]["low"] and current["low"] < candles[i-2]["low"] and
            current["low"] < candles[i+1]["low"] and current["low"] < candles[i+2]["low"]):
            lows.append((i, current["low"]))

    if not highs or not lows:
        return None

    last_high = highs[-1][1]
    last_low = lows[-1][1]

    current = candles[-1]
    previous = candles[-2]

    event = "RANGE"
    score = 0

    if current["close"] > last_high and previous["close"] <= last_high:
        event = "BULLISH_BOS"
        score += 25
    elif current["close"] < last_low and previous["close"] >= last_low:
        event = "BEARISH_BOS"
        score -= 25

    sweep = "NONE"
    if current["high"] > last_high and current["close"] < last_high:
        sweep = "BUY_SIDE_SWEEP"
        score -= 15
    elif current["low"] < last_low and current["close"] > last_low:
        sweep = "SELL_SIDE_SWEEP"
        score += 15

    # اوردر بلاک و FVG
    unmitigated_fvg = None
    for i in range(len(candles) - 3, max(0, len(candles) - 15), -1):
        if candles[i]["low"] > candles[i-2]["high"]:
            unmitigated_fvg = "BULLISH_FVG"
            break
        elif candles[i]["high"] < candles[i-2]["low"]:
            unmitigated_fvg = "BEARISH_FVG"
            break

    return {
        "event": event,
        "sweep": sweep,
        "fvg": unmitigated_fvg,
        "high": last_high,
        "low": last_low,
        "atr": atr,
        "score": score
    }

# ============================================================
# 7. ORDER FLOW & CVD
# ============================================================

def analyze_cvd(order_flow):
    if not order_flow:
        return {"status": "UNAVAILABLE", "score": 0, "delta": 0, "buy_ratio": 50, "sample": 0}

    delta = order_flow["delta"]
    if delta > 0:
        status = "BUYERS_DOMINANT"
        score = 15
    elif delta < 0:
        status = "SELLERS_DOMINANT"
        score = -15
    else:
        status = "NEUTRAL"
        score = 0

    return {
        "status": status,
        "delta": round(delta, 2),
        "score": score,
        "buy_ratio": round(order_flow["buy_ratio"], 1),
        "sample": order_flow["sample"]
    }

# ============================================================
# 8. MULTI TIMEFRAME ANALYSIS
# ============================================================

def analyze_mtf(symbol):
    results = {}
    for tf in ["1d", "4h", "1h", "15m"]:
        try:
            candles = fetch_klines(symbol, tf, 250)
            if len(candles) < 200:
                results[tf] = "UNAVAILABLE"
                continue

            closes = [c["close"] for c in candles]
            ema50 = calculate_ema(closes, 50)
            ema200 = calculate_ema(closes, 200)
            price = closes[-1]

            if price > ema50 > ema200:
                trend = "BULLISH"
            elif price < ema50 < ema200:
                trend = "BEARISH"
            else:
                trend = "RANGING"

            results[tf] = trend
        except Exception as exc:
            logging.error("MTF %s error: %s", tf, exc)
            results[tf] = "UNAVAILABLE"

    valid = [x for x in results.values() if x != "UNAVAILABLE"]
    bullish = valid.count("BULLISH")
    bearish = valid.count("BEARISH")

    if len(valid) < 3:
        bias = "INSUFFICIENT_DATA"
        score = 0
    elif bullish >= 3:
        bias = "STRONG_BULLISH"
        score = 25
    elif bearish >= 3:
        bias = "STRONG_BEARISH"
        score = -25
    elif bullish > bearish:
        bias = "MILD_BULLISH"
        score = 10
    elif bearish > bullish:
        bias = "MILD_BEARISH"
        score = -10
    else:
        bias = "CONFLICTED"
        score = 0

    return results, bias, score

# ============================================================
# 9. RISK MANAGEMENT ENGINE
# ============================================================

def calculate_risk(
    symbol,
    price,
    atr,
    structure,
    direction,
    account_size=10000,
    risk_percent=RISK_PERCENT
):
    if (price <= 0 or atr is None or atr <= 0 or account_size <= 0 or risk_percent <= 0 or risk_percent > 2):
        return None

    if direction == "LONG":
        sl = structure["low"] - (atr * 0.25)
        risk_per_unit = price - sl
        if risk_per_unit <= 0:
            return None
        tp1 = price + (risk_per_unit * 1.5)
        tp2 = price + (risk_per_unit * 2.5)

    elif direction == "SHORT":
        sl = structure["high"] + (atr * 0.25)
        risk_per_unit = sl - price
        if risk_per_unit <= 0:
            return None
        tp1 = price - (risk_per_unit * 1.5)
        tp2 = price - (risk_per_unit * 2.5)
    else:
        return None

    risk_fraction = risk_per_unit / price
    if risk_fraction < MIN_RISK_DISTANCE:
        return None

    risk_usd = account_size * (risk_percent / 100.0)
    quantity = risk_usd / risk_per_unit
    position_value = quantity * price

    return {
        "symbol": symbol,
        "direction": direction,
        "entry": round(price, 4),
        "sl": round(sl, 4),
        "tp1": round(tp1, 4),
        "tp2": round(tp2, 4),
        "quantity": round(quantity, 4),
        "position_value": round(position_value, 2),
        "risk_usd": round(risk_usd, 2),
        "rr": 1.5
    }

# ============================================================
# 10. BACKTEST ENGINE
# ============================================================

def run_backtest(candles):
    if len(candles) < 220:
        return None

    closes = [c["close"] for c in candles]
    ema50 = calculate_ema_series(closes, 50)
    ema200 = calculate_ema_series(closes, 200)

    trades = []
    position = None

    for i in range(200, len(candles) - 1):
        candle = candles[i]
        if position:
            exit_price = None
            reason = None
            if position["direction"] == "LONG":
                if candle["low"] <= position["sl"]:
                    exit_price = position["sl"]
                    reason = "SL"
                elif candle["high"] >= position["tp"]:
                    exit_price = position["tp"]
                    reason = "TP"
            else:
                if candle["high"] >= position["sl"]:
                    exit_price = position["sl"]
                    reason = "SL"
                elif candle["low"] <= position["tp"]:
                    exit_price = position["tp"]
                    reason = "TP"

            if exit_price is not None:
                if position["direction"] == "LONG":
                    exit_price *= (1 - SLIPPAGE_RATE)
                    gross = (exit_price - position["entry"]) / position["entry"]
                else:
                    exit_price *= (1 + SLIPPAGE_RATE)
                    gross = (position["entry"] - exit_price) / position["entry"]

                fees = FEE_RATE * ((position["entry"] + exit_price) / position["entry"])
                net = gross - fees
                trades.append({"pnl": net, "reason": reason})
                position = None
            continue

        if ema50[i] is None or ema200[i] is None or ema50[i-1] is None or ema200[i-1] is None:
            continue

        next_open = candles[i+1]["open"]
        atr = calculate_atr(candles[:i+1])
        if not atr or atr <= 0:
            continue

        if closes[i] > ema50[i] > ema200[i] and closes[i-1] <= ema50[i-1]:
            entry = next_open * (1 + SLIPPAGE_RATE)
            sl = min(candles[i]["low"], candles[i-1]["low"]) - (atr * 0.2)
            risk = entry - sl
            if risk <= 0:
                continue
            position = {"direction": "LONG", "entry": entry, "sl": sl, "tp": entry + (risk * 2)}

        elif closes[i] < ema50[i] < ema200[i] and closes[i-1] >= ema50[i-1]:
            entry = next_open * (1 - SLIPPAGE_RATE)
            sl = max(candles[i]["high"], candles[i-1]["high"]) + (atr * 0.2)
            risk = sl - entry
            if risk <= 0:
                continue
            position = {"direction": "SHORT", "entry": entry, "sl": sl, "tp": entry - (risk * 2)}

    if len(trades) < 6:
        return None

    wins = [x["pnl"] for x in trades if x["pnl"] > 0]
    losses = [abs(x["pnl"]) for x in trades if x["pnl"] <= 0]
    gross_profit = sum(wins)
    gross_loss = sum(losses)

    equity = 10000.0
    peak = equity
    max_dd = 0.0

    for trade in trades:
        equity *= (1.0 + trade["pnl"])
        peak = max(peak, equity)
        drawdown = ((peak - equity) / peak) * 100.0
        max_dd = max(max_dd, drawdown)

    pf = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 1.0)

    return {
        "count": len(trades),
        "win_rate": round((len(wins) / len(trades)) * 100, 1),
        "profit_factor": round(pf, 2),
        "max_drawdown": round(max_dd, 1),
        "net_return": round(((equity / 10000.0) - 1.0) * 100, 2)
    }

# ============================================================
# 11. CONFLUENCE ENGINE & ORCHESTRATION
# ============================================================

def execute_quant_analysis(symbol: str):
    candles_1h = fetch_klines(symbol, "1h", 250)
    if not candles_1h or len(candles_1h) < 100:
        return {"status": "ERROR", "msg": "عدم دسترسی به تعداد کندل کافی از بای‌بیت."}

    closes = [c["close"] for c in candles_1h]
    current_price = closes[-1]

    ticker = fetch_ticker(symbol)
    order_flow = fetch_order_flow(symbol)
    fng = fetch_fear
