"""Oshxona, kuryer va buyurtma holatlari: bildirishnomalar, kartalar, holat o'zgartirish."""
import logging

from . import core, db, ui
from .core import b, e, ik, money, q, q1, x, S, Si
from .db import now_s

log = logging.getLogger("ff.staff")

NEXT = {"new": "accepted", "accepted": "cooking", "cooking": "ready"}


def bot():
    return ui.BOT


def person(uid):
    r = q1("SELECT name FROM staff WHERE id=? AND name IS NOT NULL AND name!=''", (uid,))
    if r:
        return r["name"]
    r = q1("SELECT name FROM users WHERE id=?", (uid,))
    return r["name"] if r else str(uid)


# ------------------------------------------------------------------ kartalar
def card_kb(oid, viewer=None):
    """Buyurtma kartasi tugmalari. viewer=None bo'lsa (guruh) barcha amallar ko'rsatiladi."""
    o = q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not o:
        return None
    r = core.roles(viewer) if viewer else {"admin", "kitchen", "courier"}
    st, rows = o["status"], []
    kitchen = bool(r & {"kitchen", "admin"})
    if st == "new" and kitchen:
        rows.append([b("✅ Qabul qilish", "st|%d|accepted" % oid), b("❌ Bekor qilish", "sx|%d" % oid)])
    elif st == "accepted" and kitchen:
        rows.append([b("👨‍🍳 Tayyorlashni boshlash", "st|%d|cooking" % oid)])
        rows.append([b("❌ Bekor qilish", "sx|%d" % oid)])
    elif st == "cooking" and kitchen:
        rows.append([b("🍔 Tayyor", "st|%d|ready" % oid)])
    elif st == "ready":
        if o["kind"] == "pickup":
            if kitchen:
                rows.append([b("🎉 Mijozga topshirildi", "st|%d|delivered" % oid)])
        elif not o["courier_id"]:
            if "courier" in r:
                rows.append([b("🙋 Men olaman", "cl|%d" % oid)])
            if "admin" in r:
                rows.append([b("🛵 Kuryer biriktirish", "as|%d" % oid)])
        else:
            if viewer is None or viewer == o["courier_id"] or "admin" in r:
                rows.append([b("🚀 Yo'lga chiqdim", "st|%d|on_way" % oid)])
    elif st == "on_way" and (viewer is None or viewer == o["courier_id"] or "admin" in r):
        rows.append([b("🎉 Yetkazildi", "st|%d|delivered" % oid)])
    if o["kind"] == "delivery" and o["lat"] is not None and st in core.ACTIVE:
        rows.append([b("📍 Lokatsiyani ko'rish", "loc|%d" % oid)])
    return ik(rows)


def post_cards(oid, chats, text=None):
    """Kartani bir nechta chatga yuboradi va message_id larini eslab qoladi."""
    text = text or core.order_text(oid, staff=True)
    for chat in chats:
        viewer = None if chat < 0 else chat
        m = bot().send(chat, text, card_kb(oid, viewer))
        if m:
            db.x("INSERT OR REPLACE INTO order_msgs(order_id,chat_id,msg_id) VALUES(?,?,?)", (oid, chat, m["message_id"]))


def refresh_cards(oid):
    text = core.order_text(oid, staff=True)
    for r in q("SELECT chat_id,msg_id FROM order_msgs WHERE order_id=?", (oid,)):
        viewer = None if r["chat_id"] < 0 else r["chat_id"]
        bot().edit(r["chat_id"], r["msg_id"], text, card_kb(oid, viewer))


def kitchen_targets():
    if core.ORDER_GROUP:
        return [core.ORDER_GROUP]
    return sorted(core.staff_ids("kitchen"))


def notify_new_order(oid):
    post_cards(oid, kitchen_targets(), "🔔 <b>Yangi buyurtma!</b>\n\n" + core.order_text(oid, staff=True))
    # adminlarga ham (guruh bo'lsa ular guruhda); guruhdan tashqari adminlar
    if core.ORDER_GROUP:
        post_cards(oid, sorted(core.staff_ids("admin")), "🔔 <b>Yangi buyurtma!</b>\n\n" + core.order_text(oid, staff=True))


