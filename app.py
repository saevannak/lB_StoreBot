
import os
import logging
import asyncio
import threading
from pathlib import Path

from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
TOKEN = os.getenv("BOT_TOKEN")

ABA_QR = BASE_DIR / "aba_qr_name.jpg"
ACLEDA_QR = BASE_DIR / "acleda_qr_name_final.jpg"

@app.route("/")
def home():
    return "lB Store Bot is running!"

def main_menu():
    keyboard = [
        [InlineKeyboardButton("🛍️ ទំនិញរបស់យើង", callback_data="products")],
        [InlineKeyboardButton("💳 ទូទាត់ប្រាក់", callback_data="payment")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង Admin", callback_data="contact")]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❤️ សូមស្វាគមន៍មកកាន់ lB Store!\n\n"
        "ហាងលក់ទំនិញចម្រុះ 🛍️\n"
        "សូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=main_menu()
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "payment":
        keyboard = [
            [InlineKeyboardButton("🔴 ABA Bank", callback_data="aba")],
            [InlineKeyboardButton("🟡 ACLEDA Bank", callback_data="acleda")],
            [InlineKeyboardButton("⬅️ ត្រឡប់", callback_data="home")]
        ]
        await query.message.reply_text(
            "💳 សូមជ្រើសរើសធនាគារដើម្បីទូទាត់៖",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data in ("aba", "acleda"):
        if query.data == "aba":
            qr_file = ABA_QR
            caption = "🔴 ABA BANK\nឈ្មោះគណនី៖ VANNAK SAE"
        else:
            qr_file = ACLEDA_QR
            caption = "🟡 ACLEDA BANK\nឈ្មោះគណនី៖ សែ វណ្ណៈ"

        if qr_file.exists():
            with open(qr_file, "rb") as photo:
                await query.message.reply_photo(
                    photo=photo,
                    caption=caption
                )
        else:
            await query.message.reply_text(
                "មិនទាន់រកឃើញ QR Code ទេ។ សូមទាក់ទង Admin។"
            )

    elif query.data == "products":
        await query.message.reply_text(
            "🛍️ lB Store\nទំនិញនឹងបន្ថែមឆាប់ៗនេះ។"
        )

    elif query.data == "contact":
        await query.message.reply_text(
            "📞 សូមទាក់ទង Admin lB Store។"
        )

    elif query.data == "home":
        await query.message.reply_text(
            "🏠 ម៉ឺនុយដើម lB Store",
            reply_markup=main_menu()
        )

async def run_bot():
    bot = Application.builder().token(TOKEN).build()

    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("help", start))
    bot.add_handler(CallbackQueryHandler(buttons))

    await bot.initialize()
    await bot.start()
    await bot.updater.start_polling()

    logger.info("lB Store Telegram Bot started")

    await asyncio.Event().wait()

def bot_thread():
    asyncio.run(run_bot())

if TOKEN:
    threading.Thread(
        target=bot_thread,
        daemon=True
    ).start()
else:
    logger.error("BOT_TOKEN is missing!")
