import telebot
from telebot import types
import requests
from flask import Flask
from threading import Thread
import os
import math
import random
import re

# ==================== 🔑 تنظیمات امنیتی ====================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = 7246722315

# ==================== 🌐 وب‌سرور ====================
app = Flask('')

@app.route('/')
def home():
    return "⚡ Crypto AI Turbo is Running!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()

keep_alive()

# ==================== 🤖 راه‌اندازی ربات ====================
bot = telebot.TeleBot(BOT_TOKEN)
chat_memory = []

SYSTEM_PROMPT = (
    "تو دستیار هوشمند، فوق‌حرفه‌ای و سریع معاملاتی کریپتو هستی. "
    "پاسخ‌هایت باید به زبان فارسی، فوق‌العاده کوتاه، کاربردی، نقطه‌ای، با لحن مسلط و بدون حاشیه و مقدمه‌چینی باشد. "
    "هرگز از علامت‌های مارک‌داون مانند ** یا ### استفاده نکن. از خط‌فاصله و ایموجی استفاده کن."
)

@bot.message_handler(func=lambda m: m.from_user.id != ADMIN_ID)
def block_message(m):
    bot.reply_to(m, "⛔ این ربات شخصی است.")

@bot.callback_query_handler(func=lambda call: call.from_user.id != ADMIN_ID)
def block_callback(call):
    bot.answer_callback_query(call.id, "⛔ دسترسی غیرمجاز.", show_alert=True)

# ==================== 📐 موتور کوانت ====================
def calculate_rsi(closes, period=14):
    if len(closes) < period + 1:
        return 50.0
    deltas = [closes[i+1] - closes[i] for i in range(len(closes)-1)]
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)

def calculate_ema_series(closes, period):
    if len(closes) < period:
        return [closes[-1]] * len(closes)
    multiplier = 2 / (period + 1)
    ema = [sum(closes[:period]) / period]
    for price in closes[period:]:
        ema.append((price - ema[-1]) * multiplier + ema[-1])
    return ema

def calculate_ema(closes, period):
    return round(calculate_ema_series(closes, period)[-1], 2)

def calculate_bollinger(closes, period=20, std_dev=2):
    if len(closes) < period:
        p = closes[-1]
        return p, p, p
    slice_data = closes[-period:]
    sma = sum(slice_data) / period
    variance = sum((x - sma) ** 2 for x in slice_data) / period
    std = math.sqrt(variance)
    return round(sma + (std * std_dev), 2), round(sma, 2), round(sma - (std * std_dev), 2)

def calculate_macd(closes):
    if len(closes) < 35:
        return 0, 0, 0
    e12 = calculate_ema_series(closes, 12)
    e26 = calculate_ema_series(closes, 26)
    m_len = min(len(e12), len(e26))
    macd_line = [e12[-m_len + i] - e26[-m_len + i] for i in range(m_len)]
    sig = calculate_ema_series(macd_line, 9)
    return round(macd_line[-1], 2), round(sig[-1], 2), round(macd_line[-1] - sig[-1], 2)

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return round(highs[-1] - lows[-1], 2)
    tr_list = [max(highs[i] - lows[i], abs(highs[i] - closes[i-1]), abs(lows[i] - closes[i-1])) for i in range(1, len(closes))]
    atr = sum(tr_list[:period]) / period
    for i in range(period, len(tr_list)):
        atr = (atr * (period - 1) + tr_list[i]) / period
    return round(atr, 2)

# ==================== 📊 دریافت دیتای زنده ====================
def get_technical_data(symbol):
    try:
        clean_symbol = symbol.upper().replace("USDT", "").strip() + "USDT"
        url = f"https://api.binance.us/api/v3/klines?symbol={clean_symbol}&interval=1h&limit=220"
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6).json()

        if not isinstance(res, list) or len(res) < 50:
            return None

        closes = [float(k[4]) for k in res]
        highs = [float(k[2]) for k in res]
        lows = [float(k[3]) for k in res]

        bb_up, bb_mid, bb_low = calculate_bollinger(closes)
        macd, macd_sig, macd_hist = calculate_macd(closes)

        return {
            "symbol": clean_symbol,
            "price": closes[-1],
            "change_24h": round(((closes[-1] - closes[-24]) / closes[-24]) * 100, 2) if len(closes) >= 24 else 0,
            "rsi": calculate_rsi(closes),
            "ema20": calculate_ema(closes, 20),
            "ema50": calculate_ema(closes, 50),
            "ema200": calculate_ema(closes, 200),
            "bb_up": bb_up, "bb_mid": bb_mid, "bb_low": bb_low,
            "macd": macd, "macd_sig": macd_sig, "macd_hist": macd_hist,
            "atr": calculate_atr(highs, lows, closes),
            "sup": min(lows[-24:]),
            "res": max(highs[-24:])
        }
    except Exception:
        return None

# ==================== ⚡ موتور هوش مصنوعی توربو ====================
def query_ai_models(messages):
    # مدل‌های فوق‌سریع و سبک در اولویت
    models = ["mistral", "openai", "qwen"]
    url = "https://text.pollinations.ai/"
    
    for model_name in models:
        try:
            payload = {
                "messages": messages,
                "model": model_name,
                "seed": random.randint(100, 9999),
                "cache": False
            }
            # تایم‌اوت کوتاه برای جلوگیری از معطلی
            res = requests.post(url, json=payload, timeout=8)
            text = res.text
            
            if res.status_code == 200 and "Free limit reached" not in text and len(text.strip()) > 5:
                return text.replace("**", "").replace("###", "").replace("##", "")
        except Exception:
            continue
            
    return "⚡ سرور پرتردد است. لطفاً ۱۰ ثانیه دیگر امتحان کنید."

