"""Admin panel: statistika, buyurtmalar, menyu, promokodlar, xabar yuborish, xodimlar, sozlamalar, hisobot."""
import csv
import io
import logging
import os
import sqlite3
import tempfile
import threading
from datetime import timedelta

from . import core, db, staff, ui
from .core import b, e, ik, rk, money, q, q1, x, S, Si
from .db import get_state, set_state, now, now_s

log = logging.getLogger("ff.admin")


def bot():
    return ui.BOT


def home_kb():
    open_now = core.shop_open()
    return ik([
        [b("📊 Statistika", "a|stat|day"), b("📦 Buyurtmalar", "a|ord")],
        [b("🍽 Menyu", "a|menu"), b("🎟 Promokodlar", "a|promo")],
        [b("🎁 Aksiyalar", "a|news"), b("📣 Xabar yuborish", "a|bc")],
        [b("👥 Xodimlar", "a|staff"), b("⚙️ Sozlamalar", "a|set")],
        [b("📤 Hisobot va zaxira", "a|exp")],
        [b("🔴 Do'konni yopish" if open_now else "🟢 Do'konni ochish", "a|toggle")],
    ])


def home(chat, msg=None):
    users = q1("SELECT COUNT(*) n FROM users")["n"]
    act = q1("SELECT COUNT(*) n FROM orders WHERE status IN ('new','accepted','cooking','ready','on_way')")["n"]
    text = "🛠 <b>Admin panel</b> — %s\n\n%s\n👥 Mijozlar: %d\n📦 Faol buyurtmalar: %d" % (
        e(S("shop_name")), "🟢 Do'kon ochiq" if core.shop_open() else "🔴 Do'kon yopiq", users, act)
    if msg:
        ui.show(msg, text, home_kb())
    else:
        bot().send(chat, text, home_kb())


def back(to="a|home"):
    return [b("⬅️ Orqaga", to)]


# ------------------------------------------------------------------ statistika
def since(period):
    n = now()
    if period == "day":
        return n.strftime("%Y-%m-%d 00:00:00")
    if period == "week":
        return (n - timedelta(days=6)).strftime("%Y-%m-%d 00:00:00")
    return (n - timedelta(days=29)).strftime("%Y-%m-%d 00:00:00")


def stats_text(period):
    s = since(period)
    name = {"day": "Bugun", "week": "Oxirgi 7 kun", "month": "Oxirgi 30 kun"}[period]
    o = q1("""SELECT COUNT(*) n,
              SUM(status='delivered') done, SUM(status='cancelled') canc,
              COALESCE(SUM(CASE WHEN status='delivered' THEN total END),0) rev,
              COALESCE(AVG(CASE WHEN status='delivered' THEN total END),0) avg,
              SUM(kind='delivery') dl, SUM(kind='pickup') pk, AVG(rating) rt
              FROM orders WHERE created>=?""", (s,))
    pay = q("SELECT payment, COUNT(*) n FROM orders WHERE created>=? AND status!='cancelled' GROUP BY payment", (s,))
    top = q("""SELECT i.name, SUM(i.qty) n FROM order_items i JOIN orders o ON o.id=i.order_id
               WHERE o.created>=? AND o.status!='cancelled' GROUP BY i.name ORDER BY n DESC LIMIT 5""", (s,))
    newu = q1("SELECT COUNT(*) n FROM users WHERE joined>=?", (s,))["n"]
    L = ["📊 <b>Statistika — %s</b>\n" % name,
         "📦 Buyurtmalar: <b>%d</b> (yetkazilgan %d, bekor %d)" % (o["n"], o["done"] or 0, o["canc"] or 0),
         "💰 Tushum: <b>%s</b>" % money(o["rev"]),
         "🧾 O'rtacha chek: %s" % money(o["avg"]),
         "🛵 Yetkazish: %d  •  🏃 Olib ketish: %d" % (o["dl"] or 0, o["pk"] or 0),
         "👥 Yangi mijozlar: %d" % newu]
    if o["rt"]:
        L.append("⭐ O'rtacha baho: %.1f" % o["rt"])
    if pay:
        L.append("\n💳 To'lov: " + ", ".join("%s %d" % (core.PAY_LABEL.get(p["payment"], p["payment"]).split(" ", 1)[1], p["n"]) for p in pay))
    if top:
        L.append("\n🔥 <b>Eng ko'p sotilgan:</b>")
        L += ["%d. %s — %d ta" % (i, e(t["name"]), t["n"]) for i, t in enumerate(top, 1)]
    return "\n".join(L)


