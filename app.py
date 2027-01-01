
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    step = context.user_data.get("step")
    a_step = context.user_data.get("admin_step")
    value = (update.message.text or "").strip()

    if is_admin(uid) and a_step:

        if a_step == "name":
            context.user_data["pname"] = value
            context.user_data["admin_step"] = "price"
            await update.message.reply_text("បញ្ចូលតម្លៃជារៀល៖")
            return

        elif a_step == "price":
            try:
                price = float(value.replace(",", ""))
                if not price > 0:
                    raise ValueError
            except (ValueError, TypeError):
                await update.message.reply_text(
                    "សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។ ឧទាហរណ៍៖ 40000"
                )
                return

            context.user_data["pprice"] = price
            context.user_data["admin_step"] = "stock"
            await update.message.reply_text("បញ្ចូលចំនួនស្តុក៖")
            return

        elif a_step == "stock":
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
                "ផ្ញើរូបភាពទំនិញ ឬវាយ /skip។"
            )
            return

        elif a_step == "edit_name":
            context.user_data["pname"] = value
            context.user_data["admin_step"] = "edit_price"
            await update.message.reply_text("បញ្ចូលតម្លៃថ្មី៖")
            return

        elif a_step == "edit_price":
            try:
                price = float(value.replace(",", ""))
                if not price > 0:
                    raise ValueError
            except (ValueError, TypeError):
                await update.message.reply_text(
                    "សូមបញ្ចូលតម្លៃជាលេខវិជ្ជមាន។ ឧទាហរណ៍៖ 40000"
                )
                return

            context.user_data["pprice"] = price
            context.user_data["admin_step"] = "edit_stock"
            await update.message.reply_text("បញ្ចូលស្តុកថ្មី៖")
            return

        elif a_step == "edit_stock":
            try:
                stock = int(value)
                if stock < 0:
                    raise ValueError
            except ValueError:
                await update.message.reply_text(
                    "សូមបញ្ចូលចំនួនស្តុកត្រឹមត្រូវ។"
                )
                return

            pid = context.user_data["edit_id"]
            with db() as c:
                c.execute(
                    "UPDATE products SET name=?, price=?, stock=? WHERE id=?",
                    (
                        context.user_data["pname"],
                        context.user_data["pprice"],
                        stock,
                        pid
                    )
                )

            context.user_data.clear()
            await update.message.reply_text(
                "✅ បានកែព័ត៌មានទំនិញរួចរាល់។",
                reply_markup=admin_menu()
            )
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
                p = c.execute(
                    "SELECT * FROM products WHERE id=?", (pid,)
                ).fetchone()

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
                (
                    uid,
                    context.user_data["customer_name"],
                    context.user_data["customer_phone"],
                    value,
                    total
                )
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
