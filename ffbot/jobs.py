"""Fon vazifalari: kunlik hisobot, eskirgan buyurtmalar eslatmasi, to'lanmagan buyurtmalarni bekor qilish."""
import logging
import threading
import time
from datetime import timedelta

from . import admin, core, db, staff, ui
from .core import q, q1, S, Si
from .db import now, now_s

log = logging.getLogger("ff.jobs")
_reminded = set()


def tick():
    n = now()
    # 1) to'lanmagan onlayn buyurtmalar (30 daqiqa)
    lim = (n - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    for o in q("SELECT id FROM orders WHERE status='pending_pay' AND created<?", (lim,)):
        staff.cancel_order(o["id"], "To'lov kutilib muddati o'tdi")
    # 2) 10 daqiqadan beri qabul qilinmagan buyurtma
    lim = (n - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    for o in q("SELECT id FROM orders WHERE status='new' AND created<?", (lim,)):
        if o["id"] not in _reminded:
            _reminded.add(o["id"])
            staff.alert_admins("⏰ Buyurtma #%d 10 daqiqadan beri qabul qilinmadi!" % o["id"])
    # 3) kunlik hisobot
    if Si("daily_report") and n.hour == Si("report_hour") and db.S("last_report") != n.strftime("%Y-%m-%d"):
        db.set_S("last_report", n.strftime("%Y-%m-%d"))
        text = admin.stats_text("day")
        for a in core.staff_ids("admin"):
            ui.BOT.send(a, "📈 <b>Kunlik hisobot</b>\n\n" + text)
    # 4) eski holatlarni tozalash (3 kun)
    db.x("DELETE FROM state WHERE ts<?", (time.time() - 3 * 86400,))


def loop():
    while True:
        try:
            tick()
        except Exception:
            log.exception("job xatosi")
        time.sleep(60)


def start():
    threading.Thread(target=loop, daemon=True, name="jobs").start()