def alert_admins(text):
    for a in sorted(core.staff_ids("admin")):
        bot().send(a, text)


# ------------------------------------------------------------------ holat o'zgartirish
CUSTOMER_MSG = {
    "accepted": "✅ Buyurtma #%d qabul qilindi. Tez orada tayyorlashni boshlaymiz.",
    "cooking": "👨‍🍳 Buyurtma #%d tayyorlanmoqda.",
}


def set_status(oid, status, actor):
    """Holatni o'zgartiradi, kartalarni yangilaydi, mijozga xabar beradi. (ok, xabar)"""
    o = q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not o:
        return False, "Buyurtma topilmadi"
    r = core.roles(actor)
    kitchen = bool(r & {"kitchen", "admin"})
    allowed = False
    if status in ("accepted", "cooking", "ready"):
        allowed = kitchen
    elif status == "on_way":
        allowed = "admin" in r or (o["courier_id"] == actor)
    elif status == "delivered":
        allowed = "admin" in r or o["courier_id"] == actor or (o["kind"] == "pickup" and kitchen)
    if not allowed:
        return False, "Bu amal sizga ruxsat etilmagan"
    flow = ["new", "accepted", "cooking", "ready", "on_way", "delivered"]
    if o["status"] in ("cancelled", "delivered", "pending_pay"):
        return False, "Buyurtma holati: %s" % core.STATUS.get(o["status"])
    if status not in flow or flow.index(status) <= flow.index(o["status"]):
        return False, "Bu holat allaqachon o'tgan"
    if status == "on_way" and not o["courier_id"]:
        return False, "Avval kuryer biriktirilishi kerak"
    cur = db.x("UPDATE orders SET status=?, updated=? WHERE id=? AND status=?", (status, now_s(), oid, o["status"]))
    if not cur.rowcount:
        return False, "Holat allaqachon o'zgargan"
    uid = o["uid"]
    if status in CUSTOMER_MSG:
        bot().send(uid, CUSTOMER_MSG[status] % oid)
    elif status == "ready":
        if o["kind"] == "pickup":
            bot().send(uid, "🍔 Buyurtma #%d tayyor! Olib ketishingiz mumkin.\n📍 %s" % (oid, e(S("address"))))
        else:
            bot().send(uid, "🍔 Buyurtma #%d tayyor. Kuryer tez orada yo'lga chiqadi." % oid)
            notify_couriers(oid)
    elif status == "on_way":
        c = q1("SELECT phone FROM users WHERE id=?", (o["courier_id"],))
        bot().send(uid, "🛵 Kuryer yo'lda!\nKuryer: <b>%s</b>%s" % (e(person(o["courier_id"])), ("\n📞 " + e(c["phone"])) if c and c["phone"] else ""))
    elif status == "delivered":
        credit = ((o["subtotal"] or 0) - (o["discount"] or 0)) * Si("cashback_pct") // 100
        if credit > 0:
            db.x("UPDATE users SET bonus=bonus+? WHERE id=?", (credit, uid))
            db.x("UPDATE orders SET cashback=? WHERE id=?", (credit, oid))
        if o["payment"] != "online":
            db.x("UPDATE orders SET pay_status='paid' WHERE id=?", (oid,))
        bot().send(uid, "🎉 Buyurtma #%d yetkazildi. Yoqimli ishtaha!%s" %
                   (oid, ("\n💎 Hisobingizga %s keshbek bonus qo'shildi." % money(credit)) if credit else ""))
        from . import customer
        customer.ask_rating(uid, oid)
    refresh_cards(oid)
    return True, "OK"


def notify_couriers(oid):
    couriers = sorted(core.staff_ids("courier"))
    if not couriers:
        alert_admins("⚠️ Buyurtma #%d tayyor, lekin kuryerlar sozlanmagan. Admin paneldan kuryer qo'shing." % oid)
        return
    post_cards(oid, couriers, "🛵 <b>Yetkazish uchun tayyor!</b>\n\n" + core.order_text(oid, staff=True))


