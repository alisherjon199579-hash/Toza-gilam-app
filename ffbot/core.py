"""Umumiy sozlamalar, rollar, klaviaturalar va hisob-kitob funksiyalari."""
import html
import os
import re
from datetime import datetime

from . import db
from .db import q, q1, x, S, Si, money, now

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
PROVIDER_TOKEN = os.getenv("PROVIDER_TOKEN", "")      # Click/Payme (BotFather > Payments)
ORDER_GROUP = int(os.getenv("ORDER_GROUP_ID", "0") or 0)  # oshxona guruhi (ixtiyoriy)


def _ids(name):
    return {int(v) for v in os.getenv(name, "").replace(";", ",").split(",") if v.strip().lstrip("-").isdigit()}


ENV_ADMINS, ENV_KITCHEN, ENV_COURIERS = _ids("ADMIN_IDS"), _ids("KITCHEN_IDS"), _ids("COURIER_IDS")

STATUS = {
    "new": "🆕 Yangi",
    "pending_pay": "💳 To'lov kutilmoqda",
    "accepted": "✅ Qabul qilindi",
    "cooking": "👨‍🍳 Tayyorlanmoqda",
    "ready": "🍔 Tayyor",
    "on_way": "🛵 Yo'lda",
    "delivered": "🎉 Yetkazildi",
    "cancelled": "❌ Bekor qilindi",
}
ACTIVE = ("new", "accepted", "cooking", "ready", "on_way")
PAY_LABEL = {"cash": "💵 Naqd pul", "card": "💳 Karta (terminal)", "online": "📲 Onlayn (Click/Payme)"}

e = lambda s: html.escape(str(s if s is not None else ""), quote=False)


# ---------------------------------------------------------------- rollar
def roles(uid):
    r = set()
    if uid in ENV_ADMINS:
        r.add("admin")
    if uid in ENV_KITCHEN:
        r.add("kitchen")
    if uid in ENV_COURIERS:
        r.add("courier")
    for s in q("SELECT role FROM staff WHERE id=? AND active=1", (uid,)):
        r.add(s["role"])
    if "admin" in r:
        r |= {"kitchen", "courier"}
    return r


def is_admin(uid):
    return "admin" in roles(uid)


def staff_ids(role):
    ids = set()
    if role == "admin":
        ids |= ENV_ADMINS
    elif role == "kitchen":
        ids |= ENV_KITCHEN | ENV_ADMINS
    elif role == "courier":
        ids |= ENV_COURIERS
    for s in q("SELECT id FROM staff WHERE active=1 AND role=?", (role,)):
        ids.add(s["id"])
    if role == "kitchen":
        ids |= {s["id"] for s in q("SELECT id FROM staff WHERE active=1 AND role='admin'")}
    return ids


# ---------------------------------------------------------------- klaviaturalar
def ik(rows):
    return {"inline_keyboard": [r for r in rows if r]}


def b(text, data):
    return {"text": text, "callback_data": data}


def rk(rows, one_time=False):
    return {"keyboard": rows, "resize_keyboard": True, "one_time_keyboard": one_time}


def main_menu(uid):
    rows = [["🍽 Menyu", "🛒 Savatcha"], ["📦 Buyurtmalarim", "⭐ Sevimlilar"], ["🎁 Aksiyalar", "💎 Bonuslarim"], ["☎️ Aloqa"]]
    r = roles(uid)
    extra = []
    if "admin" in r:
        extra.append("🛠 Admin panel")
    if "kitchen" in r:
        extra.append("👨‍🍳 Oshxona")
    if "courier" in r:
        extra.append("🛵 Kuryer")
    if extra:
        rows.append(extra)
    return rk(rows)


# ---------------------------------------------------------------- ish vaqti
def hm(s, default):
    m = re.match(r"^(\d{1,2}):(\d{2})$", (s or "").strip())
    if not m:
        return default
    return int(m.group(1)) * 60 + int(m.group(2))


def shop_open():
    mode = S("mode")
    if mode == "open":
        return True
    if mode == "closed":
        return False
    t = now().hour * 60 + now().minute
    a, c = hm(S("open"), 600), hm(S("close"), 1380)
    if a <= c:
        return a <= t < c
    return t >= a or t < c  # tundan oshadigan ish vaqti


def hours_text():
    return "%s – %s" % (S("open"), S("close"))


# ---------------------------------------------------------------- savatcha
def cart_rows(uid):
    return q("""SELECT c.pid, c.qty, p.name, p.price, p.stock, p.active FROM carts c
                JOIN products p ON p.id=c.pid WHERE c.uid=? ORDER BY c.rowid""", (uid,))


