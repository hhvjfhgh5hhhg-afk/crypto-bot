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

# ==================== 🌐 وب‌سرور زنده نگه داشتن سرور ====================
app = Flask('')

@app.route('/')
def home():
    return "🚀 Crypto AI Pro Mentor is Live 24/7!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()

keep_alive()

# ==================== 🤖 راه‌اندازی ربات ====================
bot = telebot.TeleBot(BOT_TOKEN)

# حافظه چت دستیار (نگه‌داری ۵ مکالمه آخر)
chat_memory = []

SYSTEM_PROMPT = (
    "شما یک دستیار هوشمند و ارشد معاملاتی (Senior Crypto Trader & Price Action Mentor) هستید. "
    "نام شما 'دستیار هوشمند کریپتو' است. بسیار مسلط، واقع‌بین، علمی و با لحنی حرفه‌ای اما صمیمی پاسخ می‌دهید. "
    "در مورد مفاهیم تکنیکال، مدیریت ریسک و سرمایه، روانشناسی ترید و اقتصاد کلان پاسخ‌های کاربردی و بدون حاشیه می‌دهید. "
    "از استفاده از کاراکترهای مارک‌داون مانند ** یا ### به شدت خودداری کنید و از ایموجی‌های منظم و فاصله‌بندی زیبا استفاده کنید."
)

# مسدودسازی افراد غریبه
@bot.message_handler(func=lambda m: m.from_user.id != ADMIN_ID)
def block_message(m):
    bot.reply_to(m, "⛔ این ربات شخصی است و دسترسی عمومی ندارد.")

@bot.callback_query_handler(func=lambda call: call.from_user.id != ADMIN_ID)
def block_callback(call):
    bot.answer_callback_query(call.id, "⛔ دسترسی غیرمجاز.", show_alert=True)

# ==================== 📐 موتور محاسبات تکنیکال ====================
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
    series = calculate_ema_series(closes, period)
    return round(series[-1], 4)

def calculate_bollinger(closes, period=20, std_dev=2):
    if len(closes) < period:
        p = closes[-1]
        return p, p, p
    slice_data = closes[-period:]
    sma = sum(slice_data) / period
    variance = sum((x - sma) ** 2 for x in slice_data) / period
    std = math.sqrt(variance)
    return round(sma + (std * std_dev), 4), round(sma, 4), round(sma - (std * std_dev), 4)

def calculate_macd(closes):
    if len(closes) < 35:
        return 0, 0, 0
    ema12 = calculate_ema_series(closes, 12)
    ema26 = calculate_ema_series(closes, 26)
    min_len = min(len(ema12), len(ema26))
    macd_line = [ema12[-min_len + i] - ema26[-min_len + i] for i in range(min_len)]
    signal_series = calculate_ema_series(macd_line, 9)
    macd_val = macd_line[-1]
    signal_val = signal_series[-1]
    return round(macd_val, 4), round(signal_val, 4), round(macd_val - signal_val, 4)

def calculate_atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return round(highs[-1] - lows[-1], 4)
    tr_list = []
    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i-1]),
            abs(lows[i] - closes[i-1])
        )
        tr_list.append(tr)
    atr = sum(tr_list[:period]) / period
    for i in range(period, len(tr_list)):
        atr = (atr * (period - 1) + tr_list[i]) / period
    return round(atr, 4)

# ==================== 📊 دریافت دیتای زنده صرافی ====================
def get_technical_data(symbol):
    try:
        clean_symbol = symbol.upper().replace("USDT", "").strip() + "USDT"
        url = f"https://api.binance.us/api/v3/klines?symbol={clean_symbol}&interval=1h&limit=250"
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=headers, timeout=12).json()

        if not isinstance(res, list) or len(res) < 50:
            return None

        closes = [float(k[4]) for k in res]
        highs = [float(k[2]) for k in res]
        lows = [float(k[3]) for k in res]

        bb_up, bb_mid, bb_low = calculate_bollinger(closes, 20, 2)
        macd, macd_sig, macd_hist = calculate_macd(closes)

        return {
            "symbol": clean_symbol,
            "price": closes[-1],
            "change_24h": round(((closes[-1] - closes[-24]) / closes[-24]) * 100, 2) if len(closes) >= 24 else 0,
            "rsi": calculate_rsi(closes),
            "ema20": calculate_ema(closes, 20),
            "ema50": calculate_ema(closes, 50),
            "ema200": calculate_ema(closes, 200),
            "bb_upper": bb_up,
            "bb_middle": bb_mid,
            "bb_lower": bb_low,
            "macd": macd,
            "macd_signal": macd_sig,
            "macd_hist": macd_hist,
            "atr": calculate_atr(highs, lows, closes),
            "support": min(lows[-24:]),
            "resistance": max(highs[-24:])
        }
    except Exception as e:
        print(f"Data Fetch Error: {e}")
        return None