# ------------------------------------------------------------------ buyurtmalar
def orders_menu(msg):
    ui.show(msg, "📦 <b>Buyurtmalar</b>", ik([
        [b("🔥 Faol", "a|ol|act"), b("📅 Bugungi", "a|ol|day")],
        [b("✅ Yetkazilgan", "a|ol|done"), b("❌ Bekor", "a|ol|canc")],
        [b("🔎 Raqam bo'yicha qidirish", "a|osr")], back()]))


def orders_list(msg, kind):
    where = {"act": "status IN ('new','accepted','cooking','ready','on_way','pending_pay')",
             "day": "created>='%s'" % since("day"), "done": "status='delivered'", "canc": "status='cancelled'"}[kind]
    rows = q("SELECT id,total,status,name FROM orders WHERE %s ORDER BY id DESC LIMIT 15" % where)
    kb = [[b("#%d • %s • %s" % (r["id"], core.STATUS.get(r["status"]), money(r["total"])), "a|o|%d" % r["id"])] for r in rows]
    kb.append(back("a|ord"))
    ui.show(msg, "📦 Oxirgi buyurtmalar%s" % ("" if rows else "\n\nBuyurtma yo'q."), ik(kb))


def order_show(chat, oid):
    if not q1("SELECT 1 FROM orders WHERE id=?", (oid,)):
        return bot().send(chat, "Buyurtma topilmadi.")
    staff.post_cards(oid, [chat])


# ------------------------------------------------------------------ menyu boshqaruvi
def menu_home(msg):
    cats = q("SELECT * FROM cats ORDER BY sort,id")
    kb = [[b(("" if c["active"] else "🚫 ") + c["name"], "a|cat|%d" % c["id"])] for c in cats]
    kb.append([b("➕ Kategoriya qo'shish", "a|catadd")])
    kb.append(back())
    ui.show(msg, "🍽 <b>Menyu boshqaruvi</b>\nKategoriyani tanlang:", ik(kb))


def cat_view(msg, cid):
    c = q1("SELECT * FROM cats WHERE id=?", (cid,))
    if not c:
        return menu_home(msg)
    prods = q("SELECT * FROM products WHERE cat_id=? ORDER BY sort,id", (cid,))
    kb = [[b(("" if p["active"] else "🚫 ") + "%s — %s" % (p["name"], money(p["price"])), "a|pr|%d" % p["id"])] for p in prods]
    kb.append([b("➕ Taom qo'shish", "a|pradd|%d" % cid)])
    kb.append([b("✏️ Nomi", "a|catren|%d" % cid), b("👁 Ko'rsatish/yashirish", "a|cattog|%d" % cid)])
    kb.append([b("🗑 Kategoriyani o'chirish", "a|catdel|%d" % cid)])
    kb.append(back("a|menu"))
    ui.show(msg, "<b>%s</b>%s\nTaomlar: %d ta" % (e(c["name"]), "" if c["active"] else " (yashirin)", len(prods)), ik(kb))


def prod_text(p):
    return "<b>%s</b>\n%s\n\n💰 %s\n📦 Qoldiq: %s\n🔢 Sotilgan: %d\n%s" % (
        e(p["name"]), e(p["descr"]), money(p["price"]), "cheksiz" if p["stock"] is None else p["stock"], p["sold"],
        "👁 Faol" if p["active"] else "🚫 Yashirin")


def prod_view(msg, pid):
    p = q1("SELECT * FROM products WHERE id=?", (pid,))
    if not p:
        return menu_home(msg)
    kb = ik([
        [b("💰 Narx", "a|pe|%d|price" % pid), b("✏️ Nomi", "a|pe|%d|name" % pid)],
        [b("📝 Tavsif", "a|pe|%d|descr" % pid), b("🖼 Rasm", "a|pe|%d|photo" % pid)],
        [b("📦 Qoldiq", "a|pe|%d|stock" % pid), b("🔁 Kategoriya", "a|pmv|%d" % pid)],
        [b("👁 Ko'rsatish/yashirish", "a|ptog|%d" % pid), b("🗑 O'chirish", "a|pdel|%d" % pid)],
        back("a|cat|%d" % p["cat_id"])])
    ref = ui.photo_ref(p)
    ui.show(msg, prod_text(p), kb, photo=ref, pid=pid) if ref else ui.show(msg, prod_text(p), kb)


