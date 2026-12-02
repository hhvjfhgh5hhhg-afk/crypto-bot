import telebot
from telebot import types
import requests
from flask import Flask
from threading import Thread
import os
import math
import re

# ==================== 🔑 تنظیمات امنیتی ====================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = 7246722315

# ==================== 🌐 وب‌سرور ====================
app = Flask('')

@app.route('/')
def home():
    return "🦅 Beast Quantitative Institutional Crypto Engine is Live!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()

keep_alive()

# ==================== 🤖 راه‌اندازی ربات ====================
bot = telebot.TeleBot(BOT_TOKEN)

@bot.message_handler(func=lambda m: m.from_user.id != ADMIN_ID)
def block_message(m):
    bot.reply_to(m, "⛔ این ربات شخصی و اختصاصی است.")

@bot.callback_query_handler(func=lambda call: call.from_user.id != ADMIN_ID)
def block_callback(call):
    bot.answer_callback_query(call.id, "⛔ دسترسی غیرمجاز.", show_alert=True)

# ==================== 📐 جعبه‌ابزار محاسبات کوانت ====================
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

def detect_fvg(highs, lows):
    # تشخیص شکاف ارزش منصفانه (Fair Value Gap) در کندل‌های اخیر
    if len(highs) < 3:
        return "نامشخص"
    # Bullish FVG: Low of candle 0 > High of candle 2
    if lows[-1] > highs[-3]:
        return f"شکاف صعودی (Bullish FVG) در محدوده ${highs[-3]} تا ${lows[-1]}"
    # Bearish FVG: High of candle 0 < Low of candle 2
    if highs[-1] < lows[-3]:
        return f"شکاف نزولی (Bearish FVG) در محدوده ${highs[-1]} تا ${lows[-3]}"
    return "خنثی / پر شده"

# ==================== 📊 جمع‌آوری دیتای مولتی‌تایم‌فریم و ماکرو ====================
def fetch_klines(symbol, interval, limit):
    url = f"https://api.binance.us/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
    return requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10).json()

def get_fear_and_greed():
    try:
        res = requests.get("https://api.alternative.me/fng/?limit=1", timeout=5).json()
        val = res['data'][0]['value']
        status = res['data'][0]['value_classification']
        return f"{val}/100 ({status})"
    except Exception:
        return "نامشخص"