def ask_chat_ai(user_text):
    global chat_memory
    chat_memory.append({"role": "user", "content": user_text})
    if len(chat_memory) > 4:
        chat_memory = chat_memory[-4:]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + chat_memory
    reply = query_ai_models(messages)
    chat_memory.append({"role": "assistant", "content": reply})
    return reply

def generate_pro_analysis(d):
    prompt = f"""
دیتای ۱ ساعته {d['symbol']}:
قیمت: ${d['price']} ({d['change_24h']}%) | RSI: {d['rsi']}
EMA20: {d['ema20']} | EMA50: {d['ema50']} | EMA200: {d['ema200']}
بولینگر: سقف={d['bb_up']} / کف={d['bb_low']} | مکدی: {d['macd_hist']} | ATR: ${d['atr']}
حمایت: ${d['sup']} | مقاومت: ${d['res']}

یک تحلیل فارسی، تلگرافی، بسیار سریع و حرفه‌ای بنویس:
🔹 وضعیت روند: (۱ جمله)
🔹 وضعیت اندیکاتورها: (همپوشانی RSI و MACD)
🎯 ستاپ ورود:
- پوزیشن: [Long 🟢 / Short 🔴 / نظاره ⚪]
- نقطه ورود:
- حد ضرر:
- تارگت ۱ و ۲:
- نسبت سود به زیان:
🛡 شرط ابطال ستاپ:
"""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt}
    ]
    return query_ai_models(messages)

# ==================== 🎛 کیبوردهای شیشه‌ای ====================
def main_menu_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=3)
    markup.add(
        types.InlineKeyboardButton("🪙 بیت‌کوین", callback_data="analyze_BTC"),
        types.InlineKeyboardButton("🔷 اتریوم", callback_data="analyze_ETH"),
        types.InlineKeyboardButton("🟣 سولانا", callback_data="analyze_SOL"),
        types.InlineKeyboardButton("🟡 بایننس", callback_data="analyze_BNB"),
        types.InlineKeyboardButton("🌐 ریپل", callback_data="analyze_XRP"),
        types.InlineKeyboardButton("🐶 دوج‌کوین", callback_data="analyze_DOGE")
    )
    return markup

def action_keyboard(symbol):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔄 تحلیل مجدد", callback_data=f"analyze_{symbol}"),
        types.InlineKeyboardButton("🏠 منوی اصلی", callback_data="menu_home")
    )
    return markup

# ==================== 📩 هندلرهای تلگرام ====================
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    bot.send_message(
        message.chat.id,
        "⚡ دستیار فوق‌سریع کریپتو آنلاین است!\nیک ارز را لمس کنید یا هر سوالی دارید تایپ کنید:",
        reply_markup=main_menu_keyboard()
    )

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    if call.data == "menu_home":
        bot.edit_message_text(
            "⚡ یک ارز را انتخاب کنید یا سوال بپرسید:",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=main_menu_keyboard()
        )
        bot.answer_callback_query(call.id)
        return

    if call.data.startswith("analyze_"):
        symbol = call.data.split("_")[1]
        bot.answer_callback_query(call.id, f"⚡ تحلیل سریع {symbol}...")
        
        wait_msg = bot.send_message(call.message.chat.id, f"⚡ در حال تحلیل صاعقه‌ای {symbol}...")
        
        data = get_technical_data(symbol)
        if not data:
            bot.edit_message_text(f"❌ نماد {symbol} پیدا نشد.", chat_id=call.message.chat.id, message_id=wait_msg.message_id)
            return
            
        analysis = generate_pro_analysis(data)
        final_reply = f"💎 تحلیل زنده {data['symbol']} (1H)\n\n{analysis}"
        
        bot.edit_message_text(
            final_reply,
            chat_id=call.message.chat.id,
            message_id=wait_msg.message_id,
            reply_markup=action_keyboard(symbol)
        )

@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    text = message.text.strip()
    possible_symbol = re.sub(r'[^A-Za-z]', '', text).upper().replace("USDT", "")
    
    if len(text.split()) == 1 and 2 <= len(possible_symbol) <= 8 and not re.search(r'[\u0600-\u06FF]', text):
        wait_msg = bot.reply_to(message, f"⚡ دیتای زنده {possible_symbol}...")
        data = get_technical_data(possible_symbol)
        if data:
            analysis = generate_pro_analysis(data)
            final_reply = f"💎 تحلیل زنده {data['symbol']} (1H)\n\n{analysis}"
            bot.edit_message_text(final_reply, chat_id=message.chat.id, message_id=wait_msg.message_id, reply_markup=action_keyboard(possible_symbol))
            return
    
    bot.send_chat_action(message.chat.id, 'typing')
    reply = ask_chat_ai(text)
    bot.reply_to(message, reply)

# ==================== 🚀 استارت ====================
print("Turbo Bot is Running...")
bot.infinity_polling(timeout=15, long_polling_timeout=5)