def ask(uid, step, data, text, kb=None, chat_msg=None):
    set_state(uid, step, data)
    bot().send(uid, text, kb or ik([[b("❌ Bekor qilish", "a|cancel")]]))


# ------------------------------------------------------------------ promokodlar / aksiyalar
def promo_home(msg):
    rows = q("SELECT * FROM promos ORDER BY rowid DESC LIMIT 20")
    kb = [[b(("✅ " if p["active"] else "🚫 ") + "%s • %s • ishlatilgan %d" % (
        p["code"], ("%d%%" % p["value"]) if p["kind"] == "percent" else money(p["value"]), p["used"]), "a|pc|%s" % p["code"])] for p in rows]
    kb.append([b("➕ Yangi promokod", "a|pcadd")])
    kb.append(back())
    ui.show(msg, "🎟 <b>Promokodlar</b>", ik(kb))


def promo_view(msg, code):
    p = q1("SELECT * FROM promos WHERE code=?", (code,))
    if not p:
        return promo_home(msg)
    t = "🎟 <b>%s</b>\nChegirma: %s\nMin. buyurtma: %s\nQolgan limit: %s\nMuddat: %s\nIshlatilgan: %d\nHolat: %s" % (
        e(p["code"]), ("%d%%" % p["value"]) if p["kind"] == "percent" else money(p["value"]), money(p["min_total"]),
        "cheksiz" if p["uses_left"] is None else p["uses_left"], p["expires"] or "cheksiz", p["used"], "faol" if p["active"] else "o'chiq")
    ui.show(msg, t, ik([[b("👁 Yoqish/o'chirish", "a|pct|%s" % code), b("🗑 O'chirish", "a|pcd|%s" % code)], back("a|promo")]))


def news_home(msg):
    rows = q("SELECT * FROM news ORDER BY id DESC LIMIT 15")
    kb = [[b(("✅ " if n["active"] else "🚫 ") + n["title"][:35], "a|nw|%d" % n["id"])] for n in rows]
    kb.append([b("➕ Yangi aksiya", "a|nwadd")])
    kb.append(back())
    ui.show(msg, "🎁 <b>Aksiyalar</b> (mijozlar «🎁 Aksiyalar» bo'limida ko'radi)", ik(kb))


# ------------------------------------------------------------------ xodimlar
def staff_home(msg):
    rows = q("SELECT * FROM staff ORDER BY role,id")
    L = ["👥 <b>Xodimlar</b>\n"]
    kb = []
    lab = {"admin": "🛠 Admin", "kitchen": "👨‍🍳 Oshxona", "courier": "🛵 Kuryer"}
    for s in rows:
        L.append("%s — %s (%d)%s" % (lab.get(s["role"]), e(s["name"] or "—"), s["id"], "" if s["active"] else " 🚫"))
        kb.append([b("🗑 %s %s" % (lab.get(s["role"]).split(" ")[0], s["name"] or s["id"]), "a|sd|%d|%s" % (s["id"], s["role"]))])
    envs = [(r, ids) for r, ids in (("admin", core.ENV_ADMINS), ("kitchen", core.ENV_KITCHEN), ("courier", core.ENV_COURIERS)) if ids]
    for r, ids in envs:
        L.append("%s (config.env): %s" % (lab[r], ", ".join(map(str, sorted(ids)))))
    kb.append([b("➕ Admin", "a|sa|admin"), b("➕ Oshxona", "a|sa|kitchen"), b("➕ Kuryer", "a|sa|courier")])
    kb.append(back())
    ui.show(msg, "\n".join(L), ik(kb))


# ------------------------------------------------------------------ sozlamalar
SETS = [("shop_name", "🏷 Nomi"), ("phone", "📞 Telefon"), ("address", "📍 Manzil"), ("welcome", "👋 Salomlashuv matni"),
        ("delivery_fee", "🚚 Yetkazish narxi"), ("free_over", "🆓 Bepul yetkazish chegarasi"), ("min_order", "🧾 Minimal buyurtma"),
        ("cashback_pct", "💎 Keshbek %"), ("bonus_max_pct", "💎 Bonus ishlatish %"), ("open", "🕘 Ochilish vaqti"), ("close", "🕙 Yopilish vaqti")]


