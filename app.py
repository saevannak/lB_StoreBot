
import os
import logging
import asyncio
import threading
import sqlite3
from pathlib import Path

from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

ABA_QR = BASE_DIR / "aba_qr_name.jpg"
ACLEDA_QR = BASE_DIR / "អេសុីលីដា_qr_name.jpg"
DB_FILE = Path(os.getenv("DATA_DIR", str(BASE_DIR))) / "store.db"
DB_FILE.parent.mkdir(parents=True, exist_ok=True)


def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL,
            photo TEXT
        )""")
        c.execute("""
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT,
            phone TEXT,
            address TEXT,
            total REAL,
            status TEXT DEFAULT 'បានទទួល Order',
            receipt TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        c.execute("""
        CREATE TABLE IF NOT EXISTS order_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            product_id INTEGER,
            name TEXT,
            price REAL,
            quantity INTEGER
        )""")


init_db()


def is_admin(user_id):
    return ADMIN_ID != 0 and user_id == ADMIN_ID


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛍️ មើលទំនិញ", callback_data="products")],
        [InlineKeyboardButton("🛒 កន្ត្រក", callback_data="cart")],
        [InlineKeyboardButton("💳 ទូទាត់ប្រាក់", callback_data="payment")],
        [InlineKeyboardButton("📦 Order របស់ខ្ញុំ", callback_data="myorders")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង", callback_data="contact")]
    ])


def admin_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ បន្ថែមទំនិញ", callback_data="add")],
        [InlineKeyboardButton("📦 គ្រប់គ្រងទំនិញ", callback_data="manage")],
        [InlineKeyboardButton("🧾 មើល Orders", callback_data="orders")],
        [InlineKeyboardButton("🏠 ម៉ឺនុយដើម", callback_data="home")]
    ])


@app.route("/")
def home():
    return "lB Store Bot is running!"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info("START COMMAND RECEIVED")

    if update.message:
        await update.message.reply_text(
            "❤️ សូមស្វាគមន៍មកកាន់ lB Store!\n"
            "ហាងលក់ទំនិញចម្រុះ 🛍️\n\n"
            "សូមជ្រើសរើសមុខងារ៖",
            reply_markup=main_menu()
        )


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ អ្នកមិនមានសិទ្ធិ Admin ទេ។")
        return
    context.user_data.clear()
    await update.message.reply_text(
        "👨‍💼 ផ្ទាំងគ្រប់គ្រង lB Store",
        reply_markup=admin_menu()
    )


async def show_products(message):
    with db() as c:
        products = c.execute(
            "SELECT * FROM products ORDER BY id DESC"
        ).fetchall()

    if not products:
        await message.reply_text("🛍️ មិនទាន់មានទំនិញទេ។")
        return

    for p in products:
        caption = (
            f"🛍️ {p['name']}\n"
            f"💵 តម្លៃ៖ {p['price']:,.0f} ៛\n"
            f"📦 ស្តុក៖ {p['stock']}"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "➕ បន្ថែមទៅកន្ត្រក",
                callback_data=f"addcart:{p['id']}"
            )]
        ])
        if p["photo"]:
            await message.reply_photo(
                p["photo"], caption=caption, reply_markup=keyboard
            )
        else:
            await message.reply_text(caption, reply_markup=keyboard)