def cart_clean(uid):
    """O'chirilgan/tugagan mahsulotlarni savatchadan chiqaradi, miqdorni qoldiqqa moslaydi."""
    notes = []
    for r in cart_rows(uid):
        if not r["active"]:
            x("DELETE FROM carts WHERE uid=? AND pid=?", (uid, r["pid"]))
            notes.append("«%s» menyudan olingan" % r["name"])
        elif r["stock"] is not None and r["qty"] > r["stock"]:
            if r["stock"] <= 0:
                x("DELETE FROM carts WHERE uid=? AND pid=?", (uid, r["pid"]))
                notes.append("«%s» tugagan" % r["name"])
            else:
                x("UPDATE carts SET qty=? WHERE uid=? AND pid=?", (r["stock"], uid, r["pid"]))
                notes.append("«%s» faqat %d ta qolgan" % (r["name"], r["stock"]))
    return notes


def cart_subtotal(uid):
    return sum(r["price"] * r["qty"] for r in cart_rows(uid))


def check_promo(code, uid, subtotal):
    """(promo_row | None, xabar)"""
    code = (code or "").strip().upper()
    p = q1("SELECT * FROM promos WHERE code=?", (code,))
    if not p or not p["active"]:
        return None, "Bunday promokod topilmadi."
    if p["expires"] and p["expires"] < now().strftime("%Y-%m-%d"):
        return None, "Promokod muddati tugagan."
    if p["uses_left"] is not None and p["uses_left"] <= 0:
        return None, "Promokod limiti tugagan."
    if subtotal < (p["min_total"] or 0):
        return None, "Bu promokod uchun buyurtma kamida %s bo'lishi kerak." % money(p["min_total"])
    if q1("SELECT 1 FROM promo_use WHERE code=? AND uid=?", (code, uid)):
        return None, "Siz bu promokoddan foydalangansiz."
    return p, ""


def promo_discount(p, subtotal):
    if not p:
        return 0
    d = subtotal * p["value"] // 100 if p["kind"] == "percent" else p["value"]
    return max(0, min(d, subtotal))


def calc(uid, kind, promo_code=None, use_bonus=False):
    """Narxlarni hisoblaydi: subtotal, discount, fee, bonus, total."""
    sub = cart_subtotal(uid)
    p, _ = check_promo(promo_code, uid, sub) if promo_code else (None, "")
    disc = promo_discount(p, sub)
    fee = 0
    if kind == "delivery" and (sub - disc) < Si("free_over"):
        fee = Si("delivery_fee")
    bonus = 0
    if use_bonus:
        u = q1("SELECT bonus FROM users WHERE id=?", (uid,))
        have = u["bonus"] if u else 0
        cap = (sub - disc) * Si("bonus_max_pct") // 100
        bonus = max(0, min(have, cap))
    return {"sub": sub, "disc": disc, "fee": fee, "bonus": bonus, "total": sub - disc + fee - bonus, "promo": p["code"] if p else None}


# ---------------------------------------------------------------- buyurtma matni
def order_items(oid):
    return q("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (oid,))


def order_text(oid, staff=False):
    o = q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not o:
        return "Buyurtma topilmadi."
    L = ["<b>🧾 Buyurtma #%d</b>  %s" % (oid, STATUS.get(o["status"], o["status"]))]
    L.append("🕒 %s" % o["created"][5:16].replace("-", "."))
    if staff:
        L.append("👤 %s" % e(o["name"]))
        L.append("📞 %s" % e(o["phone"]))
    L.append("🚚 %s" % ("Yetkazib berish" if o["kind"] == "delivery" else "Olib ketish (o'zi keladi)"))
    if o["kind"] == "delivery":
        L.append("📍 %s" % e(o["address"] or "—"))
    L.append("💳 %s%s" % (PAY_LABEL.get(o["payment"], o["payment"]), " ✅ to'langan" if o["pay_status"] == "paid" else ""))
    if o["comment"]:
        L.append("💬 %s" % e(o["comment"]))
    L.append("")
    for it in order_items(oid):
        L.append("• %s × %d = %s" % (e(it["name"]), it["qty"], money(it["price"] * it["qty"])))
    L.append("")
    L.append("Mahsulotlar: %s" % money(o["subtotal"]))
    if o["discount"]:
        L.append("Chegirma%s: −%s" % (" (%s)" % o["promo"] if o["promo"] else "", money(o["discount"])))
    if o["bonus_used"]:
        L.append("Bonus: −%s" % money(o["bonus_used"]))
    if o["kind"] == "delivery":
        L.append("Yetkazib berish: %s" % (money(o["fee"]) if o["fee"] else "bepul"))
    L.append("<b>Jami: %s</b>" % money(o["total"]))
    if o["courier_id"]:
        c = q1("SELECT name FROM staff WHERE id=? AND name!=''", (o["courier_id"],)) or q1("SELECT name FROM users WHERE id=?", (o["courier_id"],))
        L.append("🛵 Kuryer: %s" % e(c["name"] if c else o["courier_id"]))
    if o["status"] == "cancelled" and o["cancel_reason"]:
        L.append("Sabab: %s" % e(o["cancel_reason"]))
    return "\n".join(L)


def valid_phone(s):
    d = re.sub(r"\D", "", s or "")
    if len(d) == 9:
        d = "998" + d
    if len(d) == 12 and d.startswith("998"):
        return "+" + d
    return None


def chunk(lst, n):
    return [lst[i:i + n] for i in range(0, len(lst), n)]