# ==================== 🧠 موتور هوش مصنوعی با قابلیت چرخش مدل ====================
def query_ai_models(messages):
    models = ["openai", "mistral", "qwen", "deepseek"]
    url = "https://text.pollinations.ai/"
    
    for model_name in models:
        try:
            payload = {
                "messages": messages,
                "model": model_name,
                "seed": random.randint(1000, 99999)
            }
            res = requests.post(url, json=payload, timeout=25)
            text = res.text
            
            # بررسی اینکه پاسخ معتبر باشد و محدودیت نداده باشد
            if res.status_code == 200 and "Free limit reached" not in text and len(text.strip()) > 5:
                clean = text.replace("**", "").replace("###", "").replace("##", "")
                return clean
        except Exception:
            continue
            
    return "⏳ سرور هوش مصنوعی لحظاتی ترافیک بالایی دارد. لطفاً ۲۰ ثانیه دیگر دوباره پیام دهید."

def ask_chat_ai(user_text):
    global chat_memory
    chat_memory.append({"role": "user", "content": user_text})
    if len(chat_memory) > 8:
        chat_memory = chat_memory[-8:]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + chat_memory
    reply = query_ai_models(messages)
    
    chat_memory.append({"role": "assistant", "content": reply})
    return reply

def generate_pro_analysis(d):
    prompt = f"""
داده‌های تکنیکال ۱ ساعته برای {d['symbol']}:
قیمت: ${d['price']} | تغییر: {d['change_24h']}% | RSI: {d['rsi']}
EMA20: {d['ema20']} | EMA50: {d['ema50']} | EMA200: {d['ema200']}
باندهای بولینگر: سقف={d['bb_upper']} | میانه={d['bb_middle']} | کف={d['bb_lower']}
مکدی: خط={d['macd']} | سیگنال={d['macd_signal']} | هیستوگرام={d['macd_hist']}
ATR: ${d['atr']} | حمایت: ${d['support']} | مقاومت: ${d['resistance']}

وظیفه: تحلیل تکنیکال دقیق فارسی شامل:
📊 ۱. ساختار بازار و قدرت روند
⚡ ۲. هم‌پوشانی اندیکاتورها (RSI + بولینگر + MACD)
🎯 ۳. سناریوی معاملاتی (پوزیشن پیشنهادی، ورود بهینه، حد ضرر منطقی، تارگت ۱ و ۲، ریسک به ریوارد)
🛡 ۴. نکته حیاتی مدیریت ریسک و شرط ابطال
"""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt}
    ]
    return query_ai_models(messages)

# ==================== 🎛 کیبوردهای شیشه‌ای مدرن ====================
def main_menu_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=3)
    markup.add(
        types.InlineKeyboardButton("🪙 بیت‌کوین", callback_data="analyze_BTC"),
        types.InlineKeyboardButton("🔷 اتریوم", callback_data="analyze_ETH"),
        types.InlineKeyboardButton("🟣 سولانا", callback_data="analyze_SOL")
    )
    markup.add(
        types.InlineKeyboardButton("🟡 بایننس", callback_data="analyze_BNB"),
        types.InlineKeyboardButton("🌐 ریپل", callback_data="analyze_XRP"),
        types.InlineKeyboardButton("🐶 دوج‌کوین", callback_data="analyze_DOGE")
    )
    markup.add(
        types.InlineKeyboardButton("🔵 کاردانو", callback_data="analyze_ADA"),
        types.InlineKeyboardButton("🔺 آوالانچ", callback_data="analyze_AVAX"),
        types.InlineKeyboardButton("🟢 نیر", callback_data="analyze_NEAR")
    )
    markup.add(
        types.InlineKeyboardButton("🗑 پاکسازی حافظه چت", callback_data="clear_memory")
    )
    return markup

