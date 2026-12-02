import os
import time
import logging
import requests
import telebot

from datetime import datetime, timezone
from telebot.types import ReplyKeyboardMarkup, KeyboardButton


# ==================================================
# CONFIG
# ==================================================

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

BINANCE_URL = "https://api.binance.com"

REQUEST_TIMEOUT = 15

AI_API_KEY = os.getenv("AI_API_KEY", "").strip()

AI_BASE_URL = os.getenv(
    "AI_BASE_URL",
    "https://api.openai.com/v1"
).rstrip("/")

AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN تنظیم نشده است.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger(__name__)

session = requests.Session()

bot = telebot.TeleBot(
    BOT_TOKEN,
    parse_mode="HTML"
)


# ==================================================
# SYMBOLS
# ==================================================

SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "XRPUSDT",
    "DOGEUSDT"
]


TIMEFRAMES = {
    "1h": 240,
    "4h": 240,
    "1d": 240
}


# ==================================================
# HTTP REQUEST
# ==================================================

def get_json(url, params=None):

    response = session.get(
        url,
        params=params,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.json()


# ==================================================
# BINANCE DATA
# ==================================================

def fetch_klines(symbol, interval, limit):

    data = get_json(
        BINANCE_URL + "/api/v3/klines",
        {
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        }
    )

    now = int(time.time() * 1000)

    # فقط کندل‌های بسته‌شده
    data = [
        candle for candle in data
        if int(candle[6]) < now
    ]

    if len(data) < 200:
        raise ValueError(
            f"داده کافی برای {symbol} {interval} وجود ندارد."
        )

    candles = []

    for c in data:

        candles.append({

            "time": int(c[0]),

            "open": float(c[1]),

            "high": float(c[2]),

            "low": float(c[3]),

            "close": float(c[4]),

            "volume": float(c[5]),

            "close_time": int(c[6])

        })

    return candles


# ==================================================
# FEAR AND GREED
# ==================================================

def get_fear_greed():

    try:

        data = get_json(
            "https://api.alternative.me/fng/",
            {"limit": 1}
        )

        item = data["data"][0]

        return {
            "value": int(item["value"]),
            "classification": item["value_classification"]
        }

    except Exception as e:

        log.warning("Fear and Greed error: %s", e)

        return None


# ==================================================
# EMA
# ==================================================

def calculate_ema(values, period):

    if len(values) < period:
        raise ValueError("داده کافی برای EMA وجود ندارد.")

    multiplier = 2 / (period + 1)

    initial = sum(values[:period]) / period

    result = [initial] * (period - 1)

    current = initial

    result.append(current)

    for price in values[period:]:

        current = (
            price * multiplier
            + current * (1 - multiplier)
        )

        result.append(current)

    return result


# ==================================================
# RSI
# ==================================================

def calculate_rsi(values, period=14):

    if len(values) <= period:
        raise ValueError("داده کافی برای RSI وجود ندارد.")

    gains = []
    losses = []

    for i in range(1, len(values)):

        change = values[i] - values[i - 1]

        gains.append(max(change, 0))

        losses.append(max(-change, 0))

    avg_gain = sum(gains[:period]) / period

    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):

        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period

        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100

    rs = avg_gain / avg_loss

    return 100 - (100 / (1 + rs))


# ==================================================
# MACD
# ==================================================

def calculate_macd(values):

    fast = calculate_ema(values, 12)

    slow = calculate_ema(values, 26)

    macd_line = [
        a - b for a, b in zip(fast, slow)
    ]

    signal = calculate_ema(macd_line, 9)

    histogram = macd_line[-1] - signal[-1]

    return histogram


# ==================================================
# ATR
# ==================================================

def calculate_atr(candles, period=14):

    true_ranges = []

    for i in range(1, len(candles)):

        high = candles[i]["high"]

        low = candles[i]["low"]

        previous_close = candles[i - 1]["close"]

        tr = max(

            high - low,

            abs(high - previous_close),

            abs(low - previous_close)

        )

        true_ranges.append(tr)

    value = sum(true_ranges[:period]) / period

    for tr in true_ranges[period:]:

        value = (
            value * (period - 1) + tr
        ) / period

    return value


# ==================================================
# BOLLINGER BANDS
# ==================================================

