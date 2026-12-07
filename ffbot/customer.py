"""Mijoz tomoni: menyu, savatcha, buyurtma berish, buyurtmalar tarixi, baho."""
from . import core, db, ui
from .core import b, e, ik, rk, money, q, q1, x, S, Si
from .db import now_s, get_state, set_state


def bot():
    return ui.BOT


# ------------------------------------------------------------------ boshlash
def ensure_user(u):
    name = " ".join(filter(None, [u.get("first_name"), u.get("last_name")])) or u.get("username") or str(u["id"])
    db.x("""INSERT INTO users(id,name,joined,last_seen) VALUES(?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name,last_seen=excluded.last_seen,blocked=0""",
         (u["id"], name, now_s(), now_s()))
    return name


def start(m):
    uid = m["from"]["id"]
    name = ensure_user(m["from"])
    db.set_state(uid, None)
    txt = ("<b>Assalomu alaykum, %s! 👋</b>\n\n<b>%s</b> botiga xush kelibsiz.\n%s\n\n"
           "⏰ Ish vaqti: %s\n%s") % (e(m["from"].get("first_name") or name), e(S("shop_name")), e(S("welcome")), core.hours_text(),
                                     "" if core.shop_open() else "\n🌙 Hozir yopiqmiz, lekin menyuni ko'rib chiqishingiz mumkin.")
    bot().send(uid, txt, core.main_menu(uid))
    bot().send(uid, "Buyurtma berish uchun quyidagi tugmani bosing 👇", ik([[b("🍽 Menyuni ochish", "m")]]))


# ------------------------------------------------------------------ menyu
def menu(chat, msg=None):
    cats = q("SELECT c.id,c.name FROM cats c WHERE c.active=1 AND EXISTS(SELECT 1 FROM products p WHERE p.cat_id=c.id AND p.active=1) ORDER BY c.sort,c.id")
    rows = []
    if q1("SELECT 1 FROM products WHERE active=1 AND sold>0 LIMIT 1"):
        rows.append([b("🔥 Ommabop taomlar", "c|0")])
    row = []
    for c in cats:
        row.append(b(c["name"], "c|%d" % c["id"]))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    n = len(core.cart_rows(chat))
    if n:
        rows.append([b("🛒 Savatcha (%d) — %s" % (n, money(core.cart_subtotal(chat))), "cv")])
    text = "🍽 <b>Menyu</b>\nKategoriyani tanlang:" if cats else "Hozircha menyuda mahsulot yo'q."
    kb = ik(rows)
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(chat, text, kb)


def category(chat, msg, cid):
    if cid == 0:
        title = "🔥 Ommabop taomlar"
        prods = q("SELECT * FROM products WHERE active=1 AND sold>0 ORDER BY sold DESC LIMIT 8")
    else:
        c = q1("SELECT name FROM cats WHERE id=?", (cid,))
        title = c["name"] if c else "Kategoriya"
        prods = q("SELECT * FROM products WHERE cat_id=? AND active=1 ORDER BY sort,id", (cid,))
    rows = []
    for p in prods:
        out = p["stock"] is not None and p["stock"] <= 0
        rows.append([b("⛔ %s (tugagan)" % p["name"], "out") if out else b("%s — %s" % (p["name"], money(p["price"])), "p|%d|1" % p["id"])])
    rows.append([b("⬅️ Kategoriyalar", "m")])
    ui.show(msg, "<b>%s</b>\nTaomni tanlang:" % e(title), ik(rows))