def settings_home(msg):
    L = ["⚙️ <b>Sozlamalar</b>\n"]
    for k, lab in SETS:
        v = S(k)
        L.append("%s: <b>%s</b>" % (lab, e(v if len(v) < 40 else v[:37] + "...")))
    L.append("Rejim: <b>%s</b>" % {"auto": "avtomatik (ish vaqti bo'yicha)", "open": "doim ochiq", "closed": "yopiq"}[S("mode")])
    L.append("Lokatsiya: %s" % ("belgilangan" if S("lat") else "yo'q"))
    kb = [[b(lab, "a|sv|%s" % k) for k, lab in SETS[i:i + 2]] for i in range(0, len(SETS), 2)]
    onoff = lambda k: "✅" if Si(k) else "🚫"
    kb.append([b("🏃 Olib ketish %s" % onoff("pickup"), "a|st|pickup"), b("💵 Naqd %s" % onoff("pay_cash"), "a|st|pay_cash")])
    kb.append([b("💳 Karta %s" % onoff("pay_card"), "a|st|pay_card"), b("📲 Onlayn %s" % onoff("pay_online"), "a|st|pay_online")])
    kb.append([b("🔁 Rejim: " + S("mode"), "a|mode"), b("📍 Do'kon lokatsiyasi", "a|sloc")])
    kb.append([b("📈 Kunlik hisobot %s" % onoff("daily_report"), "a|st|daily_report")])
    kb.append(back())
    ui.show(msg, "\n".join(L), ik(kb))


# ------------------------------------------------------------------ hisobot va zaxira
def export_menu(msg):
    ui.show(msg, "📤 <b>Hisobot va zaxira</b>", ik([
        [b("📄 Bugungi buyurtmalar (CSV)", "a|csv|day"), b("📄 7 kun", "a|csv|week")],
        [b("📄 30 kun", "a|csv|month"), b("📄 Hammasi", "a|csv|all")],
        [b("💾 Baza zaxira nusxasi", "a|backup")], back()]))


def send_csv(chat, period):
    s = since(period) if period != "all" else "0000"
    rows = q("SELECT * FROM orders WHERE created>=? ORDER BY id", (s,))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "Sana", "Mijoz", "Telefon", "Turi", "Manzil", "To'lov", "Mahsulotlar", "Chegirma", "Yetkazish", "Bonus", "Jami", "Holat", "Baho"])
    for o in rows:
        items = "; ".join("%s x%d" % (i["name"], i["qty"]) for i in core.order_items(o["id"]))
        w.writerow([o["id"], o["created"], o["name"], o["phone"], o["kind"], o["address"], o["payment"], items, o["discount"], o["fee"],
                    o["bonus_used"], o["total"], o["status"], o["rating"] or ""])
    data = ("﻿" + buf.getvalue()).encode("utf-8")  # Excel uchun BOM
    bot().send_document(chat, "buyurtmalar_%s.csv" % period, data, "📄 %d ta buyurtma" % len(rows))


def send_backup(chat):
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    try:
        dst = sqlite3.connect(path)
        db.conn().backup(dst)
        dst.close()
        with open(path, "rb") as f:
            bot().send_document(chat, "fastfood_%s.sqlite3" % now().strftime("%Y%m%d_%H%M"), f.read(), "💾 Baza zaxira nusxasi")
    finally:
        os.remove(path)


# ------------------------------------------------------------------ xabar yuborish
def broadcast(admin, data):
    users = [r["id"] for r in q("SELECT id FROM users WHERE blocked=0")]
    ok = fail = 0
    for uid in users:
        if data.get("photo"):
            r = bot().try_call("sendPhoto", chat_id=uid, photo=data["photo"], caption=data.get("text", ""), parse_mode="HTML")
        else:
            r = bot().send(uid, data["text"])
        if r:
            ok += 1
        else:
            fail += 1
            db.x("UPDATE users SET blocked=1 WHERE id=?", (uid,))
    bot().send(admin, "📣 Xabar yuborildi.\n✅ Yetkazildi: %d\n🚫 Yetkazilmadi: %d" % (ok, fail))