def claim(oid, courier):
    if "courier" not in core.roles(courier):
        return False, "Siz kuryer emassiz"
    cur = db.x("UPDATE orders SET courier_id=?, updated=? WHERE id=? AND status='ready' AND courier_id IS NULL AND kind='delivery'",
               (courier, now_s(), oid))
    if not cur.rowcount:
        return False, "Bu buyurtmani boshqa kuryer olgan"
    refresh_cards(oid)
    o = q1("SELECT uid FROM orders WHERE id=?", (oid,))
    bot().send(o["uid"], "🛵 Buyurtma #%d uchun kuryer biriktirildi: %s" % (oid, e(person(courier))))
    return True, "Siz buyurtmani oldingiz"


def assign(oid, courier, actor):
    if not core.is_admin(actor):
        return False, "Faqat admin"
    cur = db.x("UPDATE orders SET courier_id=?, updated=? WHERE id=? AND status IN ('ready','on_way') AND kind='delivery'", (courier, now_s(), oid))
    if not cur.rowcount:
        return False, "Buyurtma holati mos emas"
    refresh_cards(oid)
    bot().send(courier, "🛵 Sizga buyurtma biriktirildi:\n\n" + core.order_text(oid, staff=True), card_kb(oid, courier))
    return True, "Kuryer biriktirildi"


def cancel_order(oid, reason, by_customer=False):
    o = q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not o or o["status"] in ("cancelled", "delivered"):
        return False
    with db.tx() as c:
        cur = c.execute("UPDATE orders SET status='cancelled', cancel_reason=?, updated=? WHERE id=? AND status NOT IN ('cancelled','delivered')",
                        (reason, now_s(), oid))
        if not cur.rowcount:
            return False
        for it in c.execute("SELECT pid,qty FROM order_items WHERE order_id=?", (oid,)).fetchall():
            c.execute("UPDATE products SET stock=stock+? WHERE id=? AND stock IS NOT NULL", (it["qty"], it["pid"]))
            c.execute("UPDATE products SET sold=MAX(0,sold-?) WHERE id=?", (it["qty"], it["pid"]))
        if o["bonus_used"]:
            c.execute("UPDATE users SET bonus=bonus+? WHERE id=?", (o["bonus_used"], o["uid"]))
        if o["promo"]:
            c.execute("DELETE FROM promo_use WHERE code=? AND uid=?", (o["promo"], o["uid"]))
            c.execute("UPDATE promos SET used=MAX(0,used-1), uses_left=CASE WHEN uses_left IS NULL THEN NULL ELSE uses_left+1 END WHERE code=?", (o["promo"],))
    if not by_customer:
        bot().send(o["uid"], "❌ Buyurtma #%d bekor qilindi.\nSabab: %s\n%s" % (
            oid, e(reason), "Savol bo'lsa: " + e(S("phone"))))
    else:
        for t in kitchen_targets():
            bot().send(t, "❌ Mijoz buyurtma #%d ni bekor qildi." % oid)
    if o["pay_status"] == "paid" and o["payment"] == "online":
        alert_admins("💳 Buyurtma #%d onlayn to'langan edi, bekor qilindi. Pulni qaytarish kerak (%s)." % (oid, money(o["total"])))
    refresh_cards(oid)
    return True


# ------------------------------------------------------------------ ro'yxatlar
def kitchen_list(chat):
    rows = q("SELECT id FROM orders WHERE status IN ('new','accepted','cooking') ORDER BY id")
    if not rows:
        return bot().send(chat, "👨‍🍳 Oshxonada faol buyurtmalar yo'q.")
    for r in rows:
        post_cards(r["id"], [chat])


def courier_list(chat):
    roles = core.roles(chat)
    if "admin" in roles:
        rows = q("SELECT id FROM orders WHERE kind='delivery' AND status IN ('ready','on_way') ORDER BY id")
    else:
        rows = q("SELECT id FROM orders WHERE kind='delivery' AND ((status='ready' AND courier_id IS NULL) OR (status IN ('ready','on_way') AND courier_id=?)) ORDER BY id", (chat,))
    if not rows:
        return bot().send(chat, "🛵 Hozircha yetkazmalar yo'q.")
    for r in rows:
        post_cards(r["id"], [chat])


def send_location(chat, oid):
    o = q1("SELECT lat,lng FROM orders WHERE id=?", (oid,))
    if o and o["lat"] is not None:
        bot().try_call("sendLocation", chat_id=chat, latitude=o["lat"], longitude=o["lng"])
