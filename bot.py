import os
import sqlite3
import asyncio
import logging
import requests
import yfinance as yf
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler

# Replace with your Telegram Bot Token
BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN_HERE"

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

DB_FILE = "alerts.db"

# ==========================================
# DUMMY WEB SERVER FOR RENDER.COM
# Render requires a web server to bind to a port, otherwise it fails the deploy.
# ==========================================
class SimpleHTTPRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is active and running!")

def run_dummy_server():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), SimpleHTTPRequestHandler)
    print(f"Starting dummy web server on port {port} for Render.com...")
    server.serve_forever()
# ==========================================


def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            target_price REAL NOT NULL,
            condition TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def get_current_price(symbol: str):
    symbol_upper = symbol.upper()
    
    # Try Binance for Crypto first
    try:
        url = f"https://api.binance.com/api/v3/ticker/price?symbol={symbol_upper}"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            return float(data['price'])
    except Exception as e:
        logger.error(f"Error fetching Binance for {symbol}: {e}")

    # Fallback to yfinance for Forex or Stocks
    try:
        ticker = symbol_upper
        if len(ticker) == 6 and not ticker.endswith('=X') and not any(char.isdigit() for char in ticker):
            ticker += '=X'
        
        data = yf.Ticker(ticker)
        hist = data.history(period="1d")
        if not hist.empty:
            return float(hist['Close'].iloc[-1])
    except Exception as e:
        logger.error(f"Error fetching yfinance for {symbol}: {e}")

    return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await update.message.reply_text(
        f"Hi {user.first_name}! 🚀\n\n"
        "Welcome to your **Unlimited Trading Alert Bot** by Gemini.\n\n"
        "Commands:\n"
        "/alert <SYMBOL> <PRICE> - Set an alert\n"
        "   Example: `/alert BTCUSDT 65000`\n"
        "   Example: `/alert EURUSD 1.1000`\n"
        "/list - View your active alerts\n"
        "/delete <ID> - Delete an alert manually\n\n"
        "🔔 *Note:* Hit alerts will **auto-delete** so you don't have to worry about them!",
        parse_mode='Markdown'
    )

async def alert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        if len(context.args) != 2:
            await update.message.reply_text("Usage: `/alert <SYMBOL> <PRICE>`\nExample: `/alert BTCUSDT 65000`\nExample: `/alert EURUSD 1.1000`", parse_mode='Markdown')
            return

        symbol = context.args[0].upper()
        target_price = float(context.args[1])
        user_id = update.effective_user.id

        current_price = get_current_price(symbol)
        
        if current_price is None:
            await update.message.reply_text(f"❌ Could not fetch current price for {symbol}. Make sure the symbol is correct (e.g., BTCUSDT or EURUSD).")
            return

        condition = "above" if target_price > current_price else "below"

        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO alerts (user_id, symbol, target_price, condition) VALUES (?, ?, ?, ?)",
            (user_id, symbol, target_price, condition)
        )
        conn.commit()
        conn.close()

        await update.message.reply_text(
            f"✅ **Alert set successfully!**\n\n"
            f"**Symbol**: {symbol}\n"
            f"**Target**: {target_price}\n"
            f"**Current Price**: {current_price:.6f}\n"
            f"**Condition**: Wait until price crosses _{condition}_ {target_price}.",
            parse_mode='Markdown'
        )
    except ValueError:
        await update.message.reply_text("❌ Price must be a valid number.")
    except Exception as e:
        logger.error(f"Error in alert command: {e}")
        await update.message.reply_text("❌ An error occurred while setting the alert.")

async def list_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, symbol, target_price, condition FROM alerts WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        await update.message.reply_text("You have no active alerts.")
        return

    message = "📋 **Your Active Alerts:**\n\n"
    for row in rows:
        alert_id, symbol, target_price, condition = row
        message += f"**ID: {alert_id}** | {symbol} crosses _{condition}_ {target_price}\n"

    await update.message.reply_text(message, parse_mode='Markdown')

async def delete_alert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        if len(context.args) != 1:
            await update.message.reply_text("Usage: `/delete <ID>`\nFind ID using `/list`", parse_mode='Markdown')
            return

        alert_id = int(context.args[0])
        user_id = update.effective_user.id

        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM alerts WHERE id = ? AND user_id = ?", (alert_id, user_id))
        deleted = cursor.rowcount
        conn.commit()
        conn.close()

        if deleted > 0:
            await update.message.reply_text(f"✅ Alert **{alert_id}** deleted successfully.", parse_mode='Markdown')
        else:
            await update.message.reply_text(f"❌ Alert **{alert_id}** not found.", parse_mode='Markdown')

    except ValueError:
        await update.message.reply_text("❌ ID must be a number.")
    except Exception as e:
        logger.error(f"Error in delete command: {e}")

async def price_monitor_job(context: ContextTypes.DEFAULT_TYPE):
    """Background task to fetch prices and check alerts"""
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT id, user_id, symbol, target_price, condition FROM alerts")
        alerts = cursor.fetchall()
        
        prices = {}
        
        for alert_row in alerts:
            alert_id, user_id, symbol, target_price, condition = alert_row
            
            if symbol not in prices:
                prices[symbol] = get_current_price(symbol)
            
            current_price = prices.get(symbol)
            if current_price is None:
                continue

            triggered = False
            if condition == "above" and current_price >= target_price:
                triggered = True
            elif condition == "below" and current_price <= target_price:
                triggered = True

            if triggered:
                msg = (
                    f"🚨 **TRADING ALERT: {symbol}** 🚨\n\n"
                    f"Price has reached your target of **{target_price}**!\n"
                    f"Current Price: {current_price:.6f}\n\n"
                    f"_(This alert has been automatically deleted)_"
                )
                try:
                    await context.bot.send_message(chat_id=user_id, text=msg, parse_mode='Markdown')
                    cursor.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
                    conn.commit()
                    logger.info(f"Triggered and deleted alert {alert_id} for user {user_id}")
                except Exception as e:
                    logger.error(f"Failed to send alert to {user_id}: {e}")

        conn.close()
    except Exception as e:
        logger.error(f"Error in price_monitor: {e}")

def main() -> None:
    if BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("="*60)
        print("ERROR: You need to add your Telegram Bot Token in bot.py!")
        print("Open bot.py and replace 'YOUR_TELEGRAM_BOT_TOKEN_HERE' with your real token.")
        print("="*60)
        return

    # Start dummy web server for Render in a separate thread
    Thread(target=run_dummy_server, daemon=True).start()

    init_db()

    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("alert", alert))
    application.add_handler(CommandHandler("list", list_alerts))
    application.add_handler(CommandHandler("delete", delete_alert))

    job_queue = application.job_queue
    job_queue.run_repeating(price_monitor_job, interval=15, first=10)

    print("🚀 Bot is up and running! Send /start to your bot on Telegram.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