# ------------------------------------------------------------------ callback
def on_callback(cb, parts):
    uid, msg = cb["from"]["id"], cb["message"]
    if not core.is_admin(uid):
        return bot().answer(cb["id"], "Faqat admin uchun", True)
    a = parts[1] if len(parts) > 1 else "home"
    P = parts[2:]
    ans = lambda t=None, al=False: bot().answer(cb["id"], t, al)
    if a == "home":
        set_state(uid, None)
        home(uid, msg)
    elif a == "cancel":
        set_state(uid, None)
        bot().send(uid, "Bekor qilindi.", core.main_menu(uid))
        home(uid)
    elif a == "stat":
        per = P[0]
        ui.show(msg, stats_text(per), ik([[b("Bugun", "a|stat|day"), b("7 kun", "a|stat|week"), b("30 kun", "a|stat|month")], back()]))
    elif a == "ord":
        orders_menu(msg)
    elif a == "ol":
        orders_list(msg, P[0])
    elif a == "o":
        order_show(uid, int(P[0]))
    elif a == "osr":
        ask(uid, "adm_osr", {}, "🔎 Buyurtma raqamini yozing (masalan: 125):")
    elif a == "menu":
        menu_home(msg)
    elif a == "cat":
        cat_view(msg, int(P[0]))
    elif a == "catadd":
        ask(uid, "adm_catadd", {}, "Yangi kategoriya nomini yozing (emoji bilan, masalan: 🍝 Pasta):")
    elif a == "catren":
        ask(uid, "adm_catren", {"cid": int(P[0])}, "Kategoriyaning yangi nomini yozing:")
    elif a == "cattog":
        db.x("UPDATE cats SET active=1-active WHERE id=?", (int(P[0]),))
        cat_view(msg, int(P[0]))
    elif a == "catdel":
        cid = int(P[0])
        n = q1("SELECT COUNT(*) n FROM products WHERE cat_id=?", (cid,))["n"]
        if n:
            ans("Avval kategoriyadagi %d ta taomni o'chiring yoki ko'chiring (yoki kategoriyani yashiring)." % n, True)
        elif P[1:] == ["y"]:
            db.x("DELETE FROM cats WHERE id=?", (cid,))
            menu_home(msg)
        else:
            ui.show(msg, "Kategoriya o'chirilsinmi?", ik([[b("🗑 Ha, o'chirish", "a|catdel|%d|y" % cid), b("Yo'q", "a|cat|%d" % cid)]]))
    elif a == "pr":
        prod_view(msg, int(P[0]))
    elif a == "pradd":
        ask(uid, "adm_pa_name", {"cid": int(P[0])}, "🍽 Taom nomini yozing:")
    elif a == "pe":
        pid, field = int(P[0]), P[1]
        hint = {"price": "Yangi narxni yozing (so'mda, faqat raqam):", "name": "Yangi nomni yozing:", "descr": "Yangi tavsifni yozing:",
                "photo": "Yangi rasmni yuboring (rasm sifatida):", "stock": "Qoldiq sonini yozing (cheksiz uchun: -):"}[field]
        ask(uid, "adm_pe", {"pid": pid, "field": field}, hint)
    elif a == "ptog":
        db.x("UPDATE products SET active=1-active WHERE id=?", (int(P[0]),))
        prod_view(msg, int(P[0]))
    elif a == "pmv":
        cats = q("SELECT * FROM cats ORDER BY sort,id")
        ui.show(msg, "Qaysi kategoriyaga ko'chiramiz?", ik([[b(c["name"], "a|pmv2|%s|%d" % (P[0], c["id"]))] for c in cats] + [back("a|pr|%s" % P[0])]))
    elif a == "pmv2":
        db.x("UPDATE products SET cat_id=? WHERE id=?", (int(P[1]), int(P[0])))
        prod_view(msg, int(P[0]))
    elif a == "pdel":
        pid = int(P[0])
        if P[1:] == ["y"]:
            p = q1("SELECT cat_id FROM products WHERE id=?", (pid,))
            db.x("DELETE FROM carts WHERE pid=?", (pid,))
            db.x("DELETE FROM favs WHERE pid=?", (pid,))
            db.x("DELETE FROM products WHERE id=?", (pid,))
            cat_view(msg, p["cat_id"] if p else 0)
        else:
            ui.show(msg, "Taom o'chirilsinmi? (Eski buyurtmalar tarixi saqlanadi)", ik([[b("🗑 Ha", "a|pdel|%d|y" % pid), b("Yo'q", "a|pr|%d" % pid)]]))
    elif a == "promo":
        promo_home(msg)
    elif a == "pc":
        promo_view(msg, P[0])
    elif a == "pct":
        db.x("UPDATE promos SET active=1-active WHERE code=?", (P[0],))
        promo_view(msg, P[0])
    elif a == "pcd":
        db.x("DELETE FROM promos WHERE code=?", (P[0],))
        promo_home(msg)
    elif a == "pcadd":
        ask(uid, "adm_pc_code", {}, "🎟 Promokod nomini yozing (lotin harf va raqam, masalan: YANGI15):")
    elif a == "pck":
        d = get_state(uid)[1]
        d["kind"] = P[0]
        ask(uid, "adm_pc_value", d, "Chegirma qiymatini yozing (%s):" % ("foiz, masalan 15" if P[0] == "percent" else "so'mda, masalan 10000"))
    elif a == "news":
        news_home(msg)
    elif a == "nw":
        n = q1("SELECT * FROM news WHERE id=?", (int(P[0]),))
        if n:
            ui.show(msg, "🎁 <b>%s</b>\n%s" % (e(n["title"]), e(n["text"])), ik([[b("👁 Yoqish/o'chirish", "a|nwt|%d" % n["id"]), b("🗑 O'chirish", "a|nwd|%d" % n["id"])], back("a|news")]))
    elif a == "nwt":
        db.x("UPDATE news SET active=1-active WHERE id=?", (int(P[0]),))
        news_home(msg)
    elif a == "nwd":
        db.x("DELETE FROM news WHERE id=?", (int(P[0]),))
        news_home(msg)
    elif a == "nwadd":
        ask(uid, "adm_nw_title", {}, "🎁 Aksiya sarlavhasini yozing:")
    elif a == "bc":
        ask(uid, "adm_bc", {}, "📣 Mijozlarga yuboriladigan xabarni yozing yoki rasm (izoh bilan) yuboring.\n<i>Barcha mijozlarga yuboriladi.</i>")
    elif a == "bcgo":
        d = get_state(uid)[1]
        set_state(uid, None)
        ui.show(msg, "⏳ Xabar yuborilmoqda...")
        threading.Thread(target=broadcast, args=(uid, d), daemon=True).start()
    elif a == "staff":
        staff_home(msg)
    elif a == "sa":
        ask(uid, "adm_sa", {"role": P[0]}, "Xodimning Telegram ID raqamini yozing yoki uning biror xabarini shu yerga forward qiling.\n"
                                           "<i>ID ni @userinfobot orqali bilish mumkin.</i>")
    elif a == "sd":
        db.x("DELETE FROM staff WHERE id=? AND role=?", (int(P[0]), P[1]))
        staff_home(msg)
    elif a == "set":
        settings_home(msg)
    elif a == "sv":
        ask(uid, "adm_sv", {"key": P[0]}, "Yangi qiymatni yozing (hozirgi: %s):" % e(S(P[0])))
    elif a == "st":
        db.set_S(P[0], 0 if Si(P[0]) else 1) if P[0] in ("pickup", "pay_cash", "pay_card", "pay_online", "daily_report") else None
        settings_home(msg)
    elif a == "mode":
        db.set_S("mode", {"auto": "open", "open": "closed", "closed": "auto"}[S("mode")])
        settings_home(msg)
    elif a == "sloc":
        ask(uid, "adm_loc", {}, "📍 Do'kon lokatsiyasini yuboring (📎 → Lokatsiya):")
    elif a == "toggle":
        db.set_S("mode", "closed" if core.shop_open() else "open")
        home(uid, msg)
    elif a == "exp":
        export_menu(msg)
    elif a == "csv":
        send_csv(uid, P[0])
    elif a == "backup":
        send_backup(uid)
    ans()


