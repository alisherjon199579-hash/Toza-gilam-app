"""Kirish nuqtasi: python3 -m ffbot"""
import logging
import re
import signal
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import admin, core, customer, db, jobs, staff, tg, ui
from .core import b, e, ik, S
from .db import get_state, set_state

log = logging.getLogger("ff")
BOT = None
LOCKS = defaultdict(threading.Lock)
FLOOD = defaultdict(list)
MENU_TEXT = {"🍽 Menyu", "🛒 Savatcha", "📦 Buyurtmalarim", "⭐ Sevimlilar", "🎁 Aksiyalar", "💎 Bonuslarim", "☎️ Aloqa",
             "🛠 Admin panel", "👨‍🍳 Oshxona", "🛵 Kuryer"}


def flooded(uid):
    t = time.time()
    L = [x for x in FLOOD[uid] if t - x < 5]
    L.append(t)
    FLOOD[uid] = L
    return len(L) > 12


# ------------------------------------------------------------------ xabarlar
def on_message(m):
    uid = m["from"]["id"]
    if m["chat"]["type"] != "private":
        return
    customer.ensure_user(m["from"])
    if "successful_payment" in m:
        return customer.paid(m)
    text = (m.get("text") or "").strip()
    step, data = get_state(uid)

    if text.startswith("/start"):
        return customer.start(m)
    if text == "/id":
        return BOT.send(uid, "Sizning ID: <code>%d</code>" % uid)
    if text == "/cancel" or text == "❌ Bekor qilish":
        if step and step.startswith("co_"):
            return customer.abort_checkout(uid)
        set_state(uid, None)
        return BOT.send(uid, "Bekor qilindi.", core.main_menu(uid))
    if text == "/admin" and core.is_admin(uid):
        return admin.home(uid)
    if text in MENU_TEXT:
        set_state(uid, None) if not (step or "").startswith("co_") else None
        return menu_button(uid, text)

    # suhbat bosqichlari
    if step and step.startswith("adm_"):
        if admin.on_input(m, step, data):
            return
    if step == "co_phone":
        c = m.get("contact")
        ph = core.valid_phone(c["phone_number"] if c else text)
        if not ph:
            return BOT.send(uid, "Telefon raqami noto'g'ri. Masalan: +998901234567")
        BOT.send(uid, "✅ Qabul qilindi", {"remove_keyboard": True})
        return customer.after_phone(uid, ph)
    if step in ("co_addr", "co_addr_text") and m.get("location"):
        return customer.got_location(uid, m["location"])
    if step == "co_addr" and text:
        return customer.got_address_text(uid, text)
    if step == "co_addr_text" and text:
        data["address"] = text[:200]
        customer.save_address(uid, data)
        return customer.ask_payment(uid, data)
    if step == "co_comment" and text:
        return customer.got_comment(uid, text)
    if step == "promo_in" and text:
        return promo_input(uid, text)
    if step == "rate_text" and text:
        return customer.rating_text(uid, text)
    if step == "cancel_reason" and text:
        oid = data.get("oid")
        set_state(uid, None)
        if core.roles(uid) & {"kitchen", "admin"} and oid:
            staff.cancel_order(oid, text[:200])
            return BOT.send(uid, "✅ Buyurtma #%d bekor qilindi." % oid, core.main_menu(uid))
        return
    if m.get("location") or m.get("contact") or m.get("photo"):
        return
    BOT.send(uid, "Quyidagi menyudan foydalaning 👇", core.main_menu(uid))


def menu_button(uid, text):
    if text == "🍽 Menyu":
        customer.menu(uid)
    elif text == "🛒 Savatcha":
        customer.cart_view(uid)
    elif text == "📦 Buyurtmalarim":
        customer.my_orders(uid)
    elif text == "⭐ Sevimlilar":
        customer.favorites(uid)
    elif text == "🎁 Aksiyalar":
        customer.promos(uid)
    elif text == "💎 Bonuslarim":
        customer.bonus_info(uid)
    elif text == "☎️ Aloqa":
        customer.contact_info(uid)
    elif text == "🛠 Admin panel" and core.is_admin(uid):
        admin.home(uid)
    elif text == "👨‍🍳 Oshxona" and core.roles(uid) & {"kitchen", "admin"}:
        staff.kitchen_list(uid)
    elif text == "🛵 Kuryer" and "courier" in core.roles(uid):
        staff.courier_list(uid)