async def show_cart(message, user_id):
    cart = message.get_bot()._cart.get(user_id, {})
    if not cart:
        await message.reply_text("🛒 កន្ត្រករបស់អ្នកនៅទទេ។")
        return

    total = 0
    lines = ["🛒 កន្ត្រកទំនិញរបស់អ្នក៖"]
    for pid, qty in cart.items():
        with db() as c:
            p = c.execute(
                "SELECT * FROM products WHERE id=?", (pid,)
            ).fetchone()
        if not p:
            continue
        subtotal = p["price"] * qty
        total += subtotal
        lines.append(
            f"\n{p['name']} × {qty} = {subtotal:,.0f} ៛"
        )

    lines.append(f"\n\n💰 សរុប៖ {total:,.0f} ៛")
    await message.reply_text(
        "".join(lines),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑️ លុបកន្ត្រក", callback_data="clearcart")],
            [InlineKeyboardButton("✅ បញ្ជាទិញ", callback_data="checkout")],
            [InlineKeyboardButton("⬅️ បន្តទិញ", callback_data="products")]
        ])
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    uid = q.from_user.id
    bot = context.application.bot

    if data == "home":
        await q.message.reply_text("🏠 ម៉ឺនុយ lB Store", reply_markup=main_menu())

    elif data == "products":
        await show_products(q.message)

    elif data.startswith("addcart:"):
        pid = int(data.split(":")[1])
        with db() as c:
            p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not p or p["stock"] <= 0:
            await q.message.reply_text("❌ ទំនិញនេះអស់ស្តុកហើយ។")
            return
        cart = context.application.bot_data.setdefault("carts", {})
        user_cart = cart.setdefault(uid, {})
        new_qty = user_cart.get(pid, 0) + 1
        if new_qty > p["stock"]:
            await q.message.reply_text("❌ ចំនួនលើសស្តុកដែលមាន។")
            return
        user_cart[pid] = new_qty
        await q.message.reply_text(
            f"✅ បានបន្ថែម {p['name']} ទៅកន្ត្រក!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🛒 មើលកន្ត្រក", callback_data="cart")]
            ])
        )

    elif data == "cart":
        cart = context.application.bot_data.setdefault("carts", {})
        items = cart.get(uid, {})
        if not items:
            await q.message.reply_text("🛒 កន្ត្រករបស់អ្នកនៅទទេ។")
            return
        total = 0
        lines = ["🛒 កន្ត្រករបស់អ្នក៖"]
        for pid, qty in items.items():
            with db() as c:
                p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            if p:
                subtotal = p["price"] * qty
                total += subtotal
                lines.append(f"\n{p['name']} × {qty} = {subtotal:,.0f} ៛")
        lines.append(f"\n\n💰 សរុប៖ {total:,.0f} ៛")
        await q.message.reply_text(
            "".join(lines),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🗑️ លុបកន្ត្រក", callback_data="clearcart")],
                [InlineKeyboardButton("✅ បញ្ជាទិញ", callback_data="checkout")],
                [InlineKeyboardButton("⬅️ បន្តទិញ", callback_data="products")]
            ])
        )

    elif data == "clearcart":
        context.application.bot_data.setdefault("carts", {}).pop(uid, None)
        await q.message.reply_text("🗑️ បានលុបកន្ត្រករួចរាល់។")

    elif data == "checkout":
        if q.message.chat.type != "private":
            me = await bot.get_me()
            await q.message.reply_text(
                "សូមចុចតំណនេះ ដើម្បីបញ្ជាទិញជាឯកជន៖",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "🛒 បន្តការបញ្ជាទិញ",
                        url=f"https://t.me/{me.username}?start=shop"
                    )
                ]])
            )
            return
        cart = context.application.bot_data.setdefault("carts", {}).get(uid, {})
        if not cart:
            await q.message.reply_text("កន្ត្រកនៅទទេ។")
            return
        context.user_data["step"] = "customer_name"
        await q.message.reply_text("សូមបញ្ចូលឈ្មោះអ្នកទិញ៖")

    elif data == "payment":
        await q.message.reply_text(
            "💳 សូមជ្រើសរើសធនាគារ៖",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔴 ធនាគារ អេប៊ីអេ", callback_data="aba")],
                [InlineKeyboardButton("🟡 ធនាគារ អេស៊ីលីដា", callback_data="acleda")]
            ])
        )

    elif data in ("aba", "acleda"):
        file = ABA_QR if data == "aba" else ACLEDA_QR
        caption = (
            "🔴 ធនាគារ អេប៊ីអេ\nឈ្មោះគណនី៖ VANNAK SAE"
            if data == "aba"
            else "🟡 ធនាគារ អេស៊ីលីដា\nឈ្មោះគណនី៖ សែ វណ្ណៈ"
        )
        context.user_data["step"] = "receipt"
        if file.exists():
            with open(file, "rb") as photo:
                await q.message.reply_photo(photo, caption=caption)
            await q.message.reply_text("📸 បន្ទាប់ពីបង់ប្រាក់ សូមផ្ញើរូបបង្កាន់ដៃនៅទីនេះ។")
        else:
            await q.message.reply_text("រកមិនឃើញ QR Code។ សូមទាក់ទង Admin។")

    elif data == "myorders":
        with db() as c:
            rows = c.execute(
                "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10",
                (uid,)
            ).fetchall()
        if not rows:
            await q.message.reply_text("អ្នកមិនទាន់មាន Order ទេ។")
        else:
            for o in rows:
                await q.message.reply_text(
                    f"📦 Order #{o['id']}\n"
                    f"💰 {o['total']:,.0f} ៛\n"
                    f"ស្ថានភាព៖ {o['status']}"
                )

    elif data == "contact":
        await q.message.reply_text("📞 សូមទាក់ទង Admin lB Store។")

    elif data == "add":
        if not is_admin(uid):
            return
        context.user_data.clear()
        context.user_data["admin_step"] = "name"
        await q.message.reply_text("សូមបញ្ចូលឈ្មោះទំនិញ៖")

    elif data == "manage":
        if not is_admin(uid):
            return
        with db() as c:
            rows = c.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        if not rows:
            await q.message.reply_text("មិនទាន់មានទំនិញទេ។")
            return
        for p in rows:
            await q.message.reply_text(
                f"📦 {p['name']}\nតម្លៃ៖ {p['price']:,.0f} ៛\nស្តុក៖ {p['stock']}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("✏️ កែ", callback_data=f"edit:{p['id']}"),
                     InlineKeyboardButton("🗑️ លុប", callback_data=f"delete:{p['id']}")]
                ])
            )

    elif data.startswith("delete:"):
        if not is_admin(uid):
            return
        pid = int(data.split(":")[1])
        with db() as c:
            c.execute("DELETE FROM products WHERE id=?", (pid,))
        await q.message.reply_text("✅ បានលុបទំនិញ។")

    elif data.startswith("edit:"):
        if not is_admin(uid):
            return
        pid = int(data.split(":")[1])
        context.user_data.clear()
        context.user_data["edit_id"] = pid
        context.user_data["admin_step"] = "edit_name"
        await q.message.reply_text("សូមបញ្ចូលឈ្មោះថ្មី៖")

    elif data == "orders":
        if not is_admin(uid):
            return
        with db() as c:
            rows = c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 20").fetchall()
        if not rows:
            await q.message.reply_text("មិនទាន់មាន Order ទេ។")
        for o in rows:
            await q.message.reply_text(
                f"📦 Order #{o['id']}\n"
                f"👤 {o['name']}\n☎️ {o['phone']}\n"
                f"📍 {o['address']}\n💰 {o['total']:,.0f} ៛\n"
                f"ស្ថានភាព៖ {o['status']}"
            )


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    step = context.user_data.get("step")
    a_step = context.user_data.get("admin_step")
    value = update.message.text.strip()

    if is_admin(uid) and a_step:
        if a_step == "name":
            context.user_data["pname"] = value
            context.user_data["admin_step"] = "price"
            await update.message.reply_text("បញ្ចូលតម្លៃជារៀល៖")
                    elif a_step == "price":
                try:
                    price_text = str(value).strip().replace(",", "")
                    price = float(price_text)

                    if not price > 0:
                        raise ValueError

                    context.user_data["pprice"] = price

                except (ValueError, TypeError):
                    await update.message.reply_text(
                        "សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។ ឧទាហរណ៍៖ 40000"
                    )
                    return

                context.user_data["admin_step"] = "stock"
                await update.message.reply_text("បញ្ចូលចំនួនស្តុក៖")

            elif a_step == "stock":
            try:
                stock = int(value)
                if stock < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("សូមបញ្ចូលចំនួនគត់ 0 ឬច្រើនជាងនេះ។")
                return
            context.user_data["pstock"] = stock
            context.user_data["admin_step"] = "photo"
            await update.message.reply_text("ផ្ញើរូបភាពទំនិញ ឬវាយ /skip។")
        elif a_step == "edit_name":
            context.user_data["pname"] = value
            context.user_data["admin_step"] = "edit_price"
            await update.message.reply_text("បញ្ចូលតម្លៃថ្មី៖")
        elif a_step == "edit_price":
                        try:
                price_text = str(value).strip().replace(",", "")
                price = float(price_text)

                if not price > 0:
                    raise ValueError

                context.user_data["pprice"] = price

            except (ValueError, TypeError):
                await update.message.reply_text(
                    "សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។ ឧទាហរណ៍៖ 40000រៀល"
                 )
                
                 return
            context.user_data["admin_step"] = "edit_stock"
            await update.message.reply_text("បញ្ចូលស្តុកថ្មី៖")
        elif a_step == "edit_stock":
            try:
                stock = int(value)
                if stock < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text("សូមបញ្ចូលចំនួនស្តុកត្រឹមត្រូវ។")
                return
            pid = context.user_data["edit_id"]
            with db() as c:
                c.execute(
                    "UPDATE products SET name=?,price=?,stock=? WHERE id=?",
                    (context.user_data["pname"], context.user_data["pprice"], stock, pid)
                )
            context.user_data.clear()
            await update.message.reply_text("✅ បានកែព័ត៌មានទំនិញរួចរាល់។", reply_markup=admin_menu())
        return

    if step == "customer_name":
        context.user_data["customer_name"] = value
        context.user_data["step"] = "customer_phone"
        await update.message.reply_text("សូមបញ្ចូលលេខទូរស័ព្ទ៖")
    elif step == "customer_phone":
        context.user_data["customer_phone"] = value
        context.user_data["step"] = "customer_address"
        await update.message.reply_text("សូមបញ្ចូលអាសយដ្ឋានដឹកជញ្ជូន៖")
    elif step == "customer_address":
        cart = context.application.bot_data.setdefault("carts", {}).get(uid, {})
        total = 0
        valid_items = []
        with db() as c:
            for pid, qty in cart.items():
                p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
                if not p or p["stock"] < qty:
                    await update.message.reply_text(
                        "ទំនិញខ្លះអស់ស្តុក ឬស្តុកមិនគ្រប់។ សូមពិនិត្យកន្ត្រកម្តងទៀត។"
                    )
                    return
                total += p["price"] * qty
                valid_items.append((p, qty))

            cur = c.execute(
                """INSERT INTO orders(user_id,name,phone,address,total)
                   VALUES(?,?,?,?,?)""",
                (uid, context.user_data["customer_name"],
                 context.user_data["customer_phone"], value, total)
            )
            order_id = cur.lastrowid
            for p, qty in valid_items:
                c.execute(
                    """INSERT INTO order_items(order_id,product_id,name,price,quantity)
                       VALUES(?,?,?,?,?)""",
                    (order_id, p["id"], p["name"], p["price"], qty)
                )
                c.execute(
                    "UPDATE products SET stock=stock-? WHERE id=?",
                    (qty, p["id"])
                )

        context.application.bot_data["carts"].pop(uid, None)
        context.user_data.clear()
        context.user_data["last_order"] = order_id
        await update.message.reply_text(
            f"✅ បានទទួលការបញ្ជាទិញដោយជោគជ័យ!\n"
            f"📦 លេខ Order៖ #{order_id}\n"
            f"💰 សរុប៖ {total:,.0f} ៛\n\n"
            f"សូមជ្រើសរើសធនាគារដើម្បីទូទាត់៖",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔴 ធនាគារ អេប៊ីអេ", callback_data="aba")],
                [InlineKeyboardButton("🟡 ធនាគារ អេស៊ីលីដា", callback_data="acleda")]
            ])
        )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    photo_id = update.message.photo[-1].file_id

    if is_admin(uid) and context.user_data.get("admin_step") == "photo":
        name = context.user_data["pname"]
        price = context.user_data["pprice"]
        stock = context.user_data["pstock"]
        with db() as c:
            c.execute(
                "INSERT INTO products(name,price,stock,photo) VALUES(?,?,?,?)",
                (name, price, stock, photo_id)
            )
        context.user_data.clear()
        await update.message.reply_text(
            f"✅ បានបន្ថែមទំនិញ!\n{name}\n{price:,.0f} ៛\nស្តុក៖ {stock}",
            reply_markup=admin_menu()
        )
        return

    if context.user_data.get("step") == "receipt":
        with db() as c:
            order = c.execute(
                "SELECT id FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 1",
                (uid,)
            ).fetchone()
            if order:
                c.execute(
                    "UPDATE orders SET receipt=?,status=? WHERE id=?",
                    (photo_id, "បានទទួលបង្កាន់ដៃ - រង់ចាំផ្ទៀងផ្ទាត់", order["id"])
                )
        context.user_data.pop("step", None)
        await update.message.reply_text(
            "📨 បានទទួលរូបបង្កាន់ដៃហើយ!\n"
            "សូមរង់ចាំការផ្ទៀងផ្ទាត់ការទូទាត់។"
        )
        if ADMIN_ID:
            await context.bot.send_message(
                ADMIN_ID,
                f"📨 មានបង្កាន់ដៃថ្មីពីអតិថិជន {uid}។"
            )
            with db() as c:
                order = c.execute(
                    "SELECT id FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 1",
                    (uid,)
                ).fetchone()
            if order:
                await context.bot.send_photo(
                    ADMIN_ID, photo_id,
                    caption=f"បង្កាន់ដៃ Order #{order['id']}"
                )


async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if context.user_data.get("admin_step") != "photo":
        return
    name = context.user_data["pname"]
    price = context.user_data["pprice"]
    stock = context.user_data["pstock"]
    with db() as c:
        c.execute(
            "INSERT INTO products(name,price,stock) VALUES(?,?,?)",
            (name, price, stock)
        )
    context.user_data.clear()
    await update.message.reply_text("✅ បានបន្ថែមទំនិញរួចរាល់។", reply_markup=admin_menu())


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("បានបោះបង់ដំណើរការ។")


async def run_bot():
    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin))
    application.add_handler(CommandHandler("skip", skip_photo))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CallbackQueryHandler(buttons))
    application.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    logger.info("lB Store started")
    await asyncio.Event().wait()


def bot_thread():
    asyncio.run(run_bot())


if TOKEN:
    threading.Thread(target=bot_thread, daemon=True).start()
else:
    logger.error("BOT_TOKEN is missing!")