def get_monster_technical_data(symbol):
    try:
        clean_symbol = symbol.upper().replace("USDT", "").strip() + "USDT"
        
        # 1. دیتای تایم‌فریم 1H
        res_1h = fetch_klines(clean_symbol, "1h", 200)
        # 2. دیتای تایم‌فریم 4H
        res_4h = fetch_klines(clean_symbol, "4h", 100)
        # 3. دیتای تایم‌فریم 1D
        res_1d = fetch_klines(clean_symbol, "1d", 40)
        
        if not isinstance(res_1h, list) or len(res_1h) < 50:
            return None

        # استخراج 1H
        closes_1h = [float(k[4]) for k in res_1h]
        highs_1h = [float(k[2]) for k in res_1h]
        lows_1h = [float(k[3]) for k in res_1h]
        vols_1h = [float(k[5]) for k in res_1h]

        # استخراج 4H و 1D
        closes_4h = [float(k[4]) for k in res_4h]
        closes_1d = [float(k[4]) for k in res_1d]

        price = closes_1h[-1]
        
        # فیبوناچی از سقف و کف اخیر (۵۰ کندل اخیر)
        recent_high = max(highs_1h[-50:])
        recent_low = min(lows_1h[-50:])
        diff = recent_high - recent_low
        fib_618 = round(recent_high - (diff * 0.618), 2)
        fib_382 = round(recent_high - (diff * 0.382), 2)

        # پیوت پوینت‌های کلاسیک
        h_prev = highs_1h[-2]
        l_prev = lows_1h[-2]
        c_prev = closes_1h[-2]
        pivot = (h_prev + l_prev + c_prev) / 3
        r1 = round((2 * pivot) - l_prev, 2)
        s1 = round((2 * pivot) - h_prev, 2)

        # آنالیز حجم: مقایسه کندل آخر با میانگین ۲۰ کندل
        avg_vol = sum(vols_1h[-20:]) / 20
        vol_spike = round(vols_1h[-1] / avg_vol, 2) if avg_vol > 0 else 1.0

        bb_up, bb_mid, bb_low = calculate_bollinger(closes_1h)
        macd, macd_sig, macd_hist = calculate_macd(closes_1h)

        return {
            "symbol": clean_symbol,
            "price": price,
            "change_24h": round(((price - closes_1h[-24]) / closes_1h[-24]) * 100, 2) if len(closes_1h) >= 24 else 0,
            "fng": get_fear_and_greed(),
            
            # روند در ۳ تایم فریم
            "trend_1d": "صعودی 🟢" if closes_1d[-1] > calculate_ema(closes_1d, 20) else "نزولی 🔴",
            "trend_4h": "صعودی 🟢" if closes_4h[-1] > calculate_ema(closes_4h, 50) else "نزولی 🔴",
            "trend_1h": "صعودی 🟢" if price > calculate_ema(closes_1h, 20) else "نزولی 🔴",
            
            # اندیکاتورها 1H
            "rsi_1h": calculate_rsi(closes_1h),
            "rsi_4h": calculate_rsi(closes_4h),
            "ema20": calculate_ema(closes_1h, 20),
            "ema50": calculate_ema(closes_1h, 50),
            "ema200": calculate_ema(closes_1h, 200),
            "bb_up": bb_up, "bb_mid": bb_mid, "bb_low": bb_low,
            "macd_hist": macd_hist,
            "atr": calculate_atr(highs_1h, lows_1h, closes_1h),
            
            # داده‌های اسمارت‌مانی و پیوت
            "fvg": detect_fvg(highs_1h, lows_1h),
            "fib_618": fib_618,
            "fib_382": fib_382,
            "pivot": round(pivot, 2),
            "r1": r1, "s1": s1,
            "sup_24h": min(lows_1h[-24:]),
            "res_24h": max(highs_1h[-24:]),
            "vol_spike": vol_spike
        }
    except Exception as e:
        print(f"Data Pipeline Error: {e}")
        return None

