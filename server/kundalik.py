#!/usr/bin/env python3
"""Onlayn kundalik — boshlang'ich sinf uchun (Baholar, Davomat, Uyga vazifa, E'lonlar).

Toza Gilam CRM'ga va boshqa xizmatlarga TEGMAYDI: butunlay alohida xizmat,
o'z portida, o'z bazasida ishlaydi.

Ishga tushirish:  python3 kundalik.py
Portni/ma'lumotlar joyini o'zgartirish uchun KUNDALIK_PORT / KUNDALIK_DATA muhit o'zgaruvchilaridan foydalaning.
"""
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import socketserver
import sqlite3
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get('KUNDALIK_DATA', '/var/lib/kundalik')
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, 'kundalik.db')
PORT = int(os.environ.get('KUNDALIK_PORT', '8092'))
TZ = timezone(timedelta(hours=5))
LOCK = threading.Lock()

DEFAULT_SUBJECTS = [
    "Ona tili", "Matematika", "O'qish savodxonligi", "Tabiatshunoslik",
    "Tasviriy san'at", "Mehnat ta'limi", "Jismoniy tarbiya", "Musiqa",
]

SESSION_MAX_AGE = 180 * 86400  # 6 oy


def db():
    c = sqlite3.connect(DB_PATH, timeout=20)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        login TEXT UNIQUE NOT NULL,
        pin_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        name TEXT NOT NULL,
        student_id INTEGER,
        active INTEGER NOT NULL DEFAULT 1
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS students(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS subjects(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS grades(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        subject_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        value INTEGER NOT NULL,
        note TEXT,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS attendance(
        student_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        status TEXT NOT NULL,
        PRIMARY KEY(student_id, date)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS homework(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        subject_id INTEGER,
        text TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS announcements(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sessions(
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at INTEGER NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS grades_sd ON grades(student_id, date)')
    c.execute('CREATE INDEX IF NOT EXISTS hw_date ON homework(date)')
    if not c.execute('SELECT 1 FROM subjects LIMIT 1').fetchone():
        for s in DEFAULT_SUBJECTS:
            c.execute('INSERT OR IGNORE INTO subjects(name) VALUES(?)', (s,))
    c.commit()
    return c


def today():
    return datetime.now(TZ).strftime('%Y-%m-%d')


def hash_pin(pin, salt):
    return hashlib.sha256((salt + ':' + pin).encode('utf-8')).hexdigest()


def gen_pin():
    return '%04d' % secrets.randbelow(10000)


def slugify(name):
    t = name.strip().split()
    base = t[0] if t else 'oquvchi'
    repl = {"'": '', "`": '', "o'": 'o', "g'": 'g', "O'": 'O', "G'": 'G'}
    for a, b in repl.items():
        base = base.replace(a, b)
    base = re.sub(r'[^a-zA-Z0-9]', '', base).lower()
    return (base or 'oquvchi')[:7]


def create_teacher_if_missing():
    c = db()
    row = c.execute("SELECT id FROM users WHERE role='teacher' LIMIT 1").fetchone()
    if row:
        c.close()
        return None
    salt = secrets.token_hex(8)
    pin = os.environ.get('KUNDALIK_TEACHER_PIN') or gen_pin() + gen_pin()  # 8 xonali
    c.execute('INSERT INTO users(role, login, pin_hash, salt, name, student_id, active) VALUES(?,?,?,?,?,?,1)',
              ('teacher', 'ustoz', hash_pin(pin, salt), salt, "O'qituvchi", None))
    c.commit()
    c.close()
    return pin


def add_student(full_name):
    c = db()
    try:
        c.execute('BEGIN')
        cur = c.execute('INSERT INTO students(full_name, active, created_at) VALUES(?,1,?)',
                         (full_name, int(time.time())))
        sid = cur.lastrowid
        base = slugify(full_name)
        s_login = base + str(sid)
        p_login = base + 'ota' + str(sid)
        s_salt, p_salt = secrets.token_hex(8), secrets.token_hex(8)
        s_pin, p_pin = gen_pin(), gen_pin()
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, student_id, active) VALUES(?,?,?,?,?,?,1)',
                  ('student', s_login, hash_pin(s_pin, s_salt), s_salt, full_name, sid))
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, student_id, active) VALUES(?,?,?,?,?,?,1)',
                  ('parent', p_login, hash_pin(p_pin, p_salt), p_salt, full_name + ' (ota-ona)', sid))
        c.commit()
        return {'student_id': sid, 'full_name': full_name,
                'student_login': s_login, 'student_pin': s_pin,
                'parent_login': p_login, 'parent_pin': p_pin}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def reset_pin(login):
    c = db()
    row = c.execute('SELECT id, salt FROM users WHERE login=?', (login,)).fetchone()
    if not row:
        c.close()
        return None
    pin = gen_pin()
    c.execute('UPDATE users SET pin_hash=? WHERE id=?', (hash_pin(pin, row['salt']), row['id']))
    c.commit()
    c.close()
    return pin


def cleanup_sessions(c):
    c.execute('DELETE FROM sessions WHERE created_at<?', (int(time.time()) - SESSION_MAX_AGE,))


class H(http.server.BaseHTTPRequestHandler):
    server_version = 'Kundalik/1.0'

    def log_message(self, *a):
        pass

    # ---- javob yordamchilari ----
    def send(self, code, obj=None, ctype='application/json; charset=utf-8', cookie=None, raw=None):
        body = raw if raw is not None else json.dumps(obj if obj is not None else {}, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def body_json(self):
        try:
            ln = int(self.headers.get('Content-Length', 0) or 0)
        except Exception:
            ln = 0
        if ln <= 0 or ln > 2_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(ln).decode('utf-8') or '{}')
        except Exception:
            return {}

    def cookies(self):
        out = {}
        for part in (self.headers.get('Cookie') or '').split(';'):
            if '=' in part:
                k, v = part.strip().split('=', 1)
                out[k] = v
        return out

    def auth(self):
        tok = self.cookies().get('sid')
        if not tok:
            return None
        c = db()
        row = c.execute('''SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token=? AND s.created_at>?''',
                         (tok, int(time.time()) - SESSION_MAX_AGE)).fetchone()
        c.close()
        if not row or not row['active']:
            return None
        return dict(row)

    # ---- marshrutlar ----
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path == '/' or u.path == '/index.html':
                return self.serve_index()
            if u.path == '/api/me':
                return self.api_me()
            if u.path == '/api/students':
                return self.api_students()
            if u.path == '/api/subjects':
                return self.api_subjects()
            if u.path == '/api/grades':
                return self.api_grades_get(q)
            if u.path == '/api/attendance':
                return self.api_attendance_get(q)
            if u.path == '/api/homework':
                return self.api_homework_get(q)
            if u.path == '/api/announcements':
                return self.api_announcements_get(q)
            if u.path == '/api/accounts':
                return self.api_accounts()
            if u.path == '/ping':
                return self.send(200, {'ok': True})
        except Exception as e:
            return self.send(500, {'error': str(e)})
        self.send(404, {'error': 'topilmadi'})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        b = self.body_json()
        try:
            if u.path == '/api/login':
                return self.api_login(b)
            if u.path == '/api/logout':
                return self.api_logout()
            if u.path == '/api/students/add':
                return self.api_student_add(b)
            if u.path == '/api/students/delete':
                return self.api_student_delete(b)
            if u.path == '/api/students/reset_pin':
                return self.api_reset_pin(b)
            if u.path == '/api/subjects/add':
                return self.api_subject_add(b)
            if u.path == '/api/subjects/delete':
                return self.api_subject_delete(b)
            if u.path == '/api/grades/set':
                return self.api_grade_set(b)
            if u.path == '/api/grades/delete':
                return self.api_grade_delete(b)
            if u.path == '/api/attendance/set':
                return self.api_attendance_set(b)
            if u.path == '/api/homework/add':
                return self.api_homework_add(b)
            if u.path == '/api/homework/delete':
                return self.api_homework_delete(b)
            if u.path == '/api/announcements/add':
                return self.api_announcement_add(b)
            if u.path == '/api/announcements/delete':
                return self.api_announcement_delete(b)
        except Exception as e:
            return self.send(500, {'error': str(e)})
        self.send(404, {'error': 'topilmadi'})

    # ---- sahifa ----
    def serve_index(self):
        path = os.path.join(HERE, 'index.html')
        try:
            data = open(path, 'rb').read()
        except Exception:
            return self.send(500, raw=b'index.html topilmadi', ctype='text/plain; charset=utf-8')
        return self.send(200, raw=data, ctype='text/html; charset=utf-8')

    # ---- auth ----
    def api_login(self, b):
        login = str(b.get('login', '')).strip()
        pin = str(b.get('pin', '')).strip()
        if not login or not pin:
            return self.send(400, {'error': "Login va PIN kiriting."})
        c = db()
        row = c.execute('SELECT * FROM users WHERE login=? AND active=1', (login,)).fetchone()
        if not row or not hmac.compare_digest(hash_pin(pin, row['salt']), row['pin_hash']):
            c.close()
            time.sleep(0.4)
            return self.send(401, {'error': "Login yoki PIN noto'g'ri."})
        tok = secrets.token_hex(24)
        cleanup_sessions(c)
        c.execute('INSERT INTO sessions(token, user_id, created_at) VALUES(?,?,?)',
                  (tok, row['id'], int(time.time())))
        c.commit()
        c.close()
        cookie = 'sid=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax' % (tok, SESSION_MAX_AGE)
        return self.send(200, self._me_payload(dict(row)), cookie=cookie)

    def api_logout(self):
        tok = self.cookies().get('sid')
        if tok:
            c = db()
            c.execute('DELETE FROM sessions WHERE token=?', (tok,))
            c.commit()
            c.close()
        return self.send(200, {'ok': True}, cookie='sid=; Path=/; Max-Age=0')

    def _me_payload(self, me):
        return {'role': me['role'], 'name': me['name'], 'login': me['login'], 'student_id': me['student_id']}

    def api_me(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        return self.send(200, self._me_payload(me))

    # ---- o'quvchilar ----
    def api_students(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        rows = c.execute('SELECT id, full_name FROM students WHERE active=1 ORDER BY full_name').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_accounts(self):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        rows = c.execute('''SELECT s.id as student_id, s.full_name,
                             us.login as student_login, up.login as parent_login
                             FROM students s
                             LEFT JOIN users us ON us.student_id=s.id AND us.role='student'
                             LEFT JOIN users up ON up.student_id=s.id AND up.role='parent'
                             WHERE s.active=1 ORDER BY s.full_name''').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_student_add(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        name = str(b.get('full_name', '')).strip()
        if not name:
            return self.send(400, {'error': "Ism-familiya kiriting."})
        with LOCK:
            info = add_student(name)
        return self.send(200, info)

    def api_student_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        sid = b.get('student_id')
        if not sid:
            return self.send(400, {'error': "ID yo'q."})
        c = db()
        c.execute('UPDATE students SET active=0 WHERE id=?', (sid,))
        c.execute("UPDATE users SET active=0 WHERE student_id=?", (sid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_reset_pin(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        login = str(b.get('login', '')).strip()
        pin = reset_pin(login)
        if pin is None:
            return self.send(404, {'error': "Topilmadi."})
        return self.send(200, {'login': login, 'pin': pin})

    # ---- fanlar ----
    def api_subjects(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        rows = c.execute('SELECT id, name FROM subjects ORDER BY name').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_subject_add(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        name = str(b.get('name', '')).strip()
        if not name:
            return self.send(400, {'error': "Fan nomini kiriting."})
        c = db()
        c.execute('INSERT OR IGNORE INTO subjects(name) VALUES(?)', (name,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_subject_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        sid = b.get('id')
        c = db()
        c.execute('DELETE FROM subjects WHERE id=?', (sid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- baholar ----
    def api_grades_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] == 'teacher':
            date = q.get('date')
            if date:
                rows = c.execute('''SELECT g.*, s.full_name, sub.name as subject_name FROM grades g
                                     JOIN students s ON s.id=g.student_id
                                     JOIN subjects sub ON sub.id=g.subject_id
                                     WHERE g.date=? ORDER BY s.full_name''', (date,)).fetchall()
            else:
                sid = q.get('student_id')
                if not sid:
                    c.close()
                    return self.send(400, {'error': "sana yoki student_id kerak"})
                rows = c.execute('''SELECT g.*, sub.name as subject_name FROM grades g
                                     JOIN subjects sub ON sub.id=g.subject_id
                                     WHERE g.student_id=? ORDER BY g.date DESC LIMIT 200''', (sid,)).fetchall()
        else:
            sid = me['student_id']
            rows = c.execute('''SELECT g.*, sub.name as subject_name FROM grades g
                                 JOIN subjects sub ON sub.id=g.subject_id
                                 WHERE g.student_id=? ORDER BY g.date DESC LIMIT 200''', (sid,)).fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_grade_set(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        try:
            sid, subid, date, val = int(b['student_id']), int(b['subject_id']), str(b['date']), int(b['value'])
        except Exception:
            return self.send(400, {'error': "Ma'lumot to'liq emas."})
        if val not in (2, 3, 4, 5):
            return self.send(400, {'error': "Baho 2-5 oralig'ida bo'lishi kerak."})
        note = str(b.get('note') or '')
        c = db()
        c.execute('INSERT INTO grades(student_id, subject_id, date, value, note, created_at) VALUES(?,?,?,?,?,?)',
                   (sid, subid, date, val, note, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_grade_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        c.execute('DELETE FROM grades WHERE id=?', (b.get('id'),))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- davomat ----
    def api_attendance_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] == 'teacher':
            date = q.get('date') or today()
            rows = c.execute('''SELECT s.id as student_id, s.full_name, a.status FROM students s
                                 LEFT JOIN attendance a ON a.student_id=s.id AND a.date=?
                                 WHERE s.active=1 ORDER BY s.full_name''', (date,)).fetchall()
            c.close()
            return self.send(200, {'date': date, 'list': [dict(r) for r in rows]})
        else:
            sid = me['student_id']
            rows = c.execute('SELECT date, status FROM attendance WHERE student_id=? ORDER BY date DESC LIMIT 60',
                              (sid,)).fetchall()
            c.close()
            return self.send(200, {'list': [dict(r) for r in rows]})

    def api_attendance_set(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        date = str(b.get('date') or today())
        entries = b.get('entries') or []
        c = db()
        for e in entries:
            try:
                sid, status = int(e['student_id']), str(e['status'])
            except Exception:
                continue
            if status not in ('keldi', 'kelmadi', 'kech'):
                continue
            c.execute('INSERT INTO attendance(student_id, date, status) VALUES(?,?,?) '
                      'ON CONFLICT(student_id, date) DO UPDATE SET status=excluded.status', (sid, date, status))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- uyga vazifa ----
    def api_homework_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        date = q.get('date')
        if date:
            rows = c.execute('''SELECT h.*, sub.name as subject_name FROM homework h
                                 LEFT JOIN subjects sub ON sub.id=h.subject_id
                                 WHERE h.date=? ORDER BY h.id''', (date,)).fetchall()
        else:
            rows = c.execute('''SELECT h.*, sub.name as subject_name FROM homework h
                                 LEFT JOIN subjects sub ON sub.id=h.subject_id
                                 ORDER BY h.date DESC, h.id DESC LIMIT 60''').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_homework_add(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        date = str(b.get('date') or today())
        text = str(b.get('text') or '').strip()
        if not text:
            return self.send(400, {'error': "Matn kiriting."})
        subid = b.get('subject_id') or None
        c = db()
        c.execute('INSERT INTO homework(date, subject_id, text, created_at) VALUES(?,?,?,?)',
                  (date, subid, text, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_homework_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        c.execute('DELETE FROM homework WHERE id=?', (b.get('id'),))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- e'lonlar ----
    def api_announcements_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        rows = c.execute('SELECT * FROM announcements ORDER BY id DESC LIMIT 50').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_announcement_add(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        text = str(b.get('text') or '').strip()
        if not text:
            return self.send(400, {'error': "Matn kiriting."})
        c = db()
        c.execute('INSERT INTO announcements(date, text, created_at) VALUES(?,?,?)',
                  (today(), text, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_announcement_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        c.execute('DELETE FROM announcements WHERE id=?', (b.get('id'),))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    db().close()
    new_pin = create_teacher_if_missing()
    if new_pin:
        print("Birinchi marta ishga tushdi. O'qituvchi hisobi yaratildi:")
        print("  Login: ustoz")
        print("  PIN:   %s" % new_pin)
        print("Bu ma'lumotni saqlab qo'ying - qayta ko'rsatilmaydi (keyin tiklash mumkin).")
    print('kundalik ishga tushdi, port %d' % PORT, flush=True)
    S(('0.0.0.0', PORT), H).serve_forever()