# ------------------------------------------------------------------ matnli kiritish
def on_input(m, step, data):
    """Admin suhbat bosqichlari. True qaytarsa — xabar ishlatildi."""
    uid = m["from"]["id"]
    text = (m.get("text") or "").strip()
    photo = (m.get("photo") or [None])[-1]
    if not core.is_admin(uid):
        set_state(uid, None)
        return False
    if text in ("/cancel", "❌ Bekor qilish"):
        set_state(uid, None)
        bot().send(uid, "Bekor qilindi.", core.main_menu(uid))
        return True
    num = lambda s: int(s.replace(" ", "")) if s.replace(" ", "").isdigit() else None

    if step == "adm_osr":
        n = num(text)
        set_state(uid, None)
        order_show(uid, n or 0)
    elif step == "adm_catadd":
        db.x("INSERT INTO cats(name,sort) VALUES(?,(SELECT COALESCE(MAX(sort),0)+1 FROM cats))", (text[:40],))
        set_state(uid, None)
        bot().send(uid, "✅ Kategoriya qo'shildi.", ik([[b("🍽 Menyu boshqaruvi", "a|menu")]]))
    elif step == "adm_catren":
        db.x("UPDATE cats SET name=? WHERE id=?", (text[:40], data["cid"]))
        set_state(uid, None)
        bot().send(uid, "✅ Nomi yangilandi.", ik([[b("⬅️ Kategoriya", "a|cat|%d" % data["cid"])]]))
    elif step == "adm_pa_name":
        data["name"] = text[:60]
        ask(uid, "adm_pa_price", data, "💰 Narxini yozing (so'mda, faqat raqam):")
    elif step == "adm_pa_price":
        n = num(text)
        if not n or n <= 0:
            bot().send(uid, "Narx musbat butun son bo'lishi kerak. Qayta yozing:")
            return True
        data["price"] = n
        ask(uid, "adm_pa_descr", data, "📝 Qisqa tavsif yozing (yoki «-» yuboring):")
    elif step == "adm_pa_descr":
        data["descr"] = "" if text == "-" else text[:300]
        ask(uid, "adm_pa_photo", data, "🖼 Taom rasmini yuboring (rasm sifatida) yoki «-» yozing:")
    elif step == "adm_pa_photo":
        if not photo and text != "-":
            bot().send(uid, "Rasm yuboring yoki «-» yozing.")
            return True
        pid = db.x("INSERT INTO products(cat_id,name,descr,price,photo_id,sort) VALUES(?,?,?,?,?,(SELECT COALESCE(MAX(sort),0)+1 FROM products WHERE cat_id=?))",
                   (data["cid"], data["name"], data["descr"], data["price"], photo["file_id"] if photo else None, data["cid"])).lastrowid
        set_state(uid, None)
        bot().send(uid, "✅ Taom qo'shildi: <b>%s</b>" % e(data["name"]), ik([[b("✏️ Tahrirlash", "a|pr|%d" % pid), b("➕ Yana taom", "a|pradd|%d" % data["cid"])]]))
    elif step == "adm_pe":
        f, pid = data["field"], data["pid"]
        if f == "photo":
            if not photo:
                bot().send(uid, "Rasm sifatida yuboring.")
                return True
            db.x("UPDATE products SET photo_id=?, photo=NULL WHERE id=?", (photo["file_id"], pid))
        elif f == "price":
            n = num(text)
            if not n or n <= 0:
                bot().send(uid, "Narx musbat butun son bo'lishi kerak.")
                return True
            db.x("UPDATE products SET price=? WHERE id=?", (n, pid))
        elif f == "stock":
            if text == "-":
                db.x("UPDATE products SET stock=NULL WHERE id=?", (pid,))
            else:
                n = num(text)
                if n is None:
                    bot().send(uid, "Son yozing yoki «-» (cheksiz).")
                    return True
                db.x("UPDATE products SET stock=? WHERE id=?", (n, pid))
        else:
            db.x("UPDATE products SET %s=? WHERE id=?" % f, (text[:300], pid))
        set_state(uid, None)
        bot().send(uid, "✅ Yangilandi.", ik([[b("⬅️ Taomga qaytish", "a|pr|%d" % pid)]]))
    elif step == "adm_pc_code":
        code = "".join(ch for ch in text.upper() if ch.isalnum())[:20]
        if len(code) < 3 or q1("SELECT 1 FROM promos WHERE code=?", (code,)):
            bot().send(uid, "Kod kamida 3 belgi va noyob bo'lishi kerak. Qayta yozing:")
            return True
        data["code"] = code
        ask(uid, "adm_pc_kind", data, "Chegirma turi:", ik([[b("📉 Foiz (%)", "a|pck|percent"), b("💵 Summa (so'm)", "a|pck|amount")]]))
    elif step == "adm_pc_value":
        n = num(text)
        if not n or n <= 0 or (data["kind"] == "percent" and n > 90):
            bot().send(uid, "To'g'ri qiymat yozing (foiz uchun 1–90).")
            return True
        data["value"] = n
        ask(uid, "adm_pc_min", data, "Minimal buyurtma summasi (so'm, yo'q bo'lsa 0):")
    elif step == "adm_pc_min":
        n = num(text)
        if n is None:
            bot().send(uid, "Raqam yozing.")
            return True
        data["min"] = n
        ask(uid, "adm_pc_uses", data, "Necha marta ishlatish mumkin? (umumiy limit; cheksiz uchun 0):")
    elif step == "adm_pc_uses":
        n = num(text)
        if n is None:
            bot().send(uid, "Raqam yozing.")
            return True
        db.x("INSERT INTO promos(code,kind,value,min_total,uses_left) VALUES(?,?,?,?,?)",
             (data["code"], data["kind"], data["value"], data["min"], n or None))
        set_state(uid, None)
        bot().send(uid, "✅ Promokod yaratildi: <b>%s</b>" % e(data["code"]), ik([[b("🎟 Promokodlar", "a|promo")]]))
    elif step == "adm_nw_title":
        data["title"] = text[:80]
        ask(uid, "adm_nw_text", data, "Aksiya matnini yozing:")
    elif step == "adm_nw_text":
        data["text"] = text[:800]
        ask(uid, "adm_nw_photo", data, "Rasm yuboring yoki «-» yozing:")
    elif step == "adm_nw_photo":
        if not photo and text != "-":
            bot().send(uid, "Rasm yuboring yoki «-» yozing.")
            return True
        db.x("INSERT INTO news(title,text,photo_id,created) VALUES(?,?,?,?)", (data["title"], data["text"], photo["file_id"] if photo else None, now_s()))
        set_state(uid, None)
        bot().send(uid, "✅ Aksiya qo'shildi.", ik([[b("🎁 Aksiyalar", "a|news")]]))
    elif step == "adm_bc":
        d = {"text": m.get("caption") or text}
        if photo:
            d["photo"] = photo["file_id"]
        if not d["text"] and not photo:
            bot().send(uid, "Matn yoki rasm yuboring.")
            return True
        set_state(uid, "adm_bc_ok", d)
        n = q1("SELECT COUNT(*) n FROM users WHERE blocked=0")["n"]
        bot().send(uid, "👆 Xabar ko'rinishi (pastda). <b>%d</b> ta mijozga yuboriladi." % n)
        if photo:
            bot().try_call("sendPhoto", chat_id=uid, photo=photo["file_id"], caption=d["text"], parse_mode="HTML")
        else:
            bot().send(uid, d["text"])
        bot().send(uid, "Yuboramizmi?", ik([[b("✅ Yuborish", "a|bcgo"), b("❌ Bekor", "a|cancel")]]))
    elif step == "adm_sa":
        fwd = (m.get("forward_from") or (m.get("forward_origin") or {}).get("sender_user") or {})
        sid = fwd.get("id") or num(text)
        if not sid:
            bot().send(uid, "ID raqam yozing yoki xodim xabarini forward qiling.")
            return True
        u = q1("SELECT name FROM users WHERE id=?", (sid,))
        name = fwd.get("first_name") or (u["name"] if u else "")
        db.x("INSERT INTO staff(id,role,name) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET role=excluded.role,name=excluded.name,active=1", (sid, data["role"], name))
        set_state(uid, None)
        bot().send(uid, "✅ Xodim qo'shildi (%s). Unga botga /start yozishni ayting." % e(name or sid), ik([[b("👥 Xodimlar", "a|staff")]]))
    elif step == "adm_sv":
        k = data["key"]
        val = text
        if k in ("delivery_fee", "free_over", "min_order", "cashback_pct", "bonus_max_pct"):
            n = num(val)
            if n is None:
                bot().send(uid, "Raqam yozing.")
                return True
            val = n
        elif k in ("open", "close") and core.hm(val, None) is None:
            bot().send(uid, "Vaqtni SS:DD ko'rinishida yozing (masalan 10:00).")
            return True
        db.set_S(k, val)
        set_state(uid, None)
        bot().send(uid, "✅ Saqlandi.", ik([[b("⚙️ Sozlamalar", "a|set")]]))
    elif step == "adm_loc":
        loc = m.get("location")
        if not loc:
            bot().send(uid, "Lokatsiya yuboring.")
            return True
        db.set_S("lat", loc["latitude"])
        db.set_S("lng", loc["longitude"])
        set_state(uid, None)
        bot().send(uid, "✅ Lokatsiya saqlandi.", ik([[b("⚙️ Sozlamalar", "a|set")]]))
    else:
        return False
    return True