def product_card(chat, msg, pid, n=1, back=None):
    p = q1("SELECT * FROM products WHERE id=?", (pid,))
    if not p or not p["active"]:
        ui.show(msg, "Bu mahsulot hozir mavjud emas.", ik([[b("⬅️ Menyu", "m")]]))
        return
    mx = 20 if p["stock"] is None else max(0, min(20, p["stock"]))
    n = max(1, min(n, mx or 1))
    fav = q1("SELECT 1 FROM favs WHERE uid=? AND pid=?", (chat, pid))
    text = "<b>%s</b>\n%s\n\n💰 <b>%s</b>" % (e(p["name"]), e(p["descr"]), money(p["price"]))
    if p["stock"] is not None and p["stock"] <= 5:
        text += "\n⚠️ Faqat %d ta qoldi" % p["stock"]
    incart = q1("SELECT qty FROM carts WHERE uid=? AND pid=?", (chat, pid))
    if incart:
        text += "\n🛒 Savatchada: %d ta" % incart["qty"]
    rows = [
        [b("➖", "pq|%d|%d" % (pid, n - 1)), b("%d ta" % n, "noop"), b("➕", "pq|%d|%d" % (pid, n + 1))],
        [b("🛒 Savatchaga • %s" % money(p["price"] * n), "pa|%d|%d" % (pid, n))],
        [b("⭐ Sevimlidan olish" if fav else "☆ Sevimlilarga", "fv|%d|%d" % (pid, n)), b("⬅️ Orqaga", "c|%d" % p["cat_id"])],
    ]
    cnt = len(core.cart_rows(chat))
    if cnt:
        rows.append([b("🧺 Savatcha (%d) — %s" % (cnt, money(core.cart_subtotal(chat))), "cv")])
    kb = ik(rows)
    ref = ui.photo_ref(p)
    if ref:
        ui.show(msg, text, kb, photo=ref, pid=pid)
    else:
        ui.show(msg, text, kb)


def add_to_cart(uid, pid, n):
    p = q1("SELECT * FROM products WHERE id=? AND active=1", (pid,))
    if not p:
        return "Mahsulot topilmadi"
    cur = q1("SELECT qty FROM carts WHERE uid=? AND pid=?", (uid, pid))
    have = cur["qty"] if cur else 0
    total = have + n
    if p["stock"] is not None and total > p["stock"]:
        total = p["stock"]
        if total <= have:
            return "Omborda faqat %d ta qolgan" % p["stock"]
    total = min(total, 50)
    x("INSERT INTO carts(uid,pid,qty) VALUES(?,?,?) ON CONFLICT(uid,pid) DO UPDATE SET qty=excluded.qty", (uid, pid, total))
    return None


# ------------------------------------------------------------------ sevimlilar
def favorites(chat, msg=None):
    rows = q("SELECT p.* FROM favs f JOIN products p ON p.id=f.pid WHERE f.uid=? AND p.active=1 ORDER BY p.name", (chat,))
    if not rows:
        text, kb = "⭐ Sevimli taomlaringiz hali yo'q.\nTaom kartasidagi «☆ Sevimlilarga» tugmasini bosing.", ik([[b("🍽 Menyu", "m")]])
    else:
        text = "⭐ <b>Sevimli taomlaringiz</b>"
        kb = ik([[b("%s — %s" % (p["name"], money(p["price"])), "p|%d|1" % p["id"])] for p in rows])
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(chat, text, kb)


# ------------------------------------------------------------------ savatcha
def cart_text(uid):
    rows = core.cart_rows(uid)
    if not rows:
        return "🛒 Savatchangiz bo'sh.\nMenyudan taom tanlang 👇", ik([[b("🍽 Menyu", "m")]])
    L = ["🛒 <b>Savatchangiz</b>\n"]
    kb = []
    for i, r in enumerate(rows, 1):
        L.append("%d. %s\n    %d × %s = <b>%s</b>" % (i, e(r["name"]), r["qty"], money(r["price"]), money(r["price"] * r["qty"])))
        kb.append([b("➖", "cq|%d|-1" % r["pid"]), b("%s ×%d" % (r["name"][:18], r["qty"]), "noop"), b("➕", "cq|%d|1" % r["pid"]), b("❌", "cx|%d" % r["pid"])])
    sub = core.cart_subtotal(uid)
    L.append("\nMahsulotlar: <b>%s</b>" % money(sub))
    u = q1("SELECT promo FROM users WHERE id=?", (uid,))
    if u and u["promo"]:
        p, msg_ = core.check_promo(u["promo"], uid, sub)
        if p:
            L.append("🎟 Promokod %s: −%s" % (e(p["code"]), money(core.promo_discount(p, sub))))
            kb.append([b("🎟 Promokodni olib tashlash (%s)" % p["code"], "prx")])
        else:
            db.x("UPDATE users SET promo=NULL WHERE id=?", (uid,))
            kb.append([b("🎟 Promokod kiritish", "pr")])
    else:
        kb.append([b("🎟 Promokod kiritish", "pr")])
    L.append("🚚 Yetkazib berish narxi keyingi bosqichda hisoblanadi.")
    kb.append([b("✅ Buyurtma berish", "co")])
    kb.append([b("🍽 Yana qo'shish", "m"), b("🧹 Tozalash", "cc")])
    return "\n".join(L), ik(kb)