# ==================== 🧠 موتور هوش مصنوعی ارشد هج‌فاند ====================
def query_institutional_ai(data):
    prompt = f"""
تو مدیر ارشد تحلیل و معاملات کمیتی (Head of Quantitative Trading & SMC Analyst) در یک صندوق سرمایه‌گذاری تهاجمی وال‌استریت هستی.
وظیفه داری یک گزارش کالبدشکافی فوق‌العاده عمیق، قاطع، برنده و سنگین به زبان فارسی برای {data['symbol']} صادر کنی.

📊 ماتریس داده‌های زنده و چندبعدی:
- قیمت لحظه‌ای: ${data['price']} (تغییر ۲۴ ساعته: {data['change_24h']}%)
- سنتیمنت کلان کریپتو (Fear & Greed): {data['fng']}
- ساختار روند مولتی‌تایم‌فریم (MTF): روزانه={data['trend_1d']} | ۴ ساعته={data['trend_4h']} | ۱ ساعته={data['trend_1h']}
- مومنتوم RSI: تایم ۱ ساعته={data['rsi_1h']} | تایم ۴ ساعته={data['rsi_4h']}
- میانگین‌ها: EMA20={data['ema20']} | EMA50={data['ema50']} | EMA200={data['ema200']}
- نوسان و هیستوگرام: ATR=${data['atr']} | MACD Hist={data['macd_hist']} | باندهای بولینگر=[کف:{data['bb_low']} | سقف:{data['bb_up']}]
- حجم مارکت: ضریب جهش حجم کندل اخیر={data['vol_spike']}x برابر میانگین
- پول هوشمند (SMC): {data['fvg']}
- سطوح طلایی فیبوناچی: فیبو 0.618=${data['fib_618']} | فیبو 0.382=${data['fib_382']}
- سطوح کلیدی: پیوت={data['pivot']} | حمایت S1=${data['s1']} | مقاومت R1=${data['r1']} | کف ۲۴ساعته=${data['sup_24h']} | سقف ۲۴ساعته=${data['res_24h']}

📌 ساختار گزارش باید دقیقاً شامل این ۵ بخش به شدت حرفه‌ای باشد (بدون هرگونه کاراکتر ** یا ###):

🧭 ۱. تحلیل مولتی‌تایم‌فریم و سنتیمنت کلان:
(بررسی هم‌راستایی تایم‌فریم‌های 1D/4H/1H و وضعیت شاخص ترس و طمع)

⚡ ۲. کالبدشکافی اسمارت‌مانی (SMC) و جریان سفارشات:
(تحلیل نقدینگی، FVG، رفتار حجم و واکنش به سطوح طلایی فیبوناچی)

🔬 ۳. هم‌پوشانی فنی اندیکاتورها (Confluence Matrix):
(بررسی دقیق قدرت خریدار/فروشنده با ترکیب RSI مولتی، مکدی و باندهای بولینگر)

🎯 ۴. ستاپ معاملاتی فوق‌دقیق و با بالاترین احتمال برد (High-Probability Setup):
• نوع معامله: [Long 🟢 / Short 🔴 / بدون پوزیشن و نظاره ⚪]
• پله‌های ورود دقیق (Entry Triggers):
• حد ضرر قطعی و استراتژیک (Hard Stop Loss):
• تارگت اول (سیو سود ۵۰٪ + ریسک‌فری):
• تارگت دوم (هدف منطقی ساختار):
• تارگت سوم (تارگت جهش نهایی):
• نسبت سود به زیان (Risk to Reward):
• اهرم (Leverage) مجاز بر اساس ATR:

🛡 ۵. شروط بی‌اعتباری ستاپ (Invalidation Level):
(شکست دقیق کدام سطح باعث باطل شدن کامل این تحلیل می‌شود)

لحن تحلیل باید بی‌رحمانه دقیق، علمی، دارای اعداد شفاف و کاملاً آماده برای ورود به معامله باشد.
"""

    url = "https://text.pollinations.ai/"
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "model": "mistral",
        "seed": 777
    }
    
    try:
        res = requests.post(url, json=payload, timeout=40)
        clean = res.text.replace("**", "").replace("###", "").replace("##", "")
        return clean
    except Exception:
        # در صورت تایم‌اوت، با مدل پشتیبان فراخوانی می‌شود
        try:
            payload["model"] = "openai"
            res = requests.post(url, json=payload, timeout=35)
            return res.text.replace("**", "").replace("###", "").replace("##", "")
        except Exception:
            return "⚠️ ارتباط با موتور هوش مصنوعی برقرار نشد، چند لحظه بعد مجدداً دکمه را بزنید."

# ==================== 🎛 کیبوردهای شیشه‌ای مدرن ====================
def main_menu_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=3)
    markup.add(
        types.InlineKeyboardButton("🪙 بیت‌کوین (BTC)", callback_data="analyze_BTC"),
        types.InlineKeyboardButton("🔷 اتریوم (ETH)", callback_data="analyze_ETH"),
        types.InlineKeyboardButton("🟣 سولانا (SOL)", callback_data="analyze_SOL"),
        types.InlineKeyboardButton("🟡 بایننس (BNB)", callback_data="analyze_BNB"),
        types.InlineKeyboardButton("🌐 ریپل (XRP)", callback_data="analyze_XRP"),
        types.InlineKeyboardButton("🐶 دوج‌کوین (DOGE)", callback_data="analyze_DOGE")
    )
    return markup

