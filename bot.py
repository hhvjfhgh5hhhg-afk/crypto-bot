import telebot
import requests
import urllib.parse
from flask import Flask
from threading import Thread
import os

# ================= 🔑 تنظیمات توکن شما =================
BOT_TOKEN =os.environ["BOT_TOKEN"]

# وب‌سرور داخلی برای زنده نگه داشتن ربات در سرور ابری
app = Flask('')

@app.route('/')
def home():
    return "🚀 Bot is Alive 24/7!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()
# ========================================================

bot = telebot.TeleBot(BOT_TOKEN)
@bot.message_handler(func=lambda m: m.from_user.id != 7246722315)
def block(m):
    bot.reply_to(m, "⛔ این ربات شخصی است.")

def calculate_rsi(closes, period=14):
    deltas = [closes[i+1] - closes[i] for i in range(len(closes)-1)]
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0: return 100
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)

def calculate_ema(closes, period):
    multiplier = 2 / (period + 1)
    ema = sum(closes[:period]) / period
    for price in closes[period:]:
        ema = (price - ema) * multiplier + ema
    return round(ema, 4)

def get_technical_data(symbol):
    try:
        symbol = symbol.upper() + "USDT"
        url = f"https://api.binance.us/api/v3/klines?symbol={symbol}&interval=1h&limit=100"
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=headers, timeout=15).json()
        closes = [float(k[4]) for k in res]
        highs = [float(k[2]) for k in res]
        lows = [float(k[3]) for k in res]
        return {
            "price": closes[-1],
            "rsi": calculate_rsi(closes),
            "ema20": calculate_ema(closes, 20),
            "ema50": calculate_ema(closes, 50),
            "ema200": calculate_ema(closes, 200),
            "support": min(lows[-20:]),
            "resistance": max(highs[-20:])
        }
    except Exception as e:
        return None
def ask_ai(prompt):
    try:
        url = "https://text.pollinations.ai/"
        payload = {"messages": [{"role": "user", "content": prompt}]}
        res = requests.post(url, json=payload, timeout=35)
        return res.text.replace("**", "").replace("###", "")
    except Exception:
        return "⚠️ در حال حاضر ارتباط با هوش مصنوعی برقرار نشد، مجدداً تلاش کنید."


@bot.message_handler(commands=['start'])
def start(message):
    text = (
        "🤖 سلام رئیس! ربات ابری ۲۴ ساعته فعال است.\n\n"
        "📌 نماد ارز رو برام بفرست:\n"
        "👈 مثلا بفرست: BTC یا ETH یا SOL"
    )
    bot.reply_to(message, text)

@bot.message_handler(func=lambda msg: True)
def analyze(message):
    coin = message.text.replace('/', '').strip().upper()
    status = bot.reply_to(message, f"🔍 در حال تحلیل داده‌های {coin}...")
    data = get_technical_data(coin)
    if not data:
        bot.edit_message_text("❌ خطا! نماد ارز پیدا نشد.", message.chat.id, status.message_id)
        return

    prompt = f"""
    ارز: {coin}
    قیمت: {data['price']}
    شاخص RSI: {data['rsi']}
    میانگین EMA20: {data['ema20']}
    میانگین EMA50: {data['ema50']}
    میانگین EMA200: {data['ema200']}
    حمایت: {data['support']}
    مقاومت: {data['resistance']}

    یک تحلیل حرفه‌ای به زبان فارسی بنویس شامل:
    1- روند فعلی
    2- سیگنال (Long / Short / صبر)
    3- نقطه ورود، حد ضرر، تارگت سود
    """
    try:
        ai_response = ask_ai(prompt)
        final_text = f"💎 تحلیل تکنیکال ارز {coin}\nقیمت لحظه‌ای: {data['price']}$\n\n" + ai_response
        bot.edit_message_text(final_text, message.chat.id, status.message_id)
    except Exception as e:
        bot.edit_message_text("❌ سرور هوش مصنوعی پاسخ نداد، دوباره بفرستید.", message.chat.id, status.message_id)

keep_alive()
print("🚀 ربات ابری با موفقیت روشن شد...")
bot.infinity_polling(timeout=60, long_polling_timeout=60)
