
import os
import logging
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)

TOKEN = os.getenv("BOT_TOKEN")

@app.route("/")
def home():
    return "lB Store Bot is running!"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍️ ទំនិញរបស់យើង", callback_data="products")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង Admin", callback_data="contact")]
    ]
    await update.message.reply_text(
        "សូមស្វាគមន៍មកកាន់ lB Store ❤️\n"
        "ហាងលក់ទំនិញចម្រុះ",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "products":
        await query.edit_message_text(
            "🛍️ សូមស្វាគមន៍!\n"
            "ទំនិញនឹងត្រូវបានបន្ថែមឆាប់ៗនេះ។"
        )
    elif query.data == "contact":
        await query.edit_message_text(
            "📞 សូមទាក់ទង Admin lB Store។"
        )

def create_bot():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing")

    bot = Application.builder().token(TOKEN).build()
    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("help", start))
    bot.add_handler(
        __import__("telegram.ext", fromlist=["CallbackQueryHandler"])
        .CallbackQueryHandler(buttons)
    )
    return bot

bot = create_bot()