def cart_view(chat, msg=None):
    notes = core.cart_clean(chat)
    text, kb = cart_text(chat)
    if notes:
        text = "⚠️ " + "; ".join(notes) + "\n\n" + text
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(chat, text, kb)


# ------------------------------------------------------------------ buyurtma berish
def checkout_start(uid, msg):
    if not core.shop_open():
        return "Hozir yopiqmiz. Ish vaqti: %s" % core.hours_text()
    notes = core.cart_clean(uid)
    if not core.cart_rows(uid):
        return "Savatcha bo'sh"
    u = q1("SELECT promo FROM users WHERE id=?", (uid,))
    t = core.calc(uid, "pickup", u["promo"] if u else None)
    if t["sub"] - t["disc"] < Si("min_order"):
        return "Minimal buyurtma summasi: %s" % money(Si("min_order"))
    set_state(uid, "co_kind", {})
    rows = [[b("🛵 Yetkazib berish", "ck|delivery")]]
    if Si("pickup"):
        rows[0].append(b("🏃 Olib ketaman", "ck|pickup"))
    rows.append([b("⬅️ Savatchaga qaytish", "cv")])
    ui.show(msg, "🚚 <b>Qanday qabul qilasiz?</b>\n\n🛵 Yetkazib berish — %s (%s dan yuqori buyurtmada bepul)\n🏃 Olib ketish — bepul" %
            (money(Si("delivery_fee")), money(Si("free_over"))), ik(rows))
    return None


def choose_kind(uid, msg, kind):
    step, data = get_state(uid)
    if step is None:
        return
    data["kind"] = kind
    set_state(uid, "co_phone", data)
    u = q1("SELECT phone FROM users WHERE id=?", (uid,))
    if u and u["phone"]:
        ui.show(msg, "📞 Telefon raqamingiz: <b>%s</b>\nShu raqam to'g'rimi?" % e(u["phone"]),
                ik([[b("✅ Ha, to'g'ri", "ph|1"), b("✏️ Boshqa raqam", "ph|0")], [b("❌ Bekor qilish", "no")]]))
    else:
        ask_phone(uid, msg)


def ask_phone(uid, msg=None):
    if msg:
        ui.BOT.delete(msg["chat"]["id"], msg["message_id"])
    bot().send(uid, "📱 Telefon raqamingizni yuboring (tugmani bosing yoki +998901234567 ko'rinishida yozing):",
               rk([[{"text": "📱 Raqamni yuborish", "request_contact": True}], ["❌ Bekor qilish"]], True))


def after_phone(uid, phone):
    step, data = get_state(uid)
    if step != "co_phone":
        return
    db.x("UPDATE users SET phone=? WHERE id=?", (phone, uid))
    data["phone"] = phone
    if data.get("kind") == "delivery":
        ask_address(uid, data)
    else:
        data["address"] = None
        ask_payment(uid, data)


def ask_address(uid, data):
    set_state(uid, "co_addr", data)
    saved = q("SELECT * FROM addrs WHERE uid=? ORDER BY id DESC LIMIT 3", (uid,))
    bot().send(uid, "📍 <b>Yetkazib berish manzili</b>\nLokatsiyangizni yuboring yoki manzilni yozing (ko'cha, uy, xonadon).",
               rk([[{"text": "📍 Lokatsiyani yuborish", "request_location": True}], ["❌ Bekor qilish"]], True))
    if saved:
        bot().send(uid, "Yoki saqlangan manzillardan birini tanlang:",
                   ik([[b("🏠 " + (a["text"] or "Lokatsiya")[:40], "ad|%d" % a["id"])] for a in saved]))