def promo_input(uid, text):
    code = text.strip().upper()
    sub = core.cart_subtotal(uid)
    p, err = core.check_promo(code, uid, sub)
    set_state(uid, None)
    if not p:
        BOT.send(uid, "❌ %s" % e(err), ik([[b("🛒 Savatcha", "cv")]]))
    else:
        db.x("UPDATE users SET promo=? WHERE id=?", (p["code"], uid))
        BOT.send(uid, "✅ Promokod qo'llandi: <b>%s</b>" % e(p["code"]), ik([[b("🛒 Savatchani ko'rish", "cv")]]))


# ------------------------------------------------------------------ callback
def on_callback(cb):
    uid, msg = cb["from"]["id"], cb.get("message")
    if not msg:
        return BOT.answer(cb["id"])
    customer.ensure_user(cb["from"])
    parts = cb["data"].split("|")
    k = parts[0]
    ans = lambda t=None, al=False: BOT.answer(cb["id"], t, al)
    if k == "a":
        return admin.on_callback(cb, parts)
    I = lambda i: int(parts[i])
    chat = msg["chat"]["id"]
    try:
        if k in ("noop", "out"):
            return ans("Bu mahsulot hozir tugagan" if k == "out" else None)
        if k == "m":
            customer.menu(uid, msg)
        elif k == "c":
            customer.category(uid, msg, I(1))
        elif k == "p":
            customer.product_card(uid, msg, I(1), I(2))
        elif k == "pq":
            customer.product_card(uid, msg, I(1), I(2))
        elif k == "pa":
            err = customer.add_to_cart(uid, I(1), I(2))
            if err:
                return ans(err, True)
            ans("🛒 Savatchaga qo'shildi")
            return customer.product_card(uid, msg, I(1), 1)
        elif k == "fv":
            if db.q1("SELECT 1 FROM favs WHERE uid=? AND pid=?", (uid, I(1))):
                db.x("DELETE FROM favs WHERE uid=? AND pid=?", (uid, I(1)))
            else:
                db.x("INSERT OR IGNORE INTO favs(uid,pid) VALUES(?,?)", (uid, I(1)))
            customer.product_card(uid, msg, I(1), I(2))
        elif k == "cv":
            customer.cart_view(uid, msg)
        elif k == "cq":
            r = db.q1("SELECT qty FROM carts WHERE uid=? AND pid=?", (uid, I(1)))
            if r:
                n = r["qty"] + I(2)
                if n <= 0:
                    db.x("DELETE FROM carts WHERE uid=? AND pid=?", (uid, I(1)))
                elif I(2) > 0:
                    err = customer.add_to_cart(uid, I(1), I(2))
                    if err:
                        ans(err, True)
                else:
                    db.x("UPDATE carts SET qty=? WHERE uid=? AND pid=?", (n, uid, I(1)))
            customer.cart_view(uid, msg)
        elif k == "cx":
            db.x("DELETE FROM carts WHERE uid=? AND pid=?", (uid, I(1)))
            customer.cart_view(uid, msg)
        elif k == "cc":
            db.x("DELETE FROM carts WHERE uid=?", (uid,))
            customer.cart_view(uid, msg)
        elif k == "pr":
            set_state(uid, "promo_in")
            BOT.send(uid, "🎟 Promokodni yozing:")
        elif k == "prx":
            db.x("UPDATE users SET promo=NULL WHERE id=?", (uid,))
            customer.cart_view(uid, msg)
        elif k == "co":
            err = customer.checkout_start(uid, msg)
            if err:
                return ans(err, True)
        elif k == "ck":
            customer.choose_kind(uid, msg, parts[1])
        elif k == "ph":
            if parts[1] == "1":
                step, data = get_state(uid)
                BOT.delete(chat, msg["message_id"])
                customer.after_phone(uid, db.q1("SELECT phone FROM users WHERE id=?", (uid,))["phone"])
            else:
                customer.ask_phone(uid, msg)
        elif k == "ad":
            customer.use_saved_address(uid, I(1))
        elif k == "adl":
            customer.location_only(uid)
        elif k == "pm":
            customer.choose_payment(uid, msg, parts[1])
        elif k == "bn":
            customer.choose_bonus(uid, msg, I(1))
        elif k == "cs":
            step, data = get_state(uid)
            data["comment"] = ""
            customer.confirm_screen(uid, data, msg) if step == "co_comment" else None
            if step == "co_comment":
                set_state(uid, "co_confirm", data)
        elif k == "ok":
            err = customer.place_order(uid, msg)
            if err:
                return ans(err, True)
        elif k == "no":
            set_state(uid, None)
            ui.show(msg, "Buyurtma bekor qilindi. Savatchangiz saqlandi.", ik([[b("🛒 Savatcha", "cv")]]))
        elif k == "mol":
            customer.my_orders(uid, msg)
        elif k == "mo":
            customer.order_view(uid, msg, I(1))
        elif k == "ro":
            customer.reorder(uid, msg, I(1))
        elif k == "cn":
            err = customer.customer_cancel(uid, msg, I(1))
            if err:
                return ans(err, True)
        elif k == "rt":
            customer.got_rating(uid, msg, I(1), I(2))
        elif k == "rtx":
            set_state(uid, None)
            ui.show(msg, "Rahmat! 🙏")
        # -------- xodimlar
        elif k == "st":
            ok, t = staff.set_status(I(1), parts[2], uid)
            if not ok:
                return ans(t, True)
        elif k == "sx":
            if not core.roles(uid) & {"kitchen", "admin"}:
                return ans("Ruxsat yo'q", True)
            set_state(uid, "cancel_reason", {"oid": I(1)})
            BOT.send(uid, "Buyurtma #%d bekor qilish sababini yozing (mijozga yuboriladi):" % I(1), ik([[b("↩️ Qaytish", "sxn")]]))
        elif k == "sxn":
            set_state(uid, None)
            BOT.delete(chat, msg["message_id"])
        elif k == "cl":
            ok, t = staff.claim(I(1), uid)
            return ans(t, not ok)
        elif k == "as":
            if not core.is_admin(uid):
                return ans("Faqat admin", True)
            cs = sorted(core.staff_ids("courier"))
            if not cs:
                return ans("Kuryerlar yo'q. Admin paneldan qo'shing.", True)
            BOT.send(uid, "Kuryerni tanlang:", ik([[b(staff.person(c), "asg|%d|%d" % (I(1), c))] for c in cs]))
        elif k == "asg":
            ok, t = staff.assign(I(1), I(2), uid)
            BOT.delete(chat, msg["message_id"])
            return ans(t, not ok)
        elif k == "loc":
            if core.roles(uid):
                staff.send_location(uid, I(1))
    except Exception:
        log.exception("callback xatosi: %s", cb.get("data"))
    ans()


