#!/usr/bin/env python3
"""Davomat - xodimlar davomati serveri (faqat Python standart kutubxonasi).

Xodim ilovasi: login, joylashuv + selfi bilan kelish/ketish, smena jadvali,
tarix, e'lonlar, o'yin natijalari.
Rahbar paneli: /admin (parol bilan), xodimlar, kunlik davomat, oylik hisobot,
smenalar, sozlamalar, e'lonlar, selfilar.
"""
import base64
import csv
import hashlib
import hmac
import http.server
import io
import json
import math
import os
import re
import secrets
import sqlite3
import threading
import urllib.parse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

PORT = int(os.environ.get("DAVOMAT_PORT", "8784"))
DB_PATH = os.environ.get("DAVOMAT_DB", "/opt/davomat/davomat.db")
SELFIE_DIR = os.environ.get("DAVOMAT_SELFIE_DIR", "/opt/davomat/selfies")
ADMIN_PASSWORD = os.environ.get("DAVOMAT_ADMIN_PASSWORD", "")
TZ = timezone(timedelta(hours=int(os.environ.get("DAVOMAT_TZ_OFFSET", "5"))))
ADMIN_HTML_PATH = os.environ.get(
    "DAVOMAT_ADMIN_HTML", os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin.html"))
MAX_BODY = 6 * 1024 * 1024
MAX_SELFIE = 3 * 1024 * 1024

DEFAULT_SETTINGS = {
    "company_name": "Toza Gilam",
    "work_lat": "",
    "work_lng": "",
    "radius_m": "200",
    "work_start": "09:00",
    "work_end": "18:00",
    "work_days": "1,2,3,4,5,6",  # 1=Dushanba ... 7=Yakshanba
    "late_grace_min": "10",
    "require_selfie": "1",
    "require_location": "1",
}

_lock = threading.Lock()
_admin_tokens = {}  # token -> yaratilgan vaqt


# ---------------------------------------------------------------- vaqt / yordamchi
def now():
    return datetime.now(TZ)


def today_str():
    return now().date().isoformat()


def parse_hm(s):
    if not isinstance(s, str):
        return None
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", s)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None
    return h * 60 + mi


def valid_day(s):
    try:
        return date.fromisoformat(s).isoformat() == s
    except (TypeError, ValueError):
        return False


def valid_month(s):
    return isinstance(s, str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s) is not None


def haversine_m(lat1, lng1, lat2, lng2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def normalize_phone(p):
    digits = re.sub(r"\D", "", str(p or ""))
    if len(digits) == 9:
        digits = "998" + digits
    return digits


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 100_000).hex()
    return h, salt


def check_password(password, h, salt):
    calc, _ = hash_password(password, salt)
    return hmac.compare_digest(calc, h)


# ---------------------------------------------------------------- baza
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def dbc():
    """Ulanish: muvaffaqiyatda commit, xatoda rollback, oxirida yopiladi."""
    conn = db()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    d = os.path.dirname(DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    os.makedirs(SELFIE_DIR, exist_ok=True)
    with dbc() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS employees(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL UNIQUE,
            position TEXT DEFAULT '',
            pw_hash TEXT NOT NULL,
            pw_salt TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY,
            employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shifts(
            employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            day TEXT NOT NULL,
            start TEXT,
            end TEXT,
            off INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT '',
            PRIMARY KEY(employee_id, day)
        );
        CREATE TABLE IF NOT EXISTS attendance(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            day TEXT NOT NULL,
            check_in TEXT,
            check_out TEXT,
            in_lat REAL, in_lng REAL, in_dist REAL,
            out_lat REAL, out_lng REAL, out_dist REAL,
            in_selfie TEXT, out_selfie TEXT,
            late_min INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT '',
            UNIQUE(employee_id, day)
        );
        CREATE TABLE IF NOT EXISTS announcements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS game_results(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
            game TEXT NOT NULL,
            result TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))


def get_settings(c):
    s = dict(DEFAULT_SETTINGS)
    for row in c.execute("SELECT key, value FROM settings"):
        s[row["key"]] = row["value"]
    return s


def work_days_set(settings):
    out = set()
    for p in str(settings.get("work_days", "")).split(","):
        p = p.strip()
        if p.isdigit() and 1 <= int(p) <= 7:
            out.add(int(p))
    return out


def shift_for(c, settings, employee_id, day):
    """Berilgan kun uchun smena: {'start','end','off','custom'}."""
    row = c.execute("SELECT * FROM shifts WHERE employee_id=? AND day=?", (employee_id, day)).fetchone()
    if row:
        return {"start": row["start"] or settings["work_start"], "end": row["end"] or settings["work_end"],
                "off": bool(row["off"]), "custom": True, "note": row["note"] or ""}
    wd = date.fromisoformat(day).isoweekday()
    return {"start": settings["work_start"], "end": settings["work_end"],
            "off": wd not in work_days_set(settings), "custom": False, "note": ""}


def employee_public(row):
    return {"id": row["id"], "name": row["name"], "phone": row["phone"],
            "position": row["position"] or "", "active": bool(row["active"])}


def attendance_public(row, with_selfie_flags=True):
    if row is None:
        return None
    d = {"day": row["day"], "check_in": row["check_in"], "check_out": row["check_out"],
         "late_min": row["late_min"], "in_dist": row["in_dist"], "out_dist": row["out_dist"],
         "note": row["note"] or ""}
    if with_selfie_flags:
        d["in_selfie"] = bool(row["in_selfie"])
        d["out_selfie"] = bool(row["out_selfie"])
    d["worked_min"] = worked_minutes(row)
    return d


def worked_minutes(row):
    if not row["check_in"] or not row["check_out"]:
        return 0
    a, b = parse_hm(row["check_in"][:5]), parse_hm(row["check_out"][:5])
    if a is None or b is None:
        return 0
    return max(0, b - a)


def save_selfie(data_url, employee_id, day, kind):
    if not data_url:
        return None
    m = re.match(r"data:image/(jpeg|jpg|png|webp);base64,(.+)$", data_url, re.S)
    raw_b64 = m.group(2) if m else data_url
    try:
        raw = base64.b64decode(raw_b64, validate=False)
    except (ValueError, TypeError):
        return None
    if not raw or len(raw) > MAX_SELFIE:
        return None
    ext = "png" if raw[:4] == b"\x89PNG" else ("webp" if raw[8:12] == b"WEBP" else "jpg")
    if ext == "jpg" and raw[:2] != b"\xff\xd8":
        return None
    folder = os.path.join(SELFIE_DIR, day)
    os.makedirs(folder, exist_ok=True)
    name = f"{employee_id}_{kind}.{ext}"
    with open(os.path.join(folder, name), "wb") as f:
        f.write(raw)
    return f"{day}/{name}"


def month_days(month):
    y, m = int(month[:4]), int(month[5:7])
    d = date(y, m, 1)
    out = []
    while d.month == m:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def month_report(c, month):
    settings = get_settings(c)
    today = today_str()
    days = [d for d in month_days(month) if d <= today]
    emps = c.execute("SELECT * FROM employees WHERE active=1 ORDER BY name").fetchall()
    out = []
    for e in emps:
        att = {r["day"]: r for r in c.execute(
            "SELECT * FROM attendance WHERE employee_id=? AND day LIKE ?", (e["id"], month + "-%"))}
        present = late_count = late_total = worked = absent = 0
        created_day = (e["created_at"] or "")[:10]
        for d in days:
            r = att.get(d)
            if r and r["check_in"]:
                present += 1
                if r["late_min"] > 0:
                    late_count += 1
                    late_total += r["late_min"]
                worked += worked_minutes(r)
            else:
                sh = shift_for(c, settings, e["id"], d)
                # Bugun hali tugamagan bo'lsa yoki xodim keyin qo'shilgan bo'lsa - kelmadi deb hisoblamaymiz
                if not sh["off"] and d < today and d >= created_day:
                    absent += 1
        out.append({"employee": employee_public(e), "present_days": present, "late_days": late_count,
                    "late_total_min": late_total, "worked_min": worked, "absent_days": absent})
    return out


# ---------------------------------------------------------------- HTTP
class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "Davomat/1.0"

    # --- javob yordamchilari
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Admin-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _ok(self, data=None):
        d = {"ok": True}
        d.update(data or {})
        self._send(200, d)

    def _err(self, code, msg, extra=None):
        d = {"ok": False, "error": msg}
        d.update(extra or {})
        self._send(code, d)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("too_big")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("bad_json")
        return data

    def _query(self):
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}

    def _path(self):
        p = urllib.parse.urlparse(self.path).path
        if p.startswith("/davomat-api"):
            p = p[len("/davomat-api"):] or "/"
        return p.rstrip("/") or "/"

    # --- autentifikatsiya
    def _employee(self, c):
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.startswith("Bearer ") else ""
        if not token:
            return None
        row = c.execute("""SELECT e.* FROM sessions s JOIN employees e ON e.id = s.employee_id
                           WHERE s.token=? AND e.active=1""", (token,)).fetchone()
        return row

    def _is_admin(self, q=None):
        token = self.headers.get("X-Admin-Token", "") or (q or {}).get("token", "")
        if not token:
            return False
        with _lock:
            created = _admin_tokens.get(token)
            if created is None:
                return False
            if (now() - created).total_seconds() > 7 * 24 * 3600:
                _admin_tokens.pop(token, None)
                return False
        return True

    # --- marshrutlar
    def do_OPTIONS(self):
        self._send(204, b"")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self._route("GET", {})
        except Exception as e:  # noqa: BLE001
            self._err(500, "server_xato", {"detail": str(e)[:200]})

    def do_POST(self):
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError):
            return self._err(400, "notogri_sorov")
        try:
            self._route("POST", body)
        except Exception as e:  # noqa: BLE001
            self._err(500, "server_xato", {"detail": str(e)[:200]})

    def _route(self, method, body):
        path = self._path()
        q = self._query()

        if method == "GET" and path == "/":
            return self._ok({"service": "davomat", "time": now().isoformat(timespec="seconds")})
        if method == "GET" and path == "/admin":
            try:
                with open(ADMIN_HTML_PATH, "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                return self._err(404, "admin_sahifa_yoq")

        if path.startswith("/admin/"):
            return self._admin_route(method, path, q, body)

        with dbc() as c:
            if method == "POST" and path == "/login":
                return self._login(c, body)
            emp = self._employee(c)
            if emp is None:
                return self._err(401, "kirish_kerak")
            routes = {
                ("GET", "/me"): self._me,
                ("POST", "/logout"): self._logout,
                ("POST", "/checkin"): lambda c, e, q, b: self._mark(c, e, b, "in"),
                ("POST", "/checkout"): lambda c, e, q, b: self._mark(c, e, b, "out"),
                ("GET", "/history"): self._history,
                ("GET", "/schedule"): self._schedule,
                ("GET", "/announcements"): self._announcements,
                ("POST", "/game_result"): self._game_result,
                ("GET", "/games/top"): self._games_top,
                ("POST", "/change_password"): self._change_password,
            }
            fn = routes.get((method, path))
            if fn is None:
                return self._err(404, "topilmadi")
            return fn(c, emp, q, body)

    # --- xodim
    def _login(self, c, body):
        phone = normalize_phone(body.get("phone"))
        pw = str(body.get("password") or "")
        row = c.execute("SELECT * FROM employees WHERE phone=? AND active=1", (phone,)).fetchone()
        if not row or not check_password(pw, row["pw_hash"], row["pw_salt"]):
            return self._err(401, "telefon_yoki_parol_xato")
        token = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions(token, employee_id, created_at) VALUES(?,?,?)",
                  (token, row["id"], now().isoformat(timespec="seconds")))
        return self._ok({"token": token, "employee": employee_public(row)})

    def _logout(self, c, emp, q, body):
        token = self.headers.get("Authorization", "")[7:].strip()
        c.execute("DELETE FROM sessions WHERE token=?", (token,))
        return self._ok()

    def _me(self, c, emp, q, body):
        s = get_settings(c)
        day = today_str()
        att = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day)).fetchone()
        ann = c.execute("SELECT COUNT(*) n FROM announcements").fetchone()["n"]
        return self._ok({
            "employee": employee_public(emp),
            "company_name": s["company_name"],
            "today": day,
            "server_time": now().strftime("%H:%M"),
            "shift": shift_for(c, s, emp["id"], day),
            "attendance": attendance_public(att),
            "rules": {"require_selfie": s["require_selfie"] == "1",
                      "require_location": s["require_location"] == "1" and bool(s["work_lat"]),
                      "radius_m": float(s["radius_m"] or 0)},
            "announcement_count": ann,
        })

    def _mark(self, c, emp, body, kind):
        s = get_settings(c)
        day = today_str()
        t = now().strftime("%H:%M:%S")
        att = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day)).fetchone()
        if kind == "in" and att and att["check_in"]:
            return self._err(409, "allaqachon_kelgansiz", {"attendance": attendance_public(att)})
        if kind == "out":
            if not att or not att["check_in"]:
                return self._err(409, "avval_kelishni_belgilang")
            if att["check_out"]:
                return self._err(409, "allaqachon_ketgansiz", {"attendance": attendance_public(att)})

        # joylashuv
        lat, lng, dist = body.get("lat"), body.get("lng"), None
        try:
            lat = float(lat) if lat is not None else None
            lng = float(lng) if lng is not None else None
        except (TypeError, ValueError):
            lat = lng = None
        if lat is not None and not (-90 <= lat <= 90 and -180 <= lng <= 180):
            lat = lng = None
        need_loc = s["require_location"] == "1" and s["work_lat"] and s["work_lng"]
        if s["work_lat"] and s["work_lng"] and lat is not None:
            dist = round(haversine_m(lat, lng, float(s["work_lat"]), float(s["work_lng"])), 1)
        if need_loc:
            if lat is None:
                return self._err(400, "joylashuv_kerak")
            if body.get("mock"):
                return self._err(403, "soxta_joylashuv")
            radius = float(s["radius_m"] or 0)
            if dist is not None and radius > 0 and dist > radius:
                return self._err(403, "ish_joyidan_uzoqdasiz", {"distance_m": dist, "radius_m": radius})

        # selfi
        selfie_path = None
        if body.get("selfie"):
            selfie_path = save_selfie(body.get("selfie"), emp["id"], day, kind)
            if selfie_path is None:
                return self._err(400, "rasm_notogri")
        if s["require_selfie"] == "1" and not selfie_path:
            return self._err(400, "selfi_kerak")

        if kind == "in":
            sh = shift_for(c, s, emp["id"], day)
            late = 0
            st = parse_hm(sh["start"])
            cur = parse_hm(t[:5])
            grace = int(s.get("late_grace_min") or 0)
            if st is not None and cur is not None and not sh["off"] and cur - st > grace:
                late = cur - st
            c.execute("""INSERT INTO attendance(employee_id, day, check_in, in_lat, in_lng, in_dist, in_selfie, late_min)
                         VALUES(?,?,?,?,?,?,?,?)
                         ON CONFLICT(employee_id, day) DO UPDATE SET check_in=excluded.check_in,
                           in_lat=excluded.in_lat, in_lng=excluded.in_lng, in_dist=excluded.in_dist,
                           in_selfie=excluded.in_selfie, late_min=excluded.late_min""",
                      (emp["id"], day, t, lat, lng, dist, selfie_path, late))
        else:
            c.execute("""UPDATE attendance SET check_out=?, out_lat=?, out_lng=?, out_dist=?, out_selfie=?
                         WHERE employee_id=? AND day=?""",
                      (t, lat, lng, dist, selfie_path, emp["id"], day))
        att = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day)).fetchone()
        return self._ok({"attendance": attendance_public(att)})

    def _history(self, c, emp, q, body):
        month = q.get("month") or today_str()[:7]
        if not valid_month(month):
            return self._err(400, "oy_notogri")
        s = get_settings(c)
        rows = {r["day"]: r for r in c.execute(
            "SELECT * FROM attendance WHERE employee_id=? AND day LIKE ? ORDER BY day", (emp["id"], month + "-%"))}
        today = today_str()
        created_day = (emp["created_at"] or "")[:10]
        days = []
        for d in month_days(month):
            if d > today:
                break
            if d < created_day:
                continue  # xodim hali ishga qabul qilinmagan kunlar
            sh = shift_for(c, s, emp["id"], d)
            r = rows.get(d)
            status = "keldi" if r and r["check_in"] else ("dam" if sh["off"] else ("bugun" if d == today else "kelmadi"))
            days.append({"day": d, "status": status, "shift": sh, "attendance": attendance_public(r)})
        summary = next((x for x in month_report(c, month) if x["employee"]["id"] == emp["id"]), None)
        return self._ok({"month": month, "days": days, "summary": summary})

    def _schedule(self, c, emp, q, body):
        s = get_settings(c)
        start = now().date()
        out = []
        for i in range(14):
            d = (start + timedelta(days=i)).isoformat()
            sh = shift_for(c, s, emp["id"], d)
            sh["day"] = d
            out.append(sh)
        return self._ok({"schedule": out})

    def _announcements(self, c, emp, q, body):
        rows = c.execute("SELECT * FROM announcements ORDER BY id DESC LIMIT 50").fetchall()
        return self._ok({"announcements": [dict(r) for r in rows]})

    def _game_result(self, c, emp, q, body):
        game = str(body.get("game") or "")[:20]
        result = str(body.get("result") or "")[:20]
        if game not in ("shaxmat", "sudoku", "krestik", "xotira") or result not in ("win", "loss", "draw", "done"):
            return self._err(400, "notogri")
        c.execute("INSERT INTO game_results(employee_id, game, result, created_at) VALUES(?,?,?,?)",
                  (emp["id"], game, result, now().isoformat(timespec="seconds")))
        return self._ok()

    def _games_top(self, c, emp, q, body):
        return self._ok({"top": games_top(c)})

    def _change_password(self, c, emp, q, body):
        old, new = str(body.get("old") or ""), str(body.get("new") or "")
        if not check_password(old, emp["pw_hash"], emp["pw_salt"]):
            return self._err(403, "eski_parol_xato")
        if len(new) < 4:
            return self._err(400, "parol_qisqa")
        h, salt = hash_password(new)
        c.execute("UPDATE employees SET pw_hash=?, pw_salt=? WHERE id=?", (h, salt, emp["id"]))
        return self._ok()

    # --- rahbar
    def _admin_route(self, method, path, q, body):
        if method == "POST" and path == "/admin/login":
            pw = str(body.get("password") or "")
            if not ADMIN_PASSWORD or not hmac.compare_digest(pw, ADMIN_PASSWORD):
                return self._err(401, "parol_xato")
            token = secrets.token_urlsafe(32)
            with _lock:
                _admin_tokens[token] = now()
            return self._ok({"token": token})
        if not self._is_admin(q):
            return self._err(401, "rahbar_kirishi_kerak")
        with dbc() as c:
            r = (method, path)
            if r == ("GET", "/admin/employees"):
                rows = c.execute("SELECT * FROM employees ORDER BY active DESC, name").fetchall()
                return self._ok({"employees": [employee_public(x) for x in rows]})
            if r == ("POST", "/admin/employees"):
                return self._admin_save_employee(c, body)
            if r == ("POST", "/admin/employees/active"):
                c.execute("UPDATE employees SET active=? WHERE id=?",
                          (1 if body.get("active") else 0, int(body.get("id") or 0)))
                if not body.get("active"):
                    c.execute("DELETE FROM sessions WHERE employee_id=?", (int(body.get("id") or 0),))
                return self._ok()
            if r == ("GET", "/admin/day"):
                return self._admin_day(c, q.get("date") or today_str())
            if r == ("GET", "/admin/report"):
                month = q.get("month") or today_str()[:7]
                if not valid_month(month):
                    return self._err(400, "oy_notogri")
                return self._ok({"month": month, "report": month_report(c, month)})
            if r == ("GET", "/admin/report.csv"):
                return self._admin_csv(c, q.get("month") or today_str()[:7])
            if r == ("GET", "/admin/settings"):
                return self._ok({"settings": get_settings(c)})
            if r == ("POST", "/admin/settings"):
                return self._admin_settings(c, body)
            if r == ("GET", "/admin/shifts"):
                return self._admin_shifts(c, q)
            if r == ("POST", "/admin/shifts"):
                return self._admin_set_shift(c, body)
            if r == ("POST", "/admin/attendance"):
                return self._admin_edit_attendance(c, body)
            if r == ("GET", "/admin/selfie"):
                return self._admin_selfie(c, q)
            if r == ("GET", "/admin/announcements"):
                rows = c.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()
                return self._ok({"announcements": [dict(x) for x in rows]})
            if r == ("POST", "/admin/announcements"):
                text = str(body.get("text") or "").strip()
                if not text:
                    return self._err(400, "matn_bosh")
                c.execute("INSERT INTO announcements(text, created_at) VALUES(?,?)",
                          (text[:2000], now().isoformat(timespec="seconds")))
                return self._ok()
            if r == ("POST", "/admin/announcements/delete"):
                c.execute("DELETE FROM announcements WHERE id=?", (int(body.get("id") or 0),))
                return self._ok()
            if r == ("GET", "/admin/games"):
                return self._ok({"top": games_top(c)})
        return self._err(404, "topilmadi")

    def _admin_save_employee(self, c, body):
        name = str(body.get("name") or "").strip()
        phone = normalize_phone(body.get("phone"))
        position = str(body.get("position") or "").strip()
        pw = str(body.get("password") or "")
        eid = int(body.get("id") or 0)
        if not name or len(phone) < 9:
            return self._err(400, "ism_va_telefon_kerak")
        dup = c.execute("SELECT id FROM employees WHERE phone=? AND id<>?", (phone, eid)).fetchone()
        if dup:
            return self._err(409, "bu_telefon_band")
        if eid:
            if not c.execute("SELECT id FROM employees WHERE id=?", (eid,)).fetchone():
                return self._err(404, "xodim_topilmadi")
            c.execute("UPDATE employees SET name=?, phone=?, position=? WHERE id=?", (name, phone, position, eid))
            if pw:
                if len(pw) < 4:
                    return self._err(400, "parol_qisqa")
                h, salt = hash_password(pw)
                c.execute("UPDATE employees SET pw_hash=?, pw_salt=? WHERE id=?", (h, salt, eid))
                c.execute("DELETE FROM sessions WHERE employee_id=?", (eid,))
        else:
            if len(pw) < 4:
                return self._err(400, "parol_qisqa")
            h, salt = hash_password(pw)
            cur = c.execute("""INSERT INTO employees(name, phone, position, pw_hash, pw_salt, active, created_at)
                               VALUES(?,?,?,?,?,1,?)""",
                            (name, phone, position, h, salt, now().isoformat(timespec="seconds")))
            eid = cur.lastrowid
        row = c.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
        return self._ok({"employee": employee_public(row)})

    def _admin_day(self, c, day):
        if not valid_day(day):
            return self._err(400, "sana_notogri")
        s = get_settings(c)
        out = []
        for e in c.execute("SELECT * FROM employees WHERE active=1 ORDER BY name").fetchall():
            r = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (e["id"], day)).fetchone()
            sh = shift_for(c, s, e["id"], day)
            if r and r["check_in"]:
                status = "kechikdi" if r["late_min"] > 0 else "keldi"
            else:
                status = "dam" if sh["off"] else "kelmadi"
            item = {"employee": employee_public(e), "shift": sh, "status": status,
                    "attendance": attendance_public(r)}
            if r:
                item["in_loc"] = [r["in_lat"], r["in_lng"]] if r["in_lat"] is not None else None
                item["out_loc"] = [r["out_lat"], r["out_lng"]] if r["out_lat"] is not None else None
            out.append(item)
        counts = {}
        for x in out:
            counts[x["status"]] = counts.get(x["status"], 0) + 1
        return self._ok({"date": day, "items": out, "counts": counts})

    def _admin_csv(self, c, month):
        if not valid_month(month):
            return self._err(400, "oy_notogri")
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Xodim", "Telefon", "Lavozim", "Kelgan kunlar", "Kechikkan kunlar",
                    "Jami kechikish (daq)", "Ishlagan (soat)", "Kelmagan kunlar"])
        for r in month_report(c, month):
            e = r["employee"]
            w.writerow([e["name"], e["phone"], e["position"], r["present_days"], r["late_days"],
                        r["late_total_min"], round(r["worked_min"] / 60, 1), r["absent_days"]])
        w.writerow([])
        w.writerow(["Sana", "Xodim", "Kelgan", "Ketgan", "Kechikish (daq)", "Masofa (m)"])
        for row in c.execute("""SELECT a.*, e.name FROM attendance a JOIN employees e ON e.id=a.employee_id
                                WHERE a.day LIKE ? ORDER BY a.day, e.name""", (month + "-%",)):
            w.writerow([row["day"], row["name"], row["check_in"] or "", row["check_out"] or "",
                        row["late_min"], "" if row["in_dist"] is None else row["in_dist"]])
        data = ("﻿" + buf.getvalue()).encode("utf-8")
        return self._send(200, data, "text/csv; charset=utf-8",
                          {"Content-Disposition": f'attachment; filename="davomat-{month}.csv"'})

    def _admin_settings(self, c, body):
        new = {}
        for k in DEFAULT_SETTINGS:
            if k in body:
                v = str(body[k]).strip()
                if k in ("work_start", "work_end") and parse_hm(v) is None:
                    return self._err(400, "vaqt_notogri", {"field": k})
                if k in ("work_lat", "work_lng") and v:
                    try:
                        f = float(v)
                    except ValueError:
                        return self._err(400, "koordinata_notogri", {"field": k})
                    if (k == "work_lat" and not -90 <= f <= 90) or (k == "work_lng" and not -180 <= f <= 180):
                        return self._err(400, "koordinata_notogri", {"field": k})
                if k in ("radius_m", "late_grace_min"):
                    try:
                        if float(v) < 0:
                            raise ValueError
                    except ValueError:
                        return self._err(400, "raqam_notogri", {"field": k})
                if k in ("require_selfie", "require_location"):
                    v = "1" if v in ("1", "true", "True", "on") else "0"
                if k == "work_days":
                    v = ",".join(str(x) for x in sorted({int(p) for p in v.split(",")
                                                         if p.strip().isdigit() and 1 <= int(p) <= 7}))
                new[k] = v
        for k, v in new.items():
            c.execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (k, v))
        return self._ok({"settings": get_settings(c)})

    def _admin_shifts(self, c, q):
        start = q.get("from") or today_str()
        if not valid_day(start):
            return self._err(400, "sana_notogri")
        n = max(1, min(31, int(q.get("days") or 7)))
        s = get_settings(c)
        days = [(date.fromisoformat(start) + timedelta(days=i)).isoformat() for i in range(n)]
        out = []
        for e in c.execute("SELECT * FROM employees WHERE active=1 ORDER BY name").fetchall():
            out.append({"employee": employee_public(e), "days": [dict(shift_for(c, s, e["id"], d), day=d) for d in days]})
        return self._ok({"days": days, "rows": out})

    def _admin_set_shift(self, c, body):
        eid = int(body.get("employee_id") or 0)
        day = str(body.get("day") or "")
        if not valid_day(day) or not c.execute("SELECT id FROM employees WHERE id=?", (eid,)).fetchone():
            return self._err(400, "notogri")
        if body.get("reset"):
            c.execute("DELETE FROM shifts WHERE employee_id=? AND day=?", (eid, day))
            return self._ok()
        start, end = body.get("start") or None, body.get("end") or None
        if (start and parse_hm(start) is None) or (end and parse_hm(end) is None):
            return self._err(400, "vaqt_notogri")
        c.execute("""INSERT INTO shifts(employee_id, day, start, end, off, note) VALUES(?,?,?,?,?,?)
                     ON CONFLICT(employee_id, day) DO UPDATE SET start=excluded.start, end=excluded.end,
                       off=excluded.off, note=excluded.note""",
                  (eid, day, start, end, 1 if body.get("off") else 0, str(body.get("note") or "")[:200]))
        return self._ok()

    def _admin_edit_attendance(self, c, body):
        eid = int(body.get("employee_id") or 0)
        day = str(body.get("day") or "")
        if not valid_day(day) or not c.execute("SELECT id FROM employees WHERE id=?", (eid,)).fetchone():
            return self._err(400, "notogri")
        cin = (body.get("check_in") or "").strip() or None
        cout = (body.get("check_out") or "").strip() or None
        for v in (cin, cout):
            if v and parse_hm(v[:5]) is None:
                return self._err(400, "vaqt_notogri")
        if cin and len(cin) == 5:
            cin += ":00"
        if cout and len(cout) == 5:
            cout += ":00"
        if not cin and not cout:
            c.execute("DELETE FROM attendance WHERE employee_id=? AND day=?", (eid, day))
            return self._ok()
        if cout and not cin:
            return self._err(400, "kelish_vaqti_kerak")
        s = get_settings(c)
        sh = shift_for(c, s, eid, day)
        late = 0
        st, cur = parse_hm(sh["start"]), parse_hm(cin[:5])
        if st is not None and cur is not None and not sh["off"] and cur - st > int(s.get("late_grace_min") or 0):
            late = cur - st
        if body.get("no_late"):
            late = 0
        note = str(body.get("note") or "Rahbar tomonidan tuzatildi")[:200]
        c.execute("""INSERT INTO attendance(employee_id, day, check_in, check_out, late_min, note) VALUES(?,?,?,?,?,?)
                     ON CONFLICT(employee_id, day) DO UPDATE SET check_in=excluded.check_in,
                       check_out=excluded.check_out, late_min=excluded.late_min, note=excluded.note""",
                  (eid, day, cin, cout, late, note))
        return self._ok()

    def _admin_selfie(self, c, q):
        eid = int(q.get("employee_id") or 0)
        day = q.get("day") or ""
        kind = q.get("kind") or "in"
        if not valid_day(day) or kind not in ("in", "out"):
            return self._err(400, "notogri")
        r = c.execute(f"SELECT {kind}_selfie p FROM attendance WHERE employee_id=? AND day=?", (eid, day)).fetchone()
        if not r or not r["p"]:
            return self._err(404, "rasm_yoq")
        full = os.path.realpath(os.path.join(SELFIE_DIR, r["p"]))
        if not full.startswith(os.path.realpath(SELFIE_DIR) + os.sep) or not os.path.isfile(full):
            return self._err(404, "rasm_yoq")
        ctype = {"png": "image/png", "webp": "image/webp"}.get(full.rsplit(".", 1)[-1], "image/jpeg")
        with open(full, "rb") as f:
            return self._send(200, f.read(), ctype)

    def log_message(self, fmt, *args):
        pass


def games_top(c):
    rows = c.execute("""SELECT e.name, g.game,
                          SUM(CASE WHEN g.result IN ('win','done') THEN 1 ELSE 0 END) wins,
                          COUNT(*) played
                        FROM game_results g JOIN employees e ON e.id=g.employee_id
                        GROUP BY g.employee_id, g.game ORDER BY wins DESC, played DESC LIMIT 30""").fetchall()
    return [dict(r) for r in rows]


class Server(http.server.ThreadingHTTPServer):
    # ertalab hamma bir vaqtda kelganda ulanishlar rad etilmasligi uchun navbat kattaroq
    request_queue_size = 128
    daemon_threads = True


def main():
    if not ADMIN_PASSWORD:
        print("OGOHLANTIRISH: DAVOMAT_ADMIN_PASSWORD o'rnatilmagan - rahbar paneliga kirib bo'lmaydi")
    init_db()
    srv = Server(("127.0.0.1", PORT), Handler)
    print(f"Davomat server 127.0.0.1:{PORT} da ishlayapti")
    srv.serve_forever()


if __name__ == "__main__":
    main()