def calculate_bollinger(values, period=20):

    sample = values[-period:]

    middle = sum(sample) / period

    variance = sum(
        (x - middle) ** 2 for x in sample
    ) / period

    deviation = variance ** 0.5

    upper = middle + 2 * deviation

    lower = middle - 2 * deviation

    return lower, middle, upper


# ==================================================
# VOLUME ANALYSIS
# ==================================================

def calculate_volume_ratio(candles):

    recent_volume = candles[-1]["volume"]

    previous = candles[-21:-1]

    average = sum(
        c["volume"] for c in previous
    ) / len(previous)

    if average == 0:
        return 0

    return recent_volume / average


# ==================================================
# TIMEFRAME ANALYSIS
# ==================================================

def analyze_timeframe(candles):

    closes = [
        c["close"] for c in candles
    ]

    current = closes[-1]

    ema20 = calculate_ema(closes, 20)[-1]

    ema50 = calculate_ema(closes, 50)[-1]

    ema200 = calculate_ema(closes, 200)[-1]

    rsi = calculate_rsi(closes)

    macd = calculate_macd(closes)

    atr = calculate_atr(candles)

    bb_lower, bb_middle, bb_upper = (
        calculate_bollinger(closes)
    )

    volume_ratio = calculate_volume_ratio(candles)

    if current > ema20 > ema50:

        trend = "صعودی"

    elif current < ema20 < ema50:

        trend = "نزولی"

    else:

        trend = "خنثی"

    return {

        "price": current,

        "ema20": ema20,

        "ema50": ema50,

        "ema200": ema200,

        "rsi": rsi,

        "macd": macd,

        "atr": atr,

        "bb_lower": bb_lower,

        "bb_middle": bb_middle,

        "bb_upper": bb_upper,

        "volume_ratio": volume_ratio,

        "trend": trend,

        "high": max(
            c["high"] for c in candles[-50:]
        ),

        "low": min(
            c["low"] for c in candles[-50:]
        )

    }


# ==================================================
# FEAR AND GREED TEXT
# ==================================================

def sentiment_text(data):

    if not data:
        return "داده در دسترس نیست"

    return (
        f'{data["value"]}/100'
        f' | {data["classification"]}'
    )


# ==================================================
# PRICE FORMAT
# ==================================================

def format_price(price):

    if price >= 1000:
        return f"{price:,.2f}"

    elif price >= 1:
        return f"{price:.4f}"

    return f"{price:.7f}"


# ==================================================
# MAIN REPORT
# ==================================================

