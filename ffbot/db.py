"""SQLite bazasi: sxema, sozlamalar, yordamchi funksiyalar."""
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

DB_PATH = os.getenv("DB_PATH", "fastfood.sqlite3")
TZ = timezone(timedelta(hours=int(os.getenv("TZ_OFFSET", "5"))))
_local = threading.local()
WLOCK = threading.RLock()  # yozuvlarni ketma-ket bajarish uchun

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT, phone TEXT, bonus INTEGER DEFAULT 0,
  blocked INTEGER DEFAULT 0, joined TEXT, last_seen TEXT, ref_by INTEGER, promo TEXT
);
CREATE TABLE IF NOT EXISTS addrs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, text TEXT, lat REAL, lng REAL
);
CREATE TABLE IF NOT EXISTS cats(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, sort INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cat_id INTEGER NOT NULL, name TEXT NOT NULL, descr TEXT DEFAULT '',
  price INTEGER NOT NULL, photo TEXT, photo_id TEXT, stock INTEGER, active INTEGER DEFAULT 1,
  sort INTEGER DEFAULT 0, sold INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS favs(uid INTEGER, pid INTEGER, PRIMARY KEY(uid,pid));
CREATE TABLE IF NOT EXISTS carts(uid INTEGER, pid INTEGER, qty INTEGER, PRIMARY KEY(uid,pid));
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, name TEXT, phone TEXT,
  kind TEXT DEFAULT 'delivery', address TEXT, lat REAL, lng REAL,
  payment TEXT, pay_status TEXT DEFAULT 'unpaid',
  subtotal INTEGER, fee INTEGER DEFAULT 0, discount INTEGER DEFAULT 0, bonus_used INTEGER DEFAULT 0, total INTEGER,
  promo TEXT, comment TEXT, status TEXT DEFAULT 'new', courier_id INTEGER, cancel_reason TEXT,
  rating INTEGER, rating_text TEXT, created TEXT, updated TEXT, remind_sent INTEGER DEFAULT 0, cashback INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_orders_uid ON orders(uid);
CREATE INDEX IF NOT EXISTS ix_orders_status ON orders(status);
CREATE TABLE IF NOT EXISTS order_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, pid INTEGER, name TEXT, price INTEGER, qty INTEGER
);
CREATE INDEX IF NOT EXISTS ix_items_order ON order_items(order_id);
CREATE TABLE IF NOT EXISTS order_msgs(order_id INTEGER, chat_id INTEGER, msg_id INTEGER, PRIMARY KEY(order_id,chat_id));
CREATE TABLE IF NOT EXISTS promos(
  code TEXT PRIMARY KEY, kind TEXT, value INTEGER, min_total INTEGER DEFAULT 0,
  uses_left INTEGER, expires TEXT, active INTEGER DEFAULT 1, used INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS promo_use(code TEXT, uid INTEGER, PRIMARY KEY(code,uid));
CREATE TABLE IF NOT EXISTS staff(id INTEGER PRIMARY KEY, role TEXT NOT NULL, name TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS state(uid INTEGER PRIMARY KEY, step TEXT, data TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS news(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, text TEXT, photo_id TEXT, created TEXT, active INTEGER DEFAULT 1);
"""

DEFAULTS = {
    "shop_name": "Fast Food",
    "phone": "+998 90 000 00 00",
    "address": "Toshkent shahri",
    "open": "10:00",
    "close": "23:00",
    "mode": "auto",            # auto | open | closed
    "delivery_fee": "10000",
    "free_over": "150000",
    "min_order": "30000",
    "cashback_pct": "3",
    "bonus_max_pct": "50",
    "pickup": "1",
    "pay_cash": "1",
    "pay_card": "1",
    "pay_online": "1",
    "welcome": "Mazali taomlarni tez va issiq yetkazib beramiz!",
    "lat": "",
    "lng": "",
    "daily_report": "1",
    "report_hour": "23",
}


def conn():
    c = getattr(_local, "c", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA foreign_keys=ON")
        _local.c = c
    return c


def q(sql, args=()):
    return conn().execute(sql, args).fetchall()


def q1(sql, args=()):
    return conn().execute(sql, args).fetchone()


def x(sql, args=()):
    """Yozuv (tranzaksiya bilan)."""
    with WLOCK:
        c = conn()
        cur = c.execute(sql, args)
        c.commit()
        return cur


class tx:
    """with tx() as c: ... — bir nechta yozuvni bitta tranzaksiyada bajarish."""

    def __enter__(self):
        WLOCK.acquire()
        self.c = conn()
        self.c.execute("BEGIN IMMEDIATE")
        return self.c

    def __exit__(self, et, ev, tb):
        try:
            if et:
                self.c.rollback()
            else:
                self.c.commit()
        finally:
            WLOCK.release()
        return False


def now():
    return datetime.now(TZ)


def now_s():
    return now().strftime("%Y-%m-%d %H:%M:%S")


def init():
    c = conn()
    c.executescript(SCHEMA)
    for k, v in DEFAULTS.items():
        c.execute("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", (k, v))
    c.commit()
    if not q1("SELECT 1 FROM cats LIMIT 1"):
        seed()


def S(k):
    r = q1("SELECT v FROM settings WHERE k=?", (k,))
    return r["v"] if r else DEFAULTS.get(k, "")


def Si(k):
    try:
        return int(S(k) or 0)
    except ValueError:
        return 0


def set_S(k, v):
    x("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


# --- holat (suhbat bosqichi) ------------------------------------------------------
def get_state(uid):
    r = q1("SELECT step,data FROM state WHERE uid=?", (uid,))
    if not r:
        return None, {}
    try:
        return r["step"], json.loads(r["data"] or "{}")
    except ValueError:
        return r["step"], {}


def set_state(uid, step, data=None):
    if step is None:
        x("DELETE FROM state WHERE uid=?", (uid,))
    else:
        x("INSERT INTO state(uid,step,data,ts) VALUES(?,?,?,?) ON CONFLICT(uid) DO UPDATE SET step=excluded.step,data=excluded.data,ts=excluded.ts",
          (uid, step, json.dumps(data or {}, ensure_ascii=False), time.time()))


# --- boshlang'ich menyu -----------------------------------------------------------
def seed():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    img = lambda n: os.path.join(here, "assets", "products", n + ".jpg")
    cats = [
        ("🍔 Burgerlar", "burger", [
            ("Classic Burger", "Mol go'shti kotleti, pishloq, yangi sabzavot va maxsus sous", 28000),
            ("Cheese Burger", "Ikki karra pishloq, mol go'shti kotleti, tuzlangan bodring", 33000),
            ("Double Burger", "Ikkita kotlet, pishloq, salat, pomidor, sous", 42000),
            ("Chicken Burger", "Qarsildoq tovuq filesi, salat, mayonez", 30000)]),
        ("🌯 Lavashlar", "lavash", [
            ("Tovuqli lavash", "Tovuq go'shti, yangi sabzavot, maxsus sous", 27000),
            ("Mol go'shtli lavash", "Mol go'shti, pomidor, bodring, sous", 32000),
            ("Pishloqli lavash", "Tovuq, mozzarella pishlog'i, sous", 30000)]),
        ("🌭 Hot-dog", "hotdog", [
            ("Classic Hot-dog", "Sosiska, sous va qovurilgan piyoz", 18000),
            ("Cheese Hot-dog", "Pishloqli sosiska, sous", 22000)]),
        ("🍕 Pitsa", "pizza", [
            ("Margarita 30 sm", "Pishloq va pomidor sousi", 55000),
            ("Pepperoni 30 sm", "Pepperoni, mozzarella, pomidor sousi", 68000)]),
        ("🍟 Gazaklar", "fries", [
            ("Fri kartoshka", "Qarsildoq kartoshka", 15000),
            ("Fri katta", "Katta porsiya kartoshka fri", 20000),
            ("Naggets (6 dona)", "Tovuq naggetslari, sous bilan", 24000)]),
        ("🥤 Ichimliklar", "drink", [
            ("Coca-Cola 0.5L", "Sovuq gazlangan ichimlik", 10000),
            ("Fanta 0.5L", "Sovuq gazlangan ichimlik", 10000),
            ("Suv 0.5L", "Gazsiz ichimlik suvi", 5000)]),
        ("🎁 Kombo", "combo", [
            ("Burger Kombo", "Burger + fri + ichimlik", 45000),
            ("Oilaviy Kombo", "2 burger + 2 lavash + 2 fri + 2 ichimlik", 125000)]),
    ]
    with tx() as c:
        for i, (name, ph, items) in enumerate(cats):
            cid = c.execute("INSERT INTO cats(name,sort) VALUES(?,?)", (name, i)).lastrowid
            for j, (n, d, p) in enumerate(items):
                c.execute("INSERT INTO products(cat_id,name,descr,price,photo,sort) VALUES(?,?,?,?,?,?)",
                          (cid, n, d, p, img(ph), j))
        c.execute("INSERT INTO promos(code,kind,value,min_total,uses_left,active) VALUES('WELCOME10','percent',10,50000,NULL,1)")


def money(v):
    return "{:,}".format(int(v or 0)).replace(",", " ") + " so'm"