def got_location(uid, loc):
    step, data = get_state(uid)
    if step != "co_addr":
        return
    data["lat"], data["lng"] = loc["latitude"], loc["longitude"]
    set_state(uid, "co_addr_text", data)
    bot().send(uid, "✅ Lokatsiya qabul qilindi.\nEndi qo'shimcha manzil (uy, xonadon, qavat, mo'ljal) yozing yoki pastdagi tugmani bosing.",
               ik([[b("Lokatsiya yetarli ➡️", "adl")]]))


def got_address_text(uid, text):
    step, data = get_state(uid)
    text = (text or "").strip()
    if len(text) < 4:
        bot().send(uid, "Manzil juda qisqa. Iltimos, to'liqroq yozing.")
        return
    data["address"] = text[:200]
    save_address(uid, data)
    ask_payment(uid, data)


def save_address(uid, data):
    if data.get("address") and not q1("SELECT 1 FROM addrs WHERE uid=? AND text=?", (uid, data["address"])):
        db.x("INSERT INTO addrs(uid,text,lat,lng) VALUES(?,?,?,?)", (uid, data["address"], data.get("lat"), data.get("lng")))


def use_saved_address(uid, aid):
    step, data = get_state(uid)
    a = q1("SELECT * FROM addrs WHERE id=? AND uid=?", (aid, uid))
    if not a or step not in ("co_addr", "co_addr_text"):
        return
    data["address"], data["lat"], data["lng"] = a["text"], a["lat"], a["lng"]
    ask_payment(uid, data)


def location_only(uid):
    step, data = get_state(uid)
    if step != "co_addr_text":
        return
    data["address"] = "Lokatsiya orqali (%.5f, %.5f)" % (data["lat"], data["lng"])
    save_address(uid, data)
    ask_payment(uid, data)


def ask_payment(uid, data):
    set_state(uid, "co_pay", data)
    rows = []
    if Si("pay_cash"):
        rows.append([b(core.PAY_LABEL["cash"], "pm|cash")])
    if Si("pay_card"):
        rows.append([b(core.PAY_LABEL["card"], "pm|card")])
    if Si("pay_online") and core.PROVIDER_TOKEN:
        rows.append([b(core.PAY_LABEL["online"], "pm|online")])
    if not rows:
        rows.append([b(core.PAY_LABEL["cash"], "pm|cash")])
    rows.append([b("❌ Bekor qilish", "no")])
    bot().send(uid, "💳 <b>To'lov usulini tanlang:</b>", ik(rows))


def choose_payment(uid, msg, pay):
    step, data = get_state(uid)
    if step != "co_pay":
        return
    data["payment"] = pay
    u = q1("SELECT bonus FROM users WHERE id=?", (uid,))
    if u and u["bonus"] > 0:
        pr = q1("SELECT promo FROM users WHERE id=?", (uid,))
        t = core.calc(uid, data["kind"], pr["promo"] if pr else None, True)
        if t["bonus"] > 0:
            set_state(uid, "co_bonus", data)
            ui.show(msg, "💎 Sizda <b>%s</b> bonus bor.\nBuyurtmada <b>%s</b> ni ishlatasizmi?" % (money(u["bonus"]), money(t["bonus"])),
                    ik([[b("✅ Ha, ishlataman", "bn|1"), b("Yo'q", "bn|0")]]))
            return
    ask_comment(uid, data, msg)


def choose_bonus(uid, msg, use):
    step, data = get_state(uid)
    if step != "co_bonus":
        return
    data["use_bonus"] = bool(use)
    ask_comment(uid, data, msg)


def ask_comment(uid, data, msg=None):
    set_state(uid, "co_comment", data)
    text = "💬 Buyurtmaga izoh yozing (masalan: «achchiq sous qo'shing», «qo'ng'iroq qilmang») yoki o'tkazib yuboring."
    kb = ik([[b("⏭ O'tkazib yuborish", "cs")]])
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(uid, text, kb)


def got_comment(uid, text, msg=None):
    step, data = get_state(uid)
    if step != "co_comment":
        return
    data["comment"] = (text or "").strip()[:300]
    confirm_screen(uid, data, msg)


