import telebot
from telebot import types
import requests
from flask import Flask
from threading import Thread
import os
import math

# ==================== 🔑 تنظیمات امنیتی ====================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = 7246722315

# ==================== 🌐 وب‌سرور زنده نگه داشتن سرور ====================
app = Flask('')

@app.route('/')
def home():
    return "🚀 Crypto AI Pro Bot is Live 24/7!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()

keep_alive()

# ==================== 🤖 راه‌اندازی ربات ====================
bot = telebot.TeleBot(BOT_TOKEN)

# مسدودسازی غریبه‌ها (پیام‌ها و دکمه‌ها)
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
    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    return round(upper, 4), round(sma, 4), round(lower, 4)

def calculate_macd(closes):
    if len(closes) < 35:
        return 0, 0, 0
    ema12 = calculate_ema_series(closes, 12)
    ema26 = calculate_ema_series(closes, 26)
    
    # همگام‌سازی طول سری‌ها
    min_len = min(len(ema12), len(ema26))
    macd_line = [ema12[-min_len + i] - ema26[-min_len + i] for i in range(min_len)]
    
    signal_series = calculate_ema_series(macd_line, 9)
    macd_val = macd_line[-1]
    signal_val = signal_series[-1]
    hist = macd_val - signal_val
    return round(macd_val, 4), round(signal_val, 4), round(hist, 4)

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
        volumes = [float(k[5]) for k in res]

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
            "resistance": max(highs[-24:]),
            "vol_24h": round(sum(volumes[-24:]), 2)
        }
    except Exception as e:
        print(f"Data Fetch Error: {e}")
        return None

# ==================== 🧠 هوش مصنوعی ارشد تریدینگ ====================
def ask_ai(prompt):
    try:
        url = "https://text.pollinations.ai/"
        payload = {"messages": [{"role": "user", "content": prompt}]}
        res = requests.post(url, json=payload, timeout=40)
        # پاکسازی مارک‌داون اضافی برای زیبایی در تلگرام
        clean_text = res.text.replace("**", "").replace("###", "").replace("##", "")
        return clean_text
    except Exception:
        return "⚠️ در حال حاضر ارتباط با موتور هوش مصنوعی برقرار نشد، مجدداً تلاش کنید."

def generate_pro_analysis(d):
    prompt = f"""
تو یک تحلیل‌گر ارشد و تریدر سبک پرایس‌اکشن و کمیتی (Quantitative) هستی.
داده‌های تکنیکال ۱ ساعته برای {d['symbol']} به این شرح است:

- قیمت لحظه‌ای: ${d['price']} (تغییر ۲۴ ساعته: {d['change_24h']}%)
- شاخص RSI(14): {d['rsi']}
- میانگین‌های متحرک: EMA20={d['ema20']} | EMA50={d['ema50']} | EMA200={d['ema200']}
- باندهای بولینگر: سقف={d['bb_upper']} | میانه={d['bb_middle']} | کف={d['bb_lower']}
- مکدی (MACD): خط={d['macd']} | سیگنال={d['macd_signal']} | هیستوگرام={d['macd_hist']}
- شاخص نوسان ATR(14): ${d['atr']}
- حمایت ۲۴ ساعته: ${d['support']}
- مقاومت ۲۴ ساعته: ${d['resistance']}

وظیفه تو: یک تحلیل فوق‌العاده دقیق، حرفه‌ای، واقع‌گرایانه و ساختاریافته به زبان فارسی بنویس شامل بخش‌های زیر:

📊 ۱. وضعیت ساختار بازار و سنتیمنت:
(توضیح کوتاه موقعیت قیمت نسبت به EMAها، باندهای بولینگر و قدرت روند)

⚡ ۲. هم‌پوشانی اندیکاتورها (Confluence):
(سیگنال ترکیبی RSI + MACD + مومنتوم)

🎯 ۳. سناریوی معاملاتی با بالاترین شانس (Trade Setup):
- نوع پوزیشن پیشنهادی: [Long 🟢 / Short 🔴 / صبر و نظاره ⚪]
- ناحیه ورود بهینه (Entry Zone):
- حد ضرر دقیق و منطقی (Stop Loss بر اساس ATR/حمایت/مقاومت):
- تارگت ۱ (ریسک‌فری):
- تارگت ۲ (اصلی):
- نسبت سود به ریسک (Risk to Reward):

🛡 ۴. نکته حیاتی مدیریت ریسک:
(یک جمله درباره شرط بی‌اعتباری این تحلیل)

لحن رسمی، قاطع و تمیز باشد. از عبارات مبهم بپرهیز.
"""
    return ask_ai(prompt)