def create_report(symbol, analysis, sentiment):

    h1 = analysis["1h"]

    h4 = analysis["4h"]

    d1 = analysis["1d"]

    price = h1["price"]

    trends = [
        h1["trend"],
        h4["trend"],
        d1["trend"]
    ]

    bullish = trends.count("صعودی")

    bearish = trends.count("نزولی")

    if bullish >= 2:

        market_direction = "تمایل صعودی"

    elif bearish >= 2:

        market_direction = "تمایل نزولی"

    else:

        market_direction = "ساختار ترکیبی"

    if h1["rsi"] >= 70:

        rsi_status = "اشباع خرید"

    elif h1["rsi"] <= 30:

        rsi_status = "اشباع فروش"

    else:

        rsi_status = "محدوده میانی"

    if h1["macd"] > 0:

        macd_status = "مثبت"

    elif h1["macd"] < 0:

        macd_status = "منفی"

    else:

        macd_status = "نزدیک صفر"

    support = min(
        h1["low"],
        h4["low"]
    )

    resistance = max(
        h1["high"],
        h4["high"]
    )

    atr_percent = (
        h1["atr"] / price
    ) * 100

    report = f"""

<b>📊 تحلیل حرفه‌ای {symbol}</b>

زمان UTC:
{datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")}


━━━━━━━━━━━━━━━━━━

<b>۱. ساختار چندتایم‌فریمی</b>

قیمت: <code>{format_price(price)}</code>

۱ ساعته: {h1["trend"]}

۴ ساعته: {h4["trend"]}

روزانه: {d1["trend"]}

نتیجه کلی: <b>{market_direction}</b>


━━━━━━━━━━━━━━━━━━

<b>۲. اندیکاتورها</b>

RSI یک‌ساعته:
{h1["rsi"]:.2f}

وضعیت RSI:
{rsi_status}

MACD:
{macd_status}

EMA20:
{format_price(h1["ema20"])}

EMA50:
{format_price(h1["ema50"])}

EMA200:
{format_price(h1["ema200"])}

ATR:
{format_price(h1["atr"])}

ATR درصدی:
{atr_percent:.2f}%


━━━━━━━━━━━━━━━━━━

<b>۳. حجم معاملات</b>

نسبت حجم به میانگین ۲۰ کندل:

{h1["volume_ratio"]:.2f}x


━━━━━━━━━━━━━━━━━━

<b>۴. Bollinger Bands</b>

باند بالا:

{format_price(h1["bb_upper"])}

باند میانی:

{format_price(h1["bb_middle"])}

باند پایین:

{format_price(h1["bb_lower"])}


━━━━━━━━━━━━━━━━━━

<b>۵. محدوده‌های مهم</b>

حمایت محدوده اخیر:

<code>{format_price(support)}</code>

مقاومت محدوده اخیر:

<code>{format_price(resistance)}</code>


━━━━━━━━━━━━━━━━━━

<b>۶. احساسات بازار</b>

Fear & Greed:

{sentiment_text(sentiment)}


━━━━━━━━━━━━━━━━━━

<b>۷. سناریوهای احتمالی</b>

🟢 سناریوی صعودی:

تثبیت قیمت بالای EMA20 و EMA50 در تایم‌فریم یک‌ساعته، همراه با بهبود مومنتوم و حجم، می‌تواند نشانه تقویت خریداران باشد.

🔴 سناریوی نزولی:

از دست رفتن EMA20 و EMA50 و شکست کف‌های اخیر با افزایش حجم می‌تواند فشار فروش را تقویت کند.

🟡 سناریوی خنثی:

نوسان بین حمایت و مقاومت اخیر بدون افزایش حجم، نشانه نبود برتری واضح خریداران یا فروشندگان است.


━━━━━━━━━━━━━━━━━━

<b>۸. محدودیت‌های تحلیل</b>

در این نسخه اطلاعات زیر دریافت نمی‌شوند:

• Open Interest
• Funding Rate
• Liquidation Data
• CVD
• Order Book
• On-chain Flows

بنابراین درباره آن‌ها ادعایی نمی‌شود.

این گزارش سیگنال قطعی خرید یا فروش نیست.

برای ورود به معامله باید حد ضرر، نسبت ریسک به بازده، کارمزد و اندازه پوزیشن جداگانه محاسبه شوند.

"""

    return report


# ==================================================
# OPTIONAL AI ANALYSIS
# ==================================================

def ai_analysis(report):

    if not AI_API_KEY:
        return None

    try:

        response = session.post(

            AI_BASE_URL + "/chat/completions",

            headers={

                "Authorization": f"Bearer {AI_API_KEY}",

                "Content-Type": "application/json"

            },

            json={

                "model": AI_MODEL,

                "temperature": 0.2,

                "messages": [

                    {

                        "role": "system",

                        "content": """
تو یک تحلیل‌گر حرفه‌ای بازار رمزارز هستی.

وظیفه تو تحلیل دقیق داده‌های ارائه‌شده است.

قوانین:

۱. هیچ داده‌ای را اختراع نکن.

۲. از اطلاعات موجود فراتر نرو.

۳. اگر داده‌ای موجود نیست، صریحاً بگو.

۴. تحلیل چندتایم‌فریمی انجام بده.

۵. تناقض بین اندیکاتورها را بررسی کن.

۶. سناریوهای احتمالی را توضیح بده.

۷. سیگنال قطعی خرید یا فروش صادر نکن.

۸. هیچ قیمت ورود، حد ضرر یا تارگت ساختگی نساز.

پاسخ را فارسی و حرفه‌ای بنویس.
حداکثر پنج نکته مهم ارائه بده.
"""

                    },

                    {

                        "role": "user",

                        "content": report

                    }

                ]

            },

            timeout=45

        )

        response.raise_for_status()

        return response.json()["choices"][0]["message"]["content"]

    except Exception as e:

        log.warning("AI error: %s", e)

        return None


# ==================================================
# MAIN ANALYSIS ENGINE
# ==================================================

