# Telegram Trading Alert Bot (Unlimited Forex & Crypto)

A custom Telegram bot that monitors Crypto (Binance) and Forex (Yahoo Finance) prices and sends you an alert when your target is hit. **Alerts automatically delete after triggering.**

## Step 1: Get a Telegram Bot Token
1. Open Telegram and search for `@BotFather`.
2. Send the command `/newbot`.
3. Choose a name and a username for your bot.
4. BotFather will give you a **token** (e.g. `123456789:ABCdefGHIjklmNOPqrsTUVwxyz`). Copy this token.

## Step 2: Configure the Bot
1. Open `bot.py` in Notepad or your favorite code editor.
2. Find this line near the top:
   `BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN_HERE"`
3. Replace `"YOUR_TELEGRAM_BOT_TOKEN_HERE"` with the token you copied from BotFather. Save the file.

## Step 3: Install Required Libraries
Open your Command Prompt or Terminal, navigate to this folder, and run:
```bash
pip install -r requirements.txt
```

## Step 4: Run the Bot
Double click `bot.py` or run this command in your terminal:
```bash
python bot.py
```

## Step 5: Start Trading!
Go to Telegram, search for your new bot's username, and press **Start**.
Try creating an alert:
- `/alert BTCUSDT 65000` (Crypto)
- `/alert EURUSD 1.0500` (Forex)
- `/list` to view alerts
- `/delete 1` to manually delete an alert