# ==================== 🎛 کیبوردهای شیشه‌ای مدرن ====================
def main_menu_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=3)
    btn_btc = types.InlineKeyboardButton("🪙 بیت‌کوین (BTC)", callback_data="analyze_BTC")
    btn_eth = types.InlineKeyboardButton("🔷 اتریوم (ETH)", callback_data="analyze_ETH")
    btn_sol = types.InlineKeyboardButton("🟣 سولانا (SOL)", callback_data="analyze_SOL")
    
    btn_bnb = types.InlineKeyboardButton("🟡 بایننس (BNB)", callback_data="analyze_BNB")
    btn_xrp = types.InlineKeyboardButton("🌐 ریپل (XRP)", callback_data="analyze_XRP")
    btn_doge = types.InlineKeyboardButton("🐶 دوج‌کوین (DOGE)", callback_data="analyze_DOGE")
    
    btn_ada = types.InlineKeyboardButton("🔵 کاردانو (ADA)", callback_data="analyze_ADA")
    btn_avax = types.InlineKeyboardButton("🔺 آوالانچ (AVAX)", callback_data="analyze_AVAX")
    btn_near = types.InlineKeyboardButton("🟢 نیر (NEAR)", callback_data="analyze_NEAR")

    markup.add(btn_btc, btn_eth, btn_sol)
    markup.add(btn_bnb, btn_xrp, btn_doge)
    markup.add(btn_ada, btn_avax, btn_near)
    return markup

def action_keyboard(symbol):
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn_refresh = types.InlineKeyboardButton("🔄 تحلیل مجدد", callback_data=f"analyze_{symbol}")
    btn_menu = types.InlineKeyboardButton("🏠 منوی ارزها", callback_data="menu_home")
    markup.add(btn_refresh, btn_menu)
    return markup

# ==================== 📩 هندلرهای پیام و تعامل ====================
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    welcome_text = (
        "💎 سلام رئیس! به دستیار فوق‌هوشمند ترید خوش آمدید.\n\n"
        "⚡ سرور ابری ۲۴ ساعته فعال و متصل به صرافی است.\n"
        "یک ارز را از دکمه‌های زیر انتخاب کنید یا نماد دلخواهتان را تایپ کنید (مثلاً PEPE یا LINK):"
    )
    bot.send_message(message.chat.id, welcome_text, reply_markup=main_menu_keyboard())

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    if call.data == "menu_home":
        bot.edit_message_text(
            "💎 منوی اصلی تحلیل کریپتو:\nارز مورد نظر را انتخاب کنید:",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=main_menu_keyboard()
        )
        bot.answer_callback_query(call.id)
        return

    if call.data.startswith("analyze_"):
        symbol = call.data.split("_")[1]
        bot.answer_callback_query(call.id, f"در حال تحلیل عمیق {symbol}...")
        
        wait_msg = bot.send_message(
            call.message.chat.id,
            f"⏳ در حال استخراج دیتای ۳۰۰ کندل، محاسبه اندیکاتورها (MACD, Bollinger, RSI, ATR) و پردازش با هوش مصنوعی برای {symbol}..."
        )
        
        data = get_technical_data(symbol)
        if not data:
            bot.edit_message_text(f"❌ نماد {symbol} در صرافی معتبر یافت نشد.", chat_id=call.message.chat.id, message_id=wait_msg.message_id)
            return
            
        analysis = generate_pro_analysis(data)
        final_reply = f"💎 تحلیل پیشرفته {data['symbol']} (تایم‌فریم 1H)\n\n{analysis}"
        
        bot.edit_message_text(
            final_reply,
            chat_id=call.message.chat.id,
            message_id=wait_msg.message_id,
            reply_markup=action_keyboard(symbol)
        )

@bot.message_handler(func=lambda msg: True)
def handle_custom_text(message):
    symbol = message.text.strip().upper().replace("USDT", "")
    wait_msg = bot.reply_to(
        message,
        f"⏳ در حال پردازش {symbol} با موتور کوانت و هوش مصنوعی..."
    )
    
    data = get_technical_data(symbol)
    if not data:
        bot.edit_message_text(
            f"❌ نماد '{symbol}' پیدا نشد. لطفاً نماد انگلیسی صحیح را ارسال کنید (مثلاً BTC یا ETH).",
            chat_id=message.chat.id,
            message_id=wait_msg.message_id
        )
        return

    analysis = generate_pro_analysis(data)
    final_reply = f"💎 تحلیل پیشرفته {data['symbol']} (تایم‌فریم 1H)\n\n{analysis}"
    
    bot.edit_message_text(
        final_reply,
        chat_id=message.chat.id,
        message_id=wait_msg.message_id,
        reply_markup=action_keyboard(symbol)
    )

# ==================== 🚀 استارت ربات ====================
print("Pro Bot started successfully...")
bot.infinity_polling(timeout=20, long_polling_timeout=10)
