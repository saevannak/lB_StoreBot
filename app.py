import os
import logging
import asyncio
import threading
import sqlite3
from pathlib import Path

from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

ABA_QR = BASE_DIR / "aba_qr_name.jpg"
ACLEDA_QR = BASE_DIR / "អេសុីលីដា_qr_name.jpg"
DB_FILE = BASE_DIR / "products.db"

# Database
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                stock INTEGER NOT NULL,
                photo TEXT
            )
        """)

init_db()


def is_admin(user_id):
    return user_id == ADMIN_ID and ADMIN_ID != 0


def main_menu():
    keyboard = [
        [InlineKeyboardButton("🛍️ ទំនិញរបស់យើង", callback_data="products")],
        [InlineKeyboardButton("💳 ទូទាត់ប្រាក់", callback_data="payment")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង Admin", callback_data="contact")]
    ]
    return InlineKeyboardMarkup(keyboard)


def admin_menu():
    keyboard = [
        [InlineKeyboardButton("➕ បន្ថែមទំនិញ", callback_data="add_product")],
        [InlineKeyboardButton("📦 បញ្ជីទំនិញ", callback_data="admin_products")],
        [InlineKeyboardButton("⬅️ ត្រឡប់", callback_data="home")]
    ]
    return InlineKeyboardMarkup(keyboard)


@app.route("/")
def home():
    return "lB Store Bot is running!"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❤️ សូមស្វាគមន៍មកកាន់ lB Store!\n\n"
        "ហាងលក់ទំនិញចម្រុះ 🛍️\n"
        "សូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=main_menu()
    )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ អ្នកមិនមានសិទ្ធិជា Admin ទេ។")
        return

    context.user_data.clear()
    await update.message.reply_text(
        "👨‍💼 ផ្ទាំងគ្រប់គ្រង lB Store",
        reply_markup=admin_menu()
    )


async def show_products(message):
    with sqlite3.connect(DB_FILE) as conn:
        rows = conn.execute(
            "SELECT id, name, price, stock, photo FROM products ORDER BY id DESC"
        ).fetchall()

    if not rows:
        await message.reply_text("🛍️ មិនទាន់មានទំនិញទេ។")
        return

    for product_id, name, price, stock, photo in rows:
        caption = (
            f"🛍️ {name}\n"
            f"💵 តម្លៃ៖ {price:,.0f} ៛\n"
            f"📦 ស្តុក៖ {stock}"
        )
        if photo:
            await message.reply_photo(photo=photo, caption=caption)
        else:
            await message.reply_text(caption)


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    if data == "payment":
        keyboard = [
            [InlineKeyboardButton("🔴 ធនាគារ អេប៊ីអេ", callback_data="aba")],
            [InlineKeyboardButton("🟡 ធនាគារ អេស៊ីលីដា", callback_data="acleda")],
            [InlineKeyboardButton("⬅️ ត្រឡប់", callback_data="home")]
        ]
        await query.message.reply_text(
            "💳 សូមជ្រើសរើសធនាគារដើម្បីទូទាត់៖",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data in ("aba", "acleda"):
        if data == "aba":
            qr_file = ABA_QR
            caption = "🔴 ធនាគារ អេប៊ីអេ\nឈ្មោះគណនី៖ VANNAK SAE"
        else:
            qr_file = ACLEDA_QR
            caption = "🟡 ធនាគារ អេស៊ីលីដា\nឈ្មោះគណនី៖ សែ វណ្ណៈ"

        if qr_file.exists():
            with open(qr_file, "rb") as photo:
                await query.message.reply_photo(photo=photo, caption=caption)
        else:
            await query.message.reply_text(
                "មិនទាន់រកឃើញ QR Code ទេ។ សូមទាក់ទង Admin។"
            )

    elif data == "products":
        await show_products(query.message)

    elif data == "contact":
        await query.message.reply_text("📞 សូមទាក់ទង Admin lB Store។")

    elif data == "home":
        await query.message.reply_text(
            "🏠 ម៉ឺនុយដើម lB Store",
            reply_markup=main_menu()
        )

    elif data == "add_product":
        if not is_admin(user_id):
            return
        context.user_data.clear()
        context.user_data["admin_step"] = "name"
        await query.message.reply_text("សូមផ្ញើឈ្មោះទំនិញ៖")

    elif data == "admin_products":
        if not is_admin(user_id):
            return
        with sqlite3.connect(DB_FILE) as conn:
            rows = conn.execute(
                "SELECT id, name, price, stock FROM products ORDER BY id DESC"
            ).fetchall()

        if not rows:
            await query.message.reply_text("មិនទាន់មានទំនិញទេ។")
            return

        for product_id, name, price, stock in rows:
            keyboard = [[
                InlineKeyboardButton(
                    f"🗑️ លុប {name}",
                    callback_data=f"delete:{product_id}"
                )
            ]]
            await query.message.reply_text(
                f"📦 {name}\n💵 {price:,.0f} ៛\nចំនួនស្តុក៖ {stock}",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )

    elif data.startswith("delete:"):
        if not is_admin(user_id):
            return
        product_id = int(data.split(":")[1])
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        await query.message.reply_text("✅ បានលុបទំនិញរួចរាល់។")


async def admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    step = context.user_data.get("admin_step")
    if not step:
        return

    value = update.message.text.strip()

    if step == "name":
        context.user_data["product_name"] = value
        context.user_data["admin_step"] = "price"
        await update.message.reply_text("សូមបញ្ចូលតម្លៃជារៀល (ឧ. 10000)៖")

    elif step == "price":
        try:
            price = float(value)
            if price <= 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។")
            return

        context.user_data["product_price"] = price
        context.user_data["admin_step"] = "stock"
        await update.message.reply_text("សូមបញ្ចូលចំនួនស្តុក៖")

    elif step == "stock":
        try:
            stock = int(value)
            if stock < 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("សូមបញ្ចូលចំនួនស្តុកជាចំនួនគត់។")
            return

        context.user_data["product_stock"] = stock
        context.user_data["admin_step"] = "photo"
        await update.message.reply_text(
            "សូមផ្ញើរូបភាពទំនិញ។\n"
            "បើមិនចង់ដាក់រូបភាព សូមវាយ /skip"
        )


async def admin_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if context.user_data.get("admin_step") != "photo":
        return

    photo_id = update.message.photo[-1].file_id
    await save_product(update, context, photo_id)


async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if context.user_data.get("admin_step") != "photo":
        return

    await save_product(update, context, None)


async def save_product(update, context, photo_id):
    name = context.user_data["product_name"]
    price = context.user_data["product_price"]
    stock = context.user_data["product_stock"]

    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "INSERT INTO products (name, price, stock, photo) VALUES (?, ?, ?, ?)",
            (name, price, stock, photo_id)
        )

    context.user_data.clear()
    await update.message.reply_text(
        f"✅ បានបន្ថែមទំនិញជោគជ័យ!\n\n"
        f"🛍️ {name}\n"
        f"💵 តម្លៃ៖ {price:,.0f} ៛\n"
        f"📦 ស្តុក៖ {stock}",
        reply_markup=admin_menu()
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_admin(update.effective_user.id):
        context.user_data.clear()
        await update.message.reply_text(
            "បានបោះបង់។",
            reply_markup=admin_menu()
        )


async def run_bot():
    bot = Application.builder().token(TOKEN).build()

    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("help", start))
    bot.add_handler(CommandHandler("admin", admin))
    bot.add_handler(CommandHandler("skip", skip_photo))
    bot.add_handler(CommandHandler("cancel", cancel))
    bot.add_handler(CallbackQueryHandler(buttons))
    bot.add_handler(MessageHandler(filters.PHOTO, admin_photo))
    bot.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_text))

    await bot.initialize()
    await bot.start()
    await bot.updater.start_polling()

    logger.info("lB Store Telegram Bot started")
    await asyncio.Event().wait()


def bot_thread():
    asyncio.run(run_bot())


if TOKEN:
    threading.Thread(target=bot_thread, daemon=True).start()
else:
    logger.error("BOT_TOKEN is missing!")