def on_update(u):
    try:
        if "message" in u:
            uid = u["message"]["from"]["id"]
            if flooded(uid):
                return
            with LOCKS[uid]:
                on_message(u["message"])
        elif "callback_query" in u:
            uid = u["callback_query"]["from"]["id"]
            with LOCKS[uid]:
                on_callback(u["callback_query"])
        elif "pre_checkout_query" in u:
            customer.pre_checkout(u["pre_checkout_query"])
        elif "my_chat_member" in u:
            c = u["my_chat_member"]
            if c["chat"]["type"] == "private" and c["new_chat_member"]["status"] in ("kicked", "left"):
                db.x("UPDATE users SET blocked=1 WHERE id=?", (c["chat"]["id"],))
    except Exception:
        log.exception("update xatosi")


def main():
    global BOT
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not core.BOT_TOKEN:
        sys.exit("BOT_TOKEN topilmadi. config.env ni to'ldiring.")
    db.init()
    BOT = tg.Bot(core.BOT_TOKEN)
    ui.set_bot(BOT)
    me = BOT.call("getMe")
    log.info("Bot ishga tushdi: @%s", me["username"])
    BOT.try_call("setMyCommands", commands=[{"command": "start", "description": "Boshlash"}, {"command": "cancel", "description": "Bekor qilish"},
                                           {"command": "id", "description": "Mening ID raqamim"}])
    BOT.try_call("deleteWebhook")
    jobs.start()
    pool = ThreadPoolExecutor(max_workers=16)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *a: stop.set())
    signal.signal(signal.SIGINT, lambda *a: stop.set())
    offset = int(db.S("offset") or 0) if False else 0
    while not stop.is_set():
        try:
            ups = BOT.call("getUpdates", offset=offset, timeout=30,
                           allowed_updates=["message", "callback_query", "pre_checkout_query", "my_chat_member"])
        except Exception as ex:
            log.warning("getUpdates: %s", ex)
            time.sleep(3)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            pool.submit(on_update, u)
    pool.shutdown(wait=True)


if __name__ == "__main__":
    main()