def action_keyboard(symbol):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🔄 تحلیل مجدد با دیتای زنده", callback_data=f"analyze_{symbol}"),
        types.InlineKeyboardButton("🏠 منوی اصلی ارزها", callback_data="menu_home")
    )
    return markup

# ==================== 📩 هندلرهای تلگرام ====================
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    welcome_text = (
        "🦅 ابر دستیار کوانت و پرایس‌اکشن وال‌استریت فعال است!\n\n"
        "این سیستم مستقیماً به ۳ تایم‌فریم بایننس، شاخص ترس و طمع، داده‌های اسمارت‌مانی (SMC) و سطوح طلایی فیبوناچی متصل است.\n\n"
        "یک ارز را انتخاب کنید یا نماد مورد نظرتان را بفرستید (مثلاً BTC یا SUI یا PEPE):"
    )
    bot.send_message(message.chat.id, welcome_text, reply_markup=main_menu_keyboard())

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    if call.data == "menu_home":
        bot.edit_message_text(
            "🦅 منوی اصلی تحلیل سنگین کریپتو:\nارز مورد نظر را انتخاب کنید:",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=main_menu_keyboard()
        )
        bot.answer_callback_query(call.id)
        return

    if call.data.startswith("analyze_"):
        symbol = call.data.split("_")[1]
        bot.answer_callback_query(call.id, f"در حال اجرای اسکن کامل {symbol}...")
        
        wait_msg = bot.send_message(
            call.message.chat.id,
            f"⏳ در حال اسکن هم‌زمان ۳ تایم‌فریم (1D, 4H, 1H)، شاخص ترس و طمع، سطوح فیبوناچی و جریان سفارشات برای {symbol}..."
        )
        
        data = get_monster_technical_data(symbol)
        if not data:
            bot.edit_message_text(f"❌ نماد {symbol} در صرافی بایننس یافت نشد.", chat_id=call.message.chat.id, message_id=wait_msg.message_id)
            return
            
        analysis = query_institutional_ai(data)
        final_reply = f"🦅 گزارش کالبدشکافی نهادی {data['symbol']}\n\n{analysis}"
        
        bot.edit_message_text(
            final_reply,
            chat_id=call.message.chat.id,
            message_id=wait_msg.message_id,
            reply_markup=action_keyboard(symbol)
        )

@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    text = message.text.strip().upper().replace("USDT", "")
    possible_symbol = re.sub(r'[^A-Z0-9]', '', text)
    
    if 2 <= len(possible_symbol) <= 10:
        wait_msg = bot.reply_to(
            message,
            f"⏳ در حال اجرای آنالیز چندبعدی، اسمارت‌مانی و سنتیمنت برای {possible_symbol}..."
        )
        data = get_monster_technical_data(possible_symbol)
        if not data:
            bot.edit_message_text(
                f"❌ نماد '{possible_symbol}' پیدا نشد. لطفاً نماد انگلیسی صحیح را ارسال کنید (مثلاً SOL یا BTC).",
                chat_id=message.chat.id,
                message_id=wait_msg.message_id
            )
            return

        analysis = query_institutional_ai(data)
        final_reply = f"🦅 گزارش کالبدشکافی نهادی {data['symbol']}\n\n{analysis}"
        
        bot.edit_message_text(
            final_reply,
            chat_id=message.chat.id,
            message_id=wait_msg.message_id,
            reply_markup=action_keyboard(possible_symbol)
        )
    else:
        bot.reply_to(message, "لطفاً نماد ارز مورد نظرتان را به انگلیسی ارسال کنید (مثلاً BTC یا ETH).")

# ==================== 🚀 استارت ====================
print("Institutional Monster Engine Started...")
bot.infinity_polling(timeout=25, long_polling_timeout=10)
