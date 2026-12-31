
import os
import logging
import threading
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes
)

logging.basicConfig(level=logging.INFO)
app = Flask(__name__)

TOKEN = os.getenv("BOT_TOKEN")

@app.route("/")
def home():
    return "lB Store Telegram Bot is running!"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍️ ទំនិញរបស់យើង", callback_data="products")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង Admin", callback_data="contact")]
    ]
    await update.message.reply_text(
        "❤️ សូមស្វាគមន៍មកកាន់ lB Store!\n"
        "ហាងលក់ទំនិញចម្រុះ",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "products":
        await query.edit_message_text(
            "🛍️ lB Store\nទំនិញនឹងបន្ថែមឆាប់ៗនេះ។"
        )
    elif query.data == "contact":
        await query.edit_message_text(
            "📞 សូមទាក់ទង Admin lB Store។"
        )

def run_bot():
    async def main():
        bot = Application.builder().token(TOKEN).build()
        bot.add_handler(CommandHandler("start", start))
        bot.add_handler(CallbackQueryHandler(buttons))
        await bot.initialize()
        await bot.start()
        await bot.updater.start_polling()
        import asyncio
        await asyncio.Event().wait()

    import asyncio
    asyncio.run(main())

if TOKEN:
    threading.Thread(target=run_bot, daemon=True).start()
else:
    logging.error("BOT_TOKEN is missing")
