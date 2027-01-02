import os
import logging
import asyncio
import threading
import sqlite3
import time
from pathlib import Path

from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

ABA_QR = BASE_DIR / "aba_qr_name.jpg"
ACLEDA_QR = BASE_DIR / "អេសុីលីដា_qr_name.jpg"

# Set DATA_DIR to your persistent disk mount path on Render if available.
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = DATA_DIR / "store.db"


def money(amount):
    return f"${float(amount):,.2f}"


def db():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create or safely upgrade tables without deleting existing records."""
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL,
            photo TEXT,
            category TEXT NOT NULL DEFAULT 'men',
            sizes TEXT NOT NULL DEFAULT 'S,M,L,XL,XXL'
        )""")

        product_cols = {
            row[1] for row in c.execute("PRAGMA table_info(products)").fetchall()
        }
        if "category" not in product_cols:
            c.execute(
                "ALTER TABLE products ADD COLUMN category TEXT NOT NULL DEFAULT 'men'"
            )
        if "sizes" not in product_cols:
            c.execute(
                "ALTER TABLE products ADD COLUMN sizes TEXT NOT NULL DEFAULT 'S,M,L,XL,XXL'"
            )

        c.execute("""CREATE TABLE IF NOT EXISTS orders (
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

        c.execute("""CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER,
            product_id INTEGER,
            name TEXT,
            price REAL,
            quantity INTEGER,
            size TEXT DEFAULT ''
        )""")

        item_cols = {
            row[1] for row in c.execute("PRAGMA table_info(order_items)").fetchall()
        }
        if "size" not in item_cols:
            c.execute("ALTER TABLE order_items ADD COLUMN size TEXT DEFAULT ''")


init_db()


def is_admin(uid):
    return ADMIN_ID != 0 and uid == ADMIN_ID


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👨 សម្រាប់បុរស", callback_data="category:men")],
        [InlineKeyboardButton("👩 សម្រាប់នារី", callback_data="category:women")],
        [InlineKeyboardButton("🛒 កន្ត្រក", callback_data="cart")],
        [InlineKeyboardButton("📦 Order របស់ខ្ញុំ", callback_data="myorders")],
        [InlineKeyboardButton("💳 ទូទាត់ប្រាក់", callback_data="payment")],
        [InlineKeyboardButton("📞 ទំនាក់ទំនង", callback_data="contact")]
    ])


def admin_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ បន្ថែមអាវ", callback_data="add")],
        [InlineKeyboardButton("👨 មើលអាវបុរស", callback_data="category:men")],
        [InlineKeyboardButton("👩 មើលអាវនារី", callback_data="category:women")],
        [InlineKeyboardButton("🧾 មើល Orders", callback_data="orders")],
        [InlineKeyboardButton("🏠 ម៉ឺនុយដើម", callback_data="home")]
    ])


@app.route("/")
def home():
    return "lB Store Bot is running!"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "❤️ សូមស្វាគមន៍មកកាន់ lB Store!\n"
        "👕 ហាងលក់សម្លៀកបំពាក់បុរស និងនារី\n"
        "💵 រូបិយប័ណ្ណ៖ USD ($)\n\n"
        "សូមជ្រើសរើសប្រភេទទំនិញ៖",
        reply_markup=main_menu()
    )


async def dbcheck(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    with db() as c:
        count = c.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]

        rows = c.execute("""
            SELECT id, user_id, name, phone, total, status, created_at
            FROM orders
            ORDER BY id DESC
            LIMIT 10
        """).fetchall()

    result = (
        "📊 ព័ត៌មាន Database lB Store\n\n"
        f"📁 Database៖ {DB_FILE}\n"
        f"📦 ចំនួន Order សរុប៖ {count}\n\n"
    )

    for o in rows:
        result += (
            f"📦 Order #{o['id']}\n"
            f"👤 ឈ្មោះ៖ {o['name'] or 'មិនមាន'}\n"
            f"☎️ ទូរស័ព្ទ៖ {o['phone'] or 'មិនមាន'}\n"
            f"💰 សរុប៖ {money(o['total'] or 0)}\n"
            f"📌 ស្ថានភាព៖ {o['status'] or 'មិនមាន'}\n\n"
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


async def show_products(message, category):
    with db() as c:
        products = c.execute(
            "SELECT * FROM products WHERE category=? ORDER BY id DESC",
            (category,)
        ).fetchall()

    label = "បុរស" if category == "men" else "នារី"
    if not products:
        await message.reply_text(f"👕 មិនទាន់មានអាវសម្រាប់{label}ទេ។")
        return

    for p in products:
        sizes = [
            s.strip() for s in (p["sizes"] or "").split(",") if s.strip()
        ]
        caption = (
            f"👕 {p['name']}\n"
            f"💵 តម្លៃ៖ {money(p['price'])}\n"
            f"📏 ទំហំ៖ {', '.join(sizes) if sizes else 'មិនបានកំណត់'}\n"
            f"📦 ស្តុក៖ {p['stock']}"
        )

        if sizes and p["stock"] > 0:
            rows = [
                [InlineKeyboardButton(
                    f"ទំហំ {s} · 🛒 ទិញ",
                    callback_data=f"size:{p['id']}:{s}"
                )]
                for s in sizes
            ]
            keyboard = InlineKeyboardMarkup(rows)
        else:
            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton("❌ អស់ស្តុក", callback_data="noop")
            ]])

        if p["photo"]:
            await message.reply_photo(
                p["photo"], caption=caption, reply_markup=keyboard
            )
        else:
            await message.reply_text(caption, reply_markup=keyboard)


async def show_cart(message, context, uid):
    carts = context.application.bot_data.setdefault("carts", {})
    cart = carts.get(uid, {})

    if not cart:
        await message.reply_text("🛒 កន្ត្រករបស់អ្នកនៅទទេ។")
        return

    total = 0
    lines = ["🛒 កន្ត្រករបស់អ្នក៖"]
    with db() as c:
        for (pid, size), qty in cart.items():
            p = c.execute(
                "SELECT * FROM products WHERE id=?", (pid,)
            ).fetchone()
            if p:
                subtotal = p["price"] * qty
                total += subtotal
                lines.append(
                    f"\n{p['name']} · ទំហំ {size} × {qty} = {money(subtotal)}"
                )

    lines.append(f"\n\n💰 សរុប៖ {money(total)}")
    await message.reply_text(
        "".join(lines),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑️ លុបកន្ត្រក", callback_data="clearcart")],
            [InlineKeyboardButton("✅ បញ្ជាទិញ", callback_data="checkout")],
            [InlineKeyboardButton("⬅️ បន្តទិញ", callback_data="home")]
        ])
    )


async def send_order_details(message, order, is_admin_view=False):
    """Show order details with clickable customer contact buttons."""
    with db() as c:
        items = c.execute(
            """
            SELECT oi.name, oi.price, oi.quantity, oi.size, p.photo
            FROM order_items AS oi
            LEFT JOIN products AS p ON p.id = oi.product_id
            WHERE oi.order_id = ?
            ORDER BY oi.id ASC
            """,
            (order["id"],)
        ).fetchall()

    header = [f"📦 Order #{order['id']}"]

    if is_admin_view:
        header.extend([
            f"👤 ឈ្មោះ៖ {order['name'] or 'មិនមាន'}",
            f"☎️ ទូរស័ព្ទ៖ {order['phone'] or 'មិនមាន'}",
            f"📍 អាសយដ្ឋាន៖ {order['address'] or 'មិនមាន'}"
        ])

        buttons = []
        if order["user_id"]:
            buttons.append(
                InlineKeyboardButton(
                    "👤 បើក Chat អតិថិជន",
                    url=f"tg://user?id={order['user_id']}"
                )
            )

        if order["phone"]:
            buttons.append(
                InlineKeyboardButton(
                    "☎️ ហៅទូរស័ព្ទ",
                    url=f"tel:{order['phone']}"
                )
            )

        keyboard = InlineKeyboardMarkup([buttons]) if buttons else None
    else:
        keyboard = None

    header.extend(["", "🛍️ ព័ត៌មានទំនិញ៖"])

    await message.reply_text(
        "\n".join(header),
        reply_markup=keyboard
    )

    if not items:
        await message.reply_text(
            "⚠️ Order នេះមិនមានព័ត៌មានទំនិញក្នុង order_items ទេ។"
        )
    else:
        for index, item in enumerate(items, 1):
            quantity = int(item["quantity"] or 0)
            price = float(item["price"] or 0)
            subtotal = price * quantity

            caption = (
                f"{index}. 👕 {item['name'] or 'មិនមានឈ្មោះ'}\n"
                f"📏 ទំហំ៖ {item['size'] or 'មិនបានកំណត់'}\n"
                f"💵 តម្លៃក្នុងមួយ៖ {money(price)}\n"
                f"🔢 ចំនួនកម្មង់៖ {quantity}\n"
                f"💰 សរុបមុខទំនិញ៖ {money(subtotal)}"
            )

            photo_id = item["photo"]

            if photo_id:
                try:
                    await message.reply_photo(
                        photo=photo_id,
                        caption=caption
                    )
                except Exception:
                    logger.exception(
                        "Could not send product photo for order %s",
                        order["id"]
                    )
                    await message.reply_text(
                        caption + "\n🖼️ មិនអាចបង្ហាញរូបទំនិញបានទេ។"
                    )
            else:
                await message.reply_text(
                    caption + "\n🖼️ មិនមានរូបទំនិញរក្សាទុកទេ។"
                )

    await message.reply_text(
        f"💰 សរុប Order៖ {money(order['total'] or 0)}\n"
        f"📌 ស្ថានភាព៖ {order['status'] or 'មិនទាន់កំណត់'}"
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    uid = q.from_user.id
    carts = context.application.bot_data.setdefault("carts", {})

    if data == "noop":
        return

    if data == "home":
        await q.message.reply_text(
            "🏠 ម៉ឺនុយ lB Store",
            reply_markup=main_menu()
        )

    elif data.startswith("category:"):
        category = data.split(":", 1)[1]
        if category in ("men", "women"):
            await show_products(q.message, category)

    elif data.startswith("size:"):
        try:
            _, pid_text, size = data.split(":", 2)
            pid = int(pid_text)
        except (ValueError, TypeError):
            await q.message.reply_text("ទិន្នន័យទំហំមិនត្រឹមត្រូវ។")
            return

        with db() as c:
            p = c.execute(
                "SELECT * FROM products WHERE id=?", (pid,)
            ).fetchone()

        if not p or p["stock"] <= 0:
            await q.message.reply_text("❌ អាវនេះអស់ស្តុកហើយ។")
            return

        allowed = [
            s.strip() for s in (p["sizes"] or "").split(",") if s.strip()
        ]
        if size not in allowed:
            await q.message.reply_text("ទំហំដែលបានជ្រើសមិនត្រឹមត្រូវ។")
            return

        user_cart = carts.setdefault(uid, {})
        key = (pid, size)
        new_qty = user_cart.get(key, 0) + 1
        total_for_product = (
            sum(qty for (cart_pid, _), qty in user_cart.items()
                if cart_pid == pid) + 1
        )

        if total_for_product > p["stock"]:
            await q.message.reply_text("❌ ចំនួនសរុបលើសស្តុកដែលមាន។")
            return

        user_cart[key] = new_qty
        await q.message.reply_text(
            f"✅ បានបន្ថែម {p['name']} ទំហំ {size} ទៅកន្ត្រក!",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🛒 មើលកន្ត្រក", callback_data="cart")
            ]])
        )

    elif data == "cart":
        await show_cart(q.message, context, uid)

    elif data == "clearcart":
        carts.pop(uid, None)
        await q.message.reply_text("🗑️ បានលុបកន្ត្រករួចរាល់។")

    elif data == "checkout":
        if q.message.chat.type != "private":
            await q.message.reply_text(
                "សូមបើក Bot ជាឯកជន ដើម្បីបញ្ជាទិញ។"
            )
            return
        if not carts.get(uid):
            await q.message.reply_text("កន្ត្រកនៅទទេ។")
            return
        context.user_data["step"] = "customer_name"
        await q.message.reply_text("សូមបញ្ចូលឈ្មោះអ្នកទិញ៖")

    elif data == "payment":
        await q.message.reply_text(
            "💳 សូមជ្រើសរើសធនាគារ៖",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("🔴 ABA", callback_data="aba"),
                    InlineKeyboardButton("🟡 អេស៊ីលីដា", callback_data="acleda")
                ]
            ])
        )

    elif data in ("aba", "acleda"):
        order_id = context.user_data.get("last_order")
        if not order_id:
            await q.message.reply_text(
                "សូមបញ្ជាទិញជាមុនសិន មុនពេលទូទាត់ប្រាក់។"
            )
            return

        file = ABA_QR if data == "aba" else ACLEDA_QR
        caption = (
            "🔴ABA\nឈ្មោះគណនី៖ VANNAK SAE"
            if data == "aba"
            else "🟡អេស៊ីលីដា\nឈ្មោះគណនី៖ សែ វណ្ណៈ"
        )

        if not file.exists():
            await q.message.reply_text(
                "រកមិនឃើញ QR Code។ សូមទាក់ទង Admin។"
            )
            return

        with open(file, "rb") as photo:
            await q.message.reply_photo(photo, caption=caption)

        context.user_data["step"] = "receipt"
        await q.message.reply_text(
            f"📸 សូមផ្ញើរូបបង្កាន់ដៃសម្រាប់ Order #{order_id}។"
        )

    elif data == "myorders":
        if is_admin(uid):
            with db() as c:
                rows = c.execute(
                    "SELECT * FROM orders ORDER BY id DESC LIMIT 50"
                ).fetchall()

            if not rows:
                await q.message.reply_text("📦 មិនទាន់មាន Order ទេ។")
                return

            for order in rows:
                await send_order_details(
                    q.message, order, is_admin_view=True
                )
        else:
            with db() as c:
                rows = c.execute(
                    """
                    SELECT * FROM orders
                    WHERE user_id=?
                    ORDER BY id DESC
                    LIMIT 10
                    """,
                    (uid,)
                ).fetchall()

            if not rows:
                await q.message.reply_text("អ្នកមិនទាន់មាន Order ទេ។")
                return

            for order in rows:
                await send_order_details(
                    q.message, order, is_admin_view=False
                )

    elif data == "contact":
        await q.message.reply_text(
            "📞 ទំនាក់ទំនង Admin lB Store\n\n"
            "☎️ លេខទី១៖ 0968584887\n"
            "☎️ លេខទី២៖ 0884758387"
        )

    elif data == "add":
        if not is_admin(uid):
            await q.message.reply_text("⛔ គ្មានសិទ្ធិ Admin ទេ។")
            return

        context.user_data.clear()
        context.user_data["admin_step"] = "category"
        await q.message.reply_text(
            "ជ្រើសរើសប្រភេទអាវ៖",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "👨 សម្រាប់បុរស", callback_data="addcat:men"
                )],
                [InlineKeyboardButton(
                    "👩 សម្រាប់នារី", callback_data="addcat:women"
                )]
            ])
        )

    elif data.startswith("addcat:"):
        if not is_admin(uid):
            return

        category = data.split(":", 1)[1]
        if category not in ("men", "women"):
            return

        context.user_data["pcategory"] = category
        context.user_data["admin_step"] = "name"
        await q.message.reply_text("សូមបញ្ចូលឈ្មោះអាវ៖")

    elif data == "orders":
        if not is_admin(uid):
            await q.message.reply_text("⛔ គ្មានសិទ្ធិ Admin ទេ។")
            return

        with db() as c:
            rows = c.execute(
                "SELECT * FROM orders ORDER BY id DESC LIMIT 20"
            ).fetchall()

        if not rows:
            await q.message.reply_text("មិនទាន់មាន Order ទេ។")
            return

        for order in rows:
            await send_order_details(
                q.message, order, is_admin_view=True
            )


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    value = (update.message.text or "").strip()
    admin_step = context.user_data.get("admin_step")
    step = context.user_data.get("step")

    if is_admin(uid) and admin_step:
        if admin_step == "name":
            if not value:
                await update.message.reply_text("សូមបញ្ចូលឈ្មោះអាវ។")
                return
            context.user_data["pname"] = value
            context.user_data["admin_step"] = "sizes"
            await update.message.reply_text(
                "បញ្ចូលទំហំដោយបំបែកសញ្ញាក្បៀស។ "
                "ឧទាហរណ៍៖ S,M,L,XL,XXL"
            )
            return

        elif admin_step == "sizes":
            sizes = [
                s.strip().upper() for s in value.split(",") if s.strip()
            ]
            if not sizes or len(sizes) > 20:
                await update.message.reply_text(
                    "សូមបញ្ចូលទំហំយ៉ាងហោចណាស់ ១។ "
                    "ឧទាហរណ៍៖ S,M,L,XL,XXL"
                )
                return
            context.user_data["psizes"] = ",".join(dict.fromkeys(sizes))
            context.user_data["admin_step"] = "price"
            await update.message.reply_text(
                "បញ្ចូលតម្លៃជាដុល្លារ ($)៖ ឧទាហរណ៍ 10.50"
            )
            return

        elif admin_step == "price":
            try:
                price = float(value.replace(",", "").replace("$", "").strip())
                if price <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                await update.message.reply_text(
                    "សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។ ឧទាហរណ៍៖ 10.50"
                )
                return
            context.user_data["pprice"] = price
            context.user_data["admin_step"] = "stock"
            await update.message.reply_text("បញ្ចូលចំនួនស្តុកសរុប៖")
            return

        elif admin_step == "stock":
            try:
                stock = int(value)
                if stock < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text(
                    "សូមបញ្ចូលចំនួនគត់ 0 ឬច្រើនជាងនេះ។"
                )
                return
            context.user_data["pstock"] = stock
            context.user_data["admin_step"] = "photo"
            await update.message.reply_text(
                "ផ្ញើរូបភាពអាវ ឬវាយ /skip។"
            )
            return

    if step == "customer_name":
        if not value:
            await update.message.reply_text("សូមបញ្ចូលឈ្មោះអ្នកទិញ។")
            return
        context.user_data["customer_name"] = value
        context.user_data["step"] = "customer_phone"
        await update.message.reply_text("សូមបញ្ចូលលេខទូរស័ព្ទ៖")

    elif step == "customer_phone":
        if not value:
            await update.message.reply_text("សូមបញ្ចូលលេខទូរស័ព្ទ។")
            return
        context.user_data["customer_phone"] = value
        context.user_data["step"] = "customer_address"
        await update.message.reply_text("សូមបញ្ចូលអាសយដ្ឋានដឹកជញ្ជូន៖")

    elif step == "customer_address":
        cart = context.application.bot_data.setdefault(
            "carts", {}
        ).get(uid, {})

        if not cart:
            await update.message.reply_text("កន្ត្រករបស់អ្នកនៅទទេ។")
            return

        total = 0
        valid_items = []

        with db() as c:
            quantities_by_product = {}
            for (pid, size), qty in cart.items():
                quantities_by_product[pid] = (
                    quantities_by_product.get(pid, 0) + qty
                )

            for pid, total_qty in quantities_by_product.items():
                p_check = c.execute(
                    "SELECT stock FROM products WHERE id=?", (pid,)
                ).fetchone()
                if not p_check or p_check["stock"] < total_qty:
                    await update.message.reply_text(
                        "ស្តុកមិនគ្រប់ទេ។ សូមពិនិត្យកន្ត្រកម្តងទៀត។"
                    )
                    return

            for (pid, size), qty in cart.items():
                p = c.execute(
                    "SELECT * FROM products WHERE id=?", (pid,)
                ).fetchone()
                if not p:
                    await update.message.reply_text(
                        "រកមិនឃើញទំនិញក្នុងកន្ត្រកទេ។"
                    )
                    return
                total += p["price"] * qty
                valid_items.append((p, size, qty))

            cur = c.execute(
                """
                INSERT INTO orders(user_id,name,phone,address,total)
                VALUES(?,?,?,?,?)
                """,
                (
                    uid,
                    context.user_data["customer_name"],
                    context.user_data["customer_phone"],
                    value,
                    total
                )
            )
            order_id = cur.lastrowid

            for product, size, qty in valid_items:
                c.execute(
                    """
                    INSERT INTO order_items(
                        order_id,product_id,name,price,quantity,size
                    )
                    VALUES(?,?,?,?,?,?)
                    """,
                    (
                        order_id,
                        product["id"],
                        product["name"],
                        product["price"],
                        qty,
                        size
                    )
                )
                c.execute(
                    "UPDATE products SET stock=stock-? WHERE id=?",
                    (qty, product["id"])
                )

        context.application.bot_data["carts"].pop(uid, None)
        context.user_data.clear()
        context.user_data["last_order"] = order_id

        await update.message.reply_text(
            f"✅ បានទទួលការបញ្ជាទិញដោយជោគជ័យ!\n"
                    # Notify admin about new order
        if ADMIN_ID:
            try:
                lines = [
                    f"📦 មាន Order ថ្មី #{order_id}",
                    "",
                    f"👤 ឈ្មោះ៖ {context.user_data.get('customer_name', '')}",
                    f"☎️ ទូរស័ព្ទ៖ {context.user_data.get('customer_phone', '')}",
                    f"📍 អាសយដ្ឋាន៖ {value}",
                    "",
                    "🛍️ ទំនិញដែលបានកម្មង់៖"
                ]

                for index, (product, size, qty) in enumerate(valid_items, 1):
                    lines.extend([
                        f"",
                        f"{index}. 👕 {product['name']}",
                        f"📏 ទំហំ៖ {size}",
                        f"🔢 ចំនួន៖ {qty}",
                        f"💵 តម្លៃ៖ {money(product['price'])}",
                        f"💰 សរុប៖ {money(product['price'] * qty)}"
                    ])

                lines.extend([
                    "",
                    f"💰 សរុប Order៖ {money(total)}",
                    "📌 ស្ថានភាព៖ បានទទួល Order"
                ])

                await context.bot.send_message(
                    chat_id=ADMIN_ID,
                    text="\n".join(lines),
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton(
                            "👤 បើក Chat អតិថិជន",
                            url=f"tg://user?id={uid}"
                        )
                    ]])
                )

            except Exception:
                logger.exception("Failed to notify admin about new order")
            f"📦 លេខ Order៖ #{order_id}\n"
            f"💰 សរុប៖ {money(total)}\n\n"
            f"សូមជ្រើសរើសធនាគារដើម្បីទូទាត់៖",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("🔴 ABA", callback_data="aba"),
                    InlineKeyboardButton("🟡 អេស៊ីលីដា", callback_data="acleda")
                ]
            ])
        )


async def save_product(update, context):
    name = context.user_data["pname"]
    price = context.user_data["pprice"]
    stock = context.user_data["pstock"]
    category = context.user_data["pcategory"]
    sizes = context.user_data["psizes"]
    photo_id = context.user_data.pop("pending_photo", None)

    with db() as c:
        c.execute(
            """
            INSERT INTO products(name,price,stock,photo,category,sizes)
            VALUES(?,?,?,?,?,?)
            """,
            (name, price, stock, photo_id, category, sizes)
        )

    context.user_data.clear()
    label = "បុរស" if category == "men" else "នារី"

    await update.message.reply_text(
        f"✅ បានបន្ថែមអាវសម្រាប់{label}រួចរាល់!\n"
        f"👕 {name}\n"
        f"📏 ទំហំ៖ {sizes}\n"
        f"💵 តម្លៃ៖ {money(price)}\n"
        f"📦 ស្តុក៖ {stock}",
        reply_markup=admin_menu()
    )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if is_admin(uid) and context.user_data.get("admin_step") == "photo":
        context.user_data["pending_photo"] = update.message.photo[-1].file_id
        await save_product(update, context)
        return

    if context.user_data.get("step") == "receipt":
        order_id = context.user_data.get("last_order")
        if not order_id:
            await update.message.reply_text("រកមិនឃើញ Order។")
            return

        photo_id = update.message.photo[-1].file_id
        with db() as c:
            c.execute(
                """
                UPDATE orders
                SET receipt=?, status=?
                WHERE id=? AND user_id=?
                """,
                (
                    photo_id,
                    "បានទទួលបង្កាន់ដៃ - រង់ចាំផ្ទៀងផ្ទាត់",
                    order_id,
                    uid
                )
            )

        context.user_data.pop("step", None)
        await update.message.reply_text(
            "📨 បានទទួលរូបបង្កាន់ដៃហើយ! "
            "សូមរង់ចាំការផ្ទៀងផ្ទាត់ការទូទាត់។"
        )

        if ADMIN_ID:
            try:
                user = update.effective_user
                customer_name = user.full_name or str(uid)

                await context.bot.send_photo(
                    chat_id=ADMIN_ID,
                    photo=photo_id,
                    caption=(
                        f"បង្កាន់ដៃថ្មី Order #{order_id}\n"
                        f'👤 អតិថិជន៖ <a href="tg://user?id={uid}">{customer_name}</a>'
                    ),
                    parse_mode="HTML"
                )
            except Exception:
                logger.exception("Could not notify admin about receipt")


async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if (
        not is_admin(update.effective_user.id)
        or context.user_data.get("admin_step") != "photo"
    ):
        return
    await save_product(update, context)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("បានបោះបង់ដំណើរការ។")


async def run_bot():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing")

    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin))
    application.add_handler(CommandHandler("dbcheck", dbcheck))
    application.add_handler(CommandHandler("skip", skip_photo))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CallbackQueryHandler(buttons))
    application.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler)
    )

    async def error_handler(update, context):
        logger.error(
            "Telegram handler error",
            exc_info=(type(context.error), context.error, context.error.__traceback__)
        )

    application.add_error_handler(error_handler)

    await application.initialize()
    await application.start()

    try:
        await application.updater.start_polling(
            drop_pending_updates=False,
            poll_interval=1,
            timeout=30
        )
        logger.info("lB Store Bot polling started successfully")
        await asyncio.Event().wait()

    finally:
        if application.updater.running:
            await application.updater.stop()
        if application.running:
            await application.stop()
        await application.shutdown()


def bot_thread():
    while True:
        try:
            logger.info("Starting lB Store Telegram Bot")
            asyncio.run(run_bot())
        except Exception:
            logger.exception("Bot stopped. Restarting in 10 seconds")
        logger.info("Waiting 10 seconds before restarting")
        time.sleep(10)


if TOKEN:
    threading.Thread(
        target=bot_thread,
        daemon=True,
        name="telegram-bot"
    ).start()
else:
    logger.error("BOT_TOKEN is missing!")