def run_analysis(symbol):

    analysis = {}

    for timeframe, limit in TIMEFRAMES.items():

        candles = fetch_klines(
            symbol,
            timeframe,
            limit
        )

        analysis[timeframe] = analyze_timeframe(
            candles
        )

    sentiment = get_fear_greed()

    report = create_report(
        symbol,
        analysis,
        sentiment
    )

    ai_result = ai_analysis(report)

    if ai_result:

        report += """

━━━━━━━━━━━━━━━━━━

<b>🤖 تحلیل تکمیلی هوش مصنوعی</b>

""" + ai_result

    elif AI_API_KEY:

        report += """

<i>سرویس هوش مصنوعی موقتاً پاسخ نداد.</i>

"""

    else:

        report += """

<i>تحلیل توسط موتور محاسباتی داخلی انجام شده است.
برای فعال‌کردن تحلیل AI باید API Key تنظیم شود.</i>

"""

    return report


# ==================================================
# TELEGRAM KEYBOARD
# ==================================================

def create_keyboard():

    keyboard = ReplyKeyboardMarkup(
        resize_keyboard=True
    )

    keyboard.row(
        KeyboardButton("BTCUSDT"),
        KeyboardButton("ETHUSDT")
    )

    keyboard.row(
        KeyboardButton("SOLUSDT"),
        KeyboardButton("BNBUSDT")
    )

    keyboard.row(
        KeyboardButton("XRPUSDT"),
        KeyboardButton("DOGEUSDT")
    )

    keyboard.row(
        KeyboardButton("راهنما")
    )

    return keyboard


# ==================================================
# ACCESS CONTROL
# ==================================================

def is_allowed(message):

    if not ADMIN_ID:
        return True

    return str(message.from_user.id) == ADMIN_ID


# ==================================================
# SYMBOL VALIDATION
# ==================================================

def normalize_symbol(text):

    symbol = (
        text.upper()
        .replace("/", "")
        .replace("-", "")
        .replace(" ", "")
    )

    if not symbol.endswith("USDT"):

        symbol += "USDT"

    if not symbol[:-4].isalnum() or len(symbol) > 20:

        raise ValueError("نماد نامعتبر است.")

    return symbol


# ==================================================
# START COMMAND
# ==================================================

@bot.message_handler(commands=["start", "help"])
def start(message):

    if not is_allowed(message):

        bot.reply_to(
            message,
            "دسترسی مجاز نیست."
        )

        return

    bot.send_message(

        message.chat.id,

        """
سلام رفیق! 👋

به ربات تحلیل بازار ارز دیجیتال خوش آمدی.

یک ارز انتخاب کن یا نماد آن را ارسال کن.

مثال:

BTCUSDT

ETHUSDT

SOLUSDT

تحلیل در سه تایم‌فریم انجام می‌شود.
""",

        reply_markup=create_keyboard()

    )


# ==================================================
# MESSAGE HANDLER
# ==================================================

@bot.message_handler(
    func=lambda message: True,
    content_types=["text"]
)

def handle_message(message):

    if not is_allowed(message):

        bot.reply_to(
            message,
            "دسترسی مجاز نیست."
        )

        return

    raw = message.text.strip()

    if raw == "راهنما":

        bot.reply_to(
            message,
            "نماد ارز را ارسال کن؛ مثلاً BTCUSDT"
        )

        return

    try:

        symbol = normalize_symbol(raw)

    except ValueError as e:

        bot.reply_to(message, str(e))

        return

    status = bot.reply_to(

        message,

        f"⏳ در حال تحلیل {symbol} ..."

    )

    try:

        report = run_analysis(symbol)

        if len(report) > 3900:

            report = report[:3850]

        bot.edit_message_text(

            report,

            message.chat.id,

            status.message_id,

            parse_mode="HTML",

            disable_web_page_preview=True

        )

    except requests.HTTPError as e:

        log.exception("API HTTP error")

        bot.edit_message_text(

            "خطا در دریافت اطلاعات بازار از Binance.\n"
            "ممکن است نماد پشتیبانی نشود یا API در دسترس نباشد.",

            message.chat.id,

            status.message_id

        )

    except Exception as e:

        log.exception("Analysis error")

        bot.edit_message_text(

            f"خطا در تحلیل:\n<code>{str(e)[:500]}</code>",

            message.chat.id,

            status.message_id,

            parse_mode="HTML"

        )


# ==================================================
# RUN BOT
# ==================================================

if __name__ == "__main__":

    log.info("Crypto Analyst Bot Started")

    bot.infinity_polling(
        skip_pending=True,
        timeout=30,
        long_polling_timeout=30
)