def preview(uid, data):
    pr = q1("SELECT promo FROM users WHERE id=?", (uid,))
    t = core.calc(uid, data["kind"], pr["promo"] if pr else None, data.get("use_bonus"))
    L = ["📋 <b>Buyurtmani tekshiring</b>\n"]
    for r in core.cart_rows(uid):
        L.append("• %s × %d = %s" % (e(r["name"]), r["qty"], money(r["price"] * r["qty"])))
    L.append("")
    L.append("🚚 %s" % ("Yetkazib berish" if data["kind"] == "delivery" else "Olib ketish"))
    if data["kind"] == "delivery":
        L.append("📍 %s" % e(data.get("address")))
    L.append("📞 %s" % e(data.get("phone")))
    L.append("💳 %s" % core.PAY_LABEL.get(data.get("payment"), ""))
    if data.get("comment"):
        L.append("💬 %s" % e(data["comment"]))
    L.append("")
    L.append("Mahsulotlar: %s" % money(t["sub"]))
    if t["disc"]:
        L.append("Chegirma: −%s" % money(t["disc"]))
    if t["bonus"]:
        L.append("Bonus: −%s" % money(t["bonus"]))
    if data["kind"] == "delivery":
        L.append("Yetkazib berish: %s" % (money(t["fee"]) if t["fee"] else "bepul"))
    L.append("<b>Jami: %s</b>" % money(t["total"]))
    return "\n".join(L), t


def confirm_screen(uid, data, msg=None):
    set_state(uid, "co_confirm", data)
    text, t = preview(uid, data)
    kb = ik([[b("✅ Tasdiqlash", "ok")], [b("❌ Bekor qilish", "no")]])
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(uid, text, kb)


def abort_checkout(uid):
    set_state(uid, None)
    bot().send(uid, "Buyurtma bekor qilindi. Savatchangiz saqlandi.", core.main_menu(uid))