def action_keyboard(symbol):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔄 تحلیل مجدد", callback_data=f"analyze_{symbol}"),
        types.InlineKeyboardButton("🏠 منوی اصلی", callback_data="menu_home")
    )
    return markup

# ==================== 📩 هندلرهای پیام و تعامل ====================
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    welcome_text = (
        "💎 سلام رئیس! به دستیار اختصاصی تریدینگ و هوش مصنوعی خوش آمدید.\n\n"
        "من دو قابلیت هم‌زمان دارم:\n"
        "۱. برای تحلیل چارت: نام ارز را بفرستید یا از دکمه‌های زیر انتخاب کنید.\n"
        "۲. برای مشاوره و گپ ترید: هر سوال یا ابهامی دارید را همین‌جا مثل یک چت معمولی بپرسید!"
    )
    bot.send_message(message.chat.id, welcome_text, reply_markup=main_menu_keyboard())

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    global chat_memory
    if call.data == "menu_home":
        bot.edit_message_text(
            "💎 منوی اصلی تحلیل کریپتو:\nارز مورد نظر را انتخاب کنید یا سوالتان را بپرسید:",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=main_menu_keyboard()
        )
        bot.answer_callback_query(call.id)
        return

    if call.data == "clear_memory":
        chat_memory = []
        bot.answer_callback_query(call.id, "🧹 حافظه چت پاکسازی شد.", show_alert=True)
        return

    if call.data.startswith("analyze_"):
        symbol = call.data.split("_")[1]
        bot.answer_callback_query(call.id, f"در حال تحلیل عمیق {symbol}...")
        
        wait_msg = bot.send_message(
            call.message.chat.id,
            f"⏳ در حال استخراج دیتای ۲۵۰ کندل، محاسبه اندیکاتورها و تحلیل هوشمند برای {symbol}..."
        )
        
        data = get_technical_data(symbol)
        if not data:
            bot.edit_message_text(f"❌ نماد {symbol} در صرافی یافت نشد.", chat_id=call.message.chat.id, message_id=wait_msg.message_id)
            return
            
        analysis = generate_pro_analysis(data)
        final_reply = f"💎 تحلیل پیشرفته {data['symbol']} (تایم‌فریم 1H)\n\n{analysis}"
        
        bot.edit_message_text(
            final_reply,
            chat_id=call.message.chat.id,
            message_id=wait_msg.message_id,
            reply_markup=action_keyboard(symbol)
        )

# تشخیص خودکار: تحلیل یا چت؟
@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    text = message.text.strip()
    
    # اگر متن کاربر فقط یک کلمه انگلیسی ۲ تا ۷ حرفی باشد، به عنوان نماد ارزی بررسی کن
    possible_symbol = re.sub(r'[^A-Za-z]', '', text).upper().replace("USDT", "")
    
    if len(text.split()) == 1 and 2 <= len(possible_symbol) <= 8 and not re.search(r'[\u0600-\u06FF]', text):
        wait_msg = bot.reply_to(message, f"⏳ در حال استخراج دیتای {possible_symbol} و تحلیل تکنیکال...")
        data = get_technical_data(possible_symbol)
        if data:
            analysis = generate_pro_analysis(data)
            final_reply = f"💎 تحلیل پیشرفته {data['symbol']} (تایم‌فریم 1H)\n\n{analysis}"
            bot.edit_message_text(
                final_reply,
                chat_id=message.chat.id,
                message_id=wait_msg.message_id,
                reply_markup=action_keyboard(possible_symbol)
            )
            return
    
    # اگر نماد نبود، یعنی کاربر دارد سوال می‌پرسد یا چت می‌کند:
    bot.send_chat_action(message.chat.id, 'typing')
    wait_msg = bot.reply_to(message, "💭 در حال اندیشیدن...")
    reply = ask_chat_ai(text)
    bot.edit_message_text(reply, chat_id=message.chat.id, message_id=wait_msg.message_id)

# ==================== 🚀 استارت ربات ====================
print("Pro Mentor Bot is running...")
bot.infinity_polling(timeout=20, long_polling_timeout=10)