def place_order(uid, msg):
    """Buyurtmani yaratadi. Xato bo'lsa matn qaytaradi."""
    step, data = get_state(uid)
    if step != "co_confirm":
        return "Buyurtma jarayoni tugagan. Savatchadan qayta boshlang."
    if not core.shop_open():
        return "Hozir yopiqmiz."
    core.cart_clean(uid)
    rows = core.cart_rows(uid)
    if not rows:
        return "Savatcha bo'sh"
    pr = q1("SELECT promo FROM users WHERE id=?", (uid,))
    t = core.calc(uid, data["kind"], pr["promo"] if pr else None, data.get("use_bonus"))
    if t["sub"] - t["disc"] < Si("min_order"):
        return "Minimal buyurtma summasi: %s" % money(Si("min_order"))
    u = q1("SELECT * FROM users WHERE id=?", (uid,))
    status = "pending_pay" if data["payment"] == "online" else "new"
    with db.tx() as c:
        for r in rows:  # ombor qoldig'ini tekshirish va kamaytirish
            if r["stock"] is not None:
                cur = c.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?", (r["qty"], r["pid"], r["qty"]))
                if cur.rowcount == 0:
                    raise_msg = "«%s» omborda yetarli emas" % r["name"]
                    c.rollback()
                    return raise_msg
        if t["bonus"]:
            cur = c.execute("UPDATE users SET bonus=bonus-? WHERE id=? AND bonus>=?", (t["bonus"], uid, t["bonus"]))
            if cur.rowcount == 0:
                c.rollback()
                return "Bonus yetarli emas"
        oid = c.execute("""INSERT INTO orders(uid,name,phone,kind,address,lat,lng,payment,subtotal,fee,discount,bonus_used,total,promo,comment,status,created,updated)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (uid, u["name"], data.get("phone"), data["kind"], data.get("address"), data.get("lat"), data.get("lng"), data["payment"],
                         t["sub"], t["fee"], t["disc"], t["bonus"], t["total"], t["promo"], data.get("comment"), status, now_s(), now_s())).lastrowid
        for r in rows:
            c.execute("INSERT INTO order_items(order_id,pid,name,price,qty) VALUES(?,?,?,?,?)", (oid, r["pid"], r["name"], r["price"], r["qty"]))
            c.execute("UPDATE products SET sold=sold+? WHERE id=?", (r["qty"], r["pid"]))
        if t["promo"]:
            c.execute("INSERT OR IGNORE INTO promo_use(code,uid) VALUES(?,?)", (t["promo"], uid))
            c.execute("UPDATE promos SET used=used+1, uses_left=CASE WHEN uses_left IS NULL THEN NULL ELSE uses_left-1 END WHERE code=?", (t["promo"],))
        c.execute("DELETE FROM carts WHERE uid=?", (uid,))
        c.execute("UPDATE users SET promo=NULL WHERE id=?", (uid,))
    set_state(uid, None)
    from . import staff
    if status == "pending_pay":
        ui.show(msg, "✅ Buyurtma #%d yaratildi. Endi to'lovni amalga oshiring 👇" % oid)
        send_invoice(uid, oid)
    else:
        ui.show(msg, "✅ <b>Buyurtmangiz qabul qilindi!</b>\n\n" + core.order_text(oid),
                ik([[b("📦 Buyurtmalarim", "mol")]]))
        bot().send(uid, "Buyurtma holati haqida shu yerda xabar beramiz 🔔", core.main_menu(uid))
        staff.notify_new_order(oid)
    return None


# ------------------------------------------------------------------ onlayn to'lov
def send_invoice(uid, oid):
    o = q1("SELECT * FROM orders WHERE id=?", (oid,))
    bot().try_call("sendInvoice", chat_id=uid, title="Buyurtma #%d" % oid, description="%s — buyurtma to'lovi" % S("shop_name"),
                   payload="order:%d" % oid, provider_token=core.PROVIDER_TOKEN, currency="UZS",
                   prices=[{"label": "Jami", "amount": int(o["total"]) * 100}])


def pre_checkout(pcq):
    try:
        oid = int(pcq["invoice_payload"].split(":")[1])
    except (ValueError, IndexError):
        oid = 0
    o = q1("SELECT status FROM orders WHERE id=?", (oid,))
    ok = bool(o and o["status"] == "pending_pay")
    bot().try_call("answerPreCheckoutQuery", pre_checkout_query_id=pcq["id"], ok=ok,
                   error_message=None if ok else "Buyurtma topilmadi yoki bekor qilingan")


def paid(m):
    sp = m["successful_payment"]
    try:
        oid = int(sp["invoice_payload"].split(":")[1])
    except (ValueError, IndexError):
        return
    cur = db.x("UPDATE orders SET pay_status='paid', status='new', updated=? WHERE id=? AND status='pending_pay'", (now_s(), oid))
    if cur.rowcount:
        uid = m["from"]["id"]
        bot().send(uid, "✅ To'lov qabul qilindi!\n\n" + core.order_text(oid), core.main_menu(uid))
        from . import staff
        staff.notify_new_order(oid)


# ------------------------------------------------------------------ buyurtmalarim
def my_orders(chat, msg=None):
    rows = q("SELECT id,total,status,created FROM orders WHERE uid=? ORDER BY id DESC LIMIT 8", (chat,))
    if not rows:
        text, kb = "📦 Sizda hali buyurtmalar yo'q.", ik([[b("🍽 Menyu", "m")]])
    else:
        text = "📦 <b>Buyurtmalaringiz</b>\nBatafsil ko'rish uchun tanlang:"
        kb = ik([[b("#%d • %s • %s" % (r["id"], core.STATUS.get(r["status"], r["status"]), money(r["total"])), "mo|%d" % r["id"])] for r in rows])
    if msg:
        ui.show(msg, text, kb)
    else:
        bot().send(chat, text, kb)


def order_view(uid, msg, oid):
    o = q1("SELECT * FROM orders WHERE id=? AND uid=?", (oid, uid))
    if not o:
        return ui.show(msg, "Buyurtma topilmadi.")
    rows = [[b("🔁 Qayta buyurtma", "ro|%d" % oid)]]
    if o["status"] in ("new", "pending_pay"):
        rows.append([b("❌ Bekor qilish", "cn|%d" % oid)])
    rows.append([b("⬅️ Buyurtmalarim", "mol")])
    ui.show(msg, core.order_text(oid), ik(rows))


def reorder(uid, msg, oid):
    o = q1("SELECT 1 FROM orders WHERE id=? AND uid=?", (oid, uid))
    if not o:
        return
    for it in core.order_items(oid):
        add_to_cart(uid, it["pid"], it["qty"])
    cart_view(uid, msg)


def customer_cancel(uid, msg, oid):
    from . import staff
    o = q1("SELECT status FROM orders WHERE id=? AND uid=?", (oid, uid))
    if not o or o["status"] not in ("new", "pending_pay"):
        return "Bu buyurtmani endi bekor qilib bo'lmaydi. Operator bilan bog'laning."
    staff.cancel_order(oid, "Mijoz tomonidan bekor qilindi", by_customer=True)
    ui.show(msg, "❌ Buyurtma #%d bekor qilindi." % oid, ik([[b("⬅️ Buyurtmalarim", "mol")]]))
    return None


# ------------------------------------------------------------------ baho
def ask_rating(uid, oid):
    bot().send(uid, "🙏 Buyurtma #%d uchun rahmat!\nXizmatimizni baholang:" % oid,
               ik([[b("⭐" * i if i < 5 else "⭐⭐⭐⭐⭐", "rt|%d|%d" % (oid, i)) for i in (1, 2, 3)],
                   [b("⭐" * i, "rt|%d|%d" % (oid, i)) for i in (4, 5)]]))


def got_rating(uid, msg, oid, n):
    o = q1("SELECT rating FROM orders WHERE id=? AND uid=?", (oid, uid))
    if not o or o["rating"]:
        return ui.show(msg, "Bahoyingiz uchun rahmat! 🙏")
    db.x("UPDATE orders SET rating=? WHERE id=?", (n, oid))
    if n <= 3:
        set_state(uid, "rate_text", {"oid": oid})
        ui.show(msg, "Bahoyingiz uchun rahmat. Nima yoqmadi? Qisqacha yozib qoldiring, yaxshilaymiz:", ik([[b("⏭ O'tkazib yuborish", "rtx")]]))
        from . import staff
        staff.alert_admins("⚠️ Past baho: %d ⭐ — buyurtma #%d" % (n, oid))
    else:
        ui.show(msg, "Rahmat! Bahoyingiz: %s\nYana kutib qolamiz 🍔" % ("⭐" * n))


def rating_text(uid, text):
    step, data = get_state(uid)
    oid = data.get("oid")
    set_state(uid, None)
    if oid:
        db.x("UPDATE orders SET rating_text=? WHERE id=? AND uid=?", ((text or "")[:500], oid, uid))
        from . import staff
        staff.alert_admins("💬 Mijoz fikri (buyurtma #%d): %s" % (oid, e(text)))
    bot().send(uid, "Fikringiz uchun rahmat! 🙏", core.main_menu(uid))


# ------------------------------------------------------------------ boshqa bo'limlar
def promos(chat):
    rows = q("SELECT * FROM news WHERE active=1 ORDER BY id DESC LIMIT 5")
    if not rows:
        bot().send(chat, "🎁 Hozircha faol aksiyalar yo'q. Yangiliklarni kuzatib boring!")
        return
    for n in rows:
        text = "🎁 <b>%s</b>\n%s" % (e(n["title"]), e(n["text"]))
        if n["photo_id"]:
            bot().try_call("sendPhoto", chat_id=chat, photo=n["photo_id"], caption=text, parse_mode="HTML")
        else:
            bot().send(chat, text)


def bonus_info(chat):
    u = q1("SELECT bonus FROM users WHERE id=?", (chat,))
    bot().send(chat, "💎 <b>Bonuslaringiz: %s</b>\n\nHar bir yetkazilgan buyurtma uchun %s%% keshbek bonus beriladi. "
                     "Bonusni keyingi buyurtmada to'lovning %s%% igacha ishlatishingiz mumkin." %
               (money(u["bonus"] if u else 0), Si("cashback_pct"), Si("bonus_max_pct")))


def contact_info(chat):
    t = "☎️ <b>%s</b>\n\n📞 %s\n📍 %s\n⏰ Ish vaqti: %s\n%s" % (
        e(S("shop_name")), e(S("phone")), e(S("address")), core.hours_text(), "🟢 Hozir ochiq" if core.shop_open() else "🔴 Hozir yopiq")
    bot().send(chat, t)
    if S("lat") and S("lng"):
        try:
            bot().try_call("sendLocation", chat_id=chat, latitude=float(S("lat")), longitude=float(S("lng")))
        except ValueError:
            pass
