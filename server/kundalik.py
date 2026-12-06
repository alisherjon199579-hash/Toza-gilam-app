#!/usr/bin/env python3
"""Onlayn kundalik — bir nechta sinf/o'qituvchi uchun (Baholar, Davomat, Uyga vazifa, E'lonlar).

Rollar:
  admin   - tizim boshqaruvchisi (bitta), o'qituvchilarni qo'shadi/olib tashlaydi
  teacher - o'z sinfidagi o'quvchilar, baholar, davomat, vazifa, e'lonlarni boshqaradi
  student - faqat o'z ma'lumotlarini ko'radi (login+PIN)
  parent  - faqat farzandi ma'lumotlarini ko'radi (faqat login, PIN YO'Q)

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

DEFAULT_APP_NAME = "Onlayn kundalik"

SESSION_MAX_AGE = 180 * 86400  # 6 oy


def db():
    c = sqlite3.connect(DB_PATH, timeout=20)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS classes(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT NOT NULL,
        login TEXT UNIQUE NOT NULL,
        pin_hash TEXT,
        salt TEXT,
        name TEXT NOT NULL,
        class_id INTEGER,
        student_id INTEGER,
        active INTEGER NOT NULL DEFAULT 1
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS students(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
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
        class_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        subject_id INTEGER,
        text TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS announcements(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sessions(
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at INTEGER NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings(
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS grades_sd ON grades(student_id, date)')
    c.execute('CREATE INDEX IF NOT EXISTS hw_class_date ON homework(class_id, date)')
    c.execute('CREATE INDEX IF NOT EXISTS ann_class ON announcements(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS students_class ON students(class_id)')
    if not c.execute('SELECT 1 FROM subjects LIMIT 1').fetchone():
        for s in DEFAULT_SUBJECTS:
            c.execute('INSERT OR IGNORE INTO subjects(name) VALUES(?)', (s,))
    c.commit()
    return c


def today():
    return datetime.now(TZ).strftime('%Y-%m-%d')


def get_setting(c, key, default=None):
    row = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    return row['value'] if row else default


def set_setting(c, key, value):
    c.execute('INSERT INTO settings(key, value) VALUES(?,?) '
              'ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, value))


def hash_pin(pin, salt):
    return hashlib.sha256((salt + ':' + pin).encode('utf-8')).hexdigest()


def gen_pin(n=4):
    return str(secrets.randbelow(10 ** n)).zfill(n)


def slugify(name):
    t = name.strip().split()
    base = t[0] if t else 'user'
    repl = {"'": '', "`": '', "o'": 'o', "g'": 'g', "O'": 'O', "G'": 'G'}
    for a, b in repl.items():
        base = base.replace(a, b)
    base = re.sub(r'[^a-zA-Z0-9]', '', base).lower()
    return (base or 'user')[:7]


def unique_login(c, base):
    login = base
    n = 2
    while c.execute('SELECT 1 FROM users WHERE login=?', (login,)).fetchone():
        login = base + str(n)
        n += 1
    return login


def unique_token(c):
    while True:
        tok = secrets.token_urlsafe(9)
        if not c.execute('SELECT 1 FROM users WHERE login=?', (tok,)).fetchone():
            return tok


def create_admin_if_missing():
    c = db()
    row = c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
    if row:
        c.close()
        return None
    salt = secrets.token_hex(8)
    pin = os.environ.get('KUNDALIK_ADMIN_PIN') or (gen_pin() + gen_pin())  # 8 xonali
    c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
              'VALUES(?,?,?,?,?,?,?,1)',
              ('admin', 'admin', hash_pin(pin, salt), salt, 'Boshqaruvchi', None, None))
    c.commit()
    c.close()
    return pin


def add_teacher(full_name, class_name):
    c = db()
    try:
        c.execute('BEGIN')
        cls = c.execute('SELECT id FROM classes WHERE name=?', (class_name,)).fetchone()
        if cls:
            raise ValueError("Bu nomdagi sinf allaqachon mavjud.")
        cur = c.execute('INSERT INTO classes(name) VALUES(?)', (class_name,))
        class_id = cur.lastrowid
        login = unique_login(c, slugify(full_name))
        salt = secrets.token_hex(8)
        pin = gen_pin()
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('teacher', login, hash_pin(pin, salt), salt, full_name, class_id, None))
        c.commit()
        return {'login': login, 'pin': pin, 'class_id': class_id, 'class_name': class_name, 'full_name': full_name}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def add_student(class_id, full_name):
    c = db()
    try:
        c.execute('BEGIN')
        cur = c.execute('INSERT INTO students(class_id, full_name, active, created_at) VALUES(?,?,1,?)',
                         (class_id, full_name, int(time.time())))
        sid = cur.lastrowid
        base = slugify(full_name)
        s_login = unique_login(c, base)
        p_token = unique_token(c)
        s_salt = secrets.token_hex(8)
        s_pin = gen_pin()
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('student', s_login, hash_pin(s_pin, s_salt), s_salt, full_name, None, sid))
        # ota-ona: parol/login YO'Q - shaxsiy havola (token) orqali to'g'ridan-to'g'ri kiradi
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('parent', p_token, None, None, full_name + ' (ota-ona)', None, sid))
        c.commit()
        return {'student_id': sid, 'full_name': full_name,
                'student_login': s_login, 'student_pin': s_pin,
                'parent_login': p_token}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def reset_pin(login):
    c = db()
    row = c.execute('SELECT id, role, salt FROM users WHERE login=?', (login,)).fetchone()
    if not row:
        c.close()
        return None
    if row['role'] == 'parent':
        c.close()
        raise ValueError("Ota-onada PIN yo'q.")
    salt = row['salt'] or secrets.token_hex(8)
    pin = gen_pin(8 if row['role'] == 'admin' else 4)
    c.execute('UPDATE users SET pin_hash=?, salt=? WHERE id=?', (hash_pin(pin, salt), salt, row['id']))
    c.commit()
    c.close()
    return pin


def regen_parent_link(student_id):
    c = db()
    row = c.execute("SELECT id FROM users WHERE student_id=? AND role='parent'", (student_id,)).fetchone()
    if not row:
        c.close()
        return None
    new_token = unique_token(c)
    c.execute('UPDATE users SET login=? WHERE id=?', (new_token, row['id']))
    c.commit()
    c.close()
    return new_token


def cleanup_sessions(c):
    c.execute('DELETE FROM sessions WHERE created_at<?', (int(time.time()) - SESSION_MAX_AGE,))


def student_class_id(c, student_id):
    row = c.execute('SELECT class_id FROM students WHERE id=?', (student_id,)).fetchone()
    return row['class_id'] if row else None


class H(http.server.BaseHTTPRequestHandler):
    server_version = 'Kundalik/2.0'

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

    def my_class_id(self, me, c):
        if me['role'] == 'teacher':
            return me['class_id']
        if me['role'] in ('student', 'parent'):
            return student_class_id(c, me['student_id'])
        return None

    # ---- marshrutlar ----
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path.startswith('/p/'):
                return self.parent_link_login(urllib.parse.unquote(u.path[len('/p/'):]))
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
            if u.path == '/api/teachers':
                return self.api_teachers()
            if u.path == '/api/app_info':
                return self.api_app_info()
            if u.path == '/ping':
                return self.send(200, {'ok': True})
        except Exception as e:
            return self.send(500, {'error': str(e)})
        self.send(404, {'error': 'topilmadi'})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        b = self.body_json()
        try:
            if u.path == '/api/login_lookup':
                return self.api_login_lookup(b)
            if u.path == '/api/login':
                return self.api_login(b)
            if u.path == '/api/logout':
                return self.api_logout()
            if u.path == '/api/teachers/add':
                return self.api_teacher_add(b)
            if u.path == '/api/teachers/delete':
                return self.api_teacher_delete(b)
            if u.path == '/api/teachers/rename':
                return self.api_teacher_rename(b)
            if u.path == '/api/classes/rename':
                return self.api_class_rename(b)
            if u.path == '/api/students/add':
                return self.api_student_add(b)
            if u.path == '/api/students/delete':
                return self.api_student_delete(b)
            if u.path == '/api/students/reset_pin':
                return self.api_reset_pin(b)
            if u.path == '/api/students/regen_parent_link':
                return self.api_regen_parent_link(b)
            if u.path == '/api/subjects/add':
                return self.api_subject_add(b)
            if u.path == '/api/subjects/rename':
                return self.api_subject_rename(b)
            if u.path == '/api/subjects/delete':
                return self.api_subject_delete(b)
            if u.path == '/api/settings/set':
                return self.api_settings_set(b)
            if u.path == '/api/me/change_pin':
                return self.api_change_pin(b)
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
        except ValueError as e:
            return self.send(400, {'error': str(e)})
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
    def parent_link_login(self, token):
        c = db()
        row = c.execute("SELECT id FROM users WHERE login=? AND role='parent' AND active=1", (token,)).fetchone()
        if not row:
            c.close()
            self.send_response(302)
            self.send_header('Location', '/?havola_xato=1')
            self.end_headers()
            return
        tok = secrets.token_hex(24)
        cleanup_sessions(c)
        c.execute('INSERT INTO sessions(token, user_id, created_at) VALUES(?,?,?)',
                  (tok, row['id'], int(time.time())))
        c.commit()
        c.close()
        cookie = 'sid=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax' % (tok, SESSION_MAX_AGE)
        self.send_response(302)
        self.send_header('Location', '/')
        self.send_header('Set-Cookie', cookie)
        self.end_headers()

    def api_login_lookup(self, b):
        login = str(b.get('login', '')).strip()
        if not login:
            return self.send(400, {'error': "Login kiriting."})
        c = db()
        row = c.execute('SELECT role, pin_hash FROM users WHERE login=? AND active=1', (login,)).fetchone()
        c.close()
        if not row:
            return self.send(404, {'error': "Bunday login topilmadi."})
        return self.send(200, {'needs_pin': row['pin_hash'] is not None})

    def api_login(self, b):
        login = str(b.get('login', '')).strip()
        pin = str(b.get('pin', '')).strip()
        if not login:
            return self.send(400, {'error': "Login kiriting."})
        c = db()
        row = c.execute('SELECT * FROM users WHERE login=? AND active=1', (login,)).fetchone()
        if not row:
            c.close()
            time.sleep(0.3)
            return self.send(401, {'error': "Login topilmadi."})
        if row['pin_hash'] is not None:
            if not pin or not hmac.compare_digest(hash_pin(pin, row['salt']), row['pin_hash']):
                c.close()
                time.sleep(0.3)
                return self.send(401, {'error': "PIN noto'g'ri."})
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

    # ---- o'qituvchilar (admin) ----
    def api_teachers(self):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        rows = c.execute('''SELECT u.id, u.name, u.login, u.class_id, cl.name as class_name
                             FROM users u JOIN classes cl ON cl.id=u.class_id
                             WHERE u.role='teacher' AND u.active=1 ORDER BY u.name''').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_teacher_add(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        name = str(b.get('full_name', '')).strip()
        class_name = str(b.get('class_name', '')).strip()
        if not name or not class_name:
            return self.send(400, {'error': "Ism-familiya va sinf nomini kiriting."})
        with LOCK:
            info = add_teacher(name, class_name)
        return self.send(200, info)

    def api_teacher_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        uid = b.get('user_id')
        c = db()
        c.execute("UPDATE users SET active=0 WHERE id=? AND role='teacher'", (uid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_teacher_rename(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        name = str(b.get('full_name', '')).strip()
        if not name:
            return self.send(400, {'error': "Ism-familiya kiriting."})
        c = db()
        c.execute("UPDATE users SET name=? WHERE id=? AND role='teacher'", (name, b.get('user_id')))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_class_rename(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        name = str(b.get('name', '')).strip()
        if not name:
            return self.send(400, {'error': "Sinf nomini kiriting."})
        c = db()
        dup = c.execute('SELECT 1 FROM classes WHERE name=? AND id!=?', (name, b.get('class_id'))).fetchone()
        if dup:
            c.close()
            return self.send(400, {'error': "Bu nomdagi sinf allaqachon mavjud."})
        c.execute('UPDATE classes SET name=? WHERE id=?', (name, b.get('class_id')))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- umumiy sozlamalar ----
    def api_app_info(self):
        c = db()
        name = get_setting(c, 'app_name', DEFAULT_APP_NAME)
        c.close()
        return self.send(200, {'app_name': name})

    def api_settings_set(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        if 'app_name' in b:
            name = str(b.get('app_name') or '').strip() or DEFAULT_APP_NAME
            set_setting(c, 'app_name', name)
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_change_pin(self, b):
        me = self.auth()
        if not me or me['role'] not in ('admin', 'teacher'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        new_pin = str(b.get('new_pin', '')).strip()
        if not new_pin.isdigit() or not (4 <= len(new_pin) <= 8):
            return self.send(400, {'error': "PIN 4-8 ta raqamdan iborat bo'lishi kerak."})
        c = db()
        row = c.execute('SELECT salt FROM users WHERE id=?', (me['id'],)).fetchone()
        salt = row['salt'] or secrets.token_hex(8)
        c.execute('UPDATE users SET pin_hash=?, salt=? WHERE id=?', (hash_pin(new_pin, salt), salt, me['id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- o'quvchilar (teacher o'z sinfida) ----
    def api_students(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT id, full_name FROM students WHERE active=1 AND class_id=? ORDER BY full_name',
                          (class_id,)).fetchall()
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
                             WHERE s.active=1 AND s.class_id=? ORDER BY s.full_name''', (me['class_id'],)).fetchall()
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
            info = add_student(me['class_id'], name)
        return self.send(200, info)

    def api_student_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        sid = b.get('student_id')
        if not sid:
            return self.send(400, {'error': "ID yo'q."})
        c = db()
        row = c.execute('SELECT class_id FROM students WHERE id=?', (sid,)).fetchone()
        if not row or row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Bu o'quvchi sizning sinfingizda emas."})
        c.execute('UPDATE students SET active=0 WHERE id=?', (sid,))
        c.execute("UPDATE users SET active=0 WHERE student_id=?", (sid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_reset_pin(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        login = str(b.get('login', '')).strip()
        c = db()
        row = c.execute('SELECT role, class_id, student_id FROM users WHERE login=?', (login,)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        if me['role'] == 'teacher':
            ok = (row['role'] == 'student' and student_class_id(c, row['student_id']) == me['class_id'])
            if not ok:
                c.close()
                return self.send(403, {'error': "Bu hisob sizning sinfingizda emas."})
        c.close()
        try:
            pin = reset_pin(login)
        except ValueError as e:
            return self.send(400, {'error': str(e)})
        if pin is None:
            return self.send(404, {'error': "Topilmadi."})
        return self.send(200, {'login': login, 'pin': pin})

    def api_regen_parent_link(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        sid = b.get('student_id')
        c = db()
        row = c.execute('SELECT class_id FROM students WHERE id=?', (sid,)).fetchone()
        if not row or row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Bu o'quvchi sizning sinfingizda emas."})
        c.close()
        token = regen_parent_link(sid)
        if token is None:
            return self.send(404, {'error': "Topilmadi."})
        return self.send(200, {'parent_login': token})

    # ---- fanlar (umumiy) ----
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
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        name = str(b.get('name', '')).strip()
        if not name:
            return self.send(400, {'error': "Fan nomini kiriting."})
        c = db()
        c.execute('INSERT OR IGNORE INTO subjects(name) VALUES(?)', (name,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_subject_rename(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        name = str(b.get('name', '')).strip()
        if not name:
            return self.send(400, {'error': "Fan nomini kiriting."})
        c = db()
        c.execute('UPDATE subjects SET name=? WHERE id=?', (name, b.get('id')))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_subject_delete(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        c.execute('DELETE FROM subjects WHERE id=?', (b.get('id'),))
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
                                     WHERE g.date=? AND s.class_id=? ORDER BY s.full_name''',
                                  (date, me['class_id'])).fetchall()
            else:
                sid = q.get('student_id')
                if not sid:
                    c.close()
                    return self.send(400, {'error': "sana yoki student_id kerak"})
                row = c.execute('SELECT class_id FROM students WHERE id=?', (sid,)).fetchone()
                if not row or row['class_id'] != me['class_id']:
                    c.close()
                    return self.send(403, {'error': "Bu o'quvchi sizning sinfingizda emas."})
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
        c = db()
        row = c.execute('SELECT class_id FROM students WHERE id=?', (sid,)).fetchone()
        if not row or row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Bu o'quvchi sizning sinfingizda emas."})
        note = str(b.get('note') or '')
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
        row = c.execute('''SELECT s.class_id FROM grades g JOIN students s ON s.id=g.student_id
                            WHERE g.id=?''', (b.get('id'),)).fetchone()
        if row and row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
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
                                 WHERE s.active=1 AND s.class_id=? ORDER BY s.full_name''',
                              (date, me['class_id'])).fetchall()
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
        class_students = set(r['id'] for r in c.execute(
            'SELECT id FROM students WHERE class_id=?', (me['class_id'],)).fetchall())
        for e in entries:
            try:
                sid, status = int(e['student_id']), str(e['status'])
            except Exception:
                continue
            if status not in ('keldi', 'kelmadi', 'kech') or sid not in class_students:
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
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        date = q.get('date')
        if date:
            rows = c.execute('''SELECT h.*, sub.name as subject_name FROM homework h
                                 LEFT JOIN subjects sub ON sub.id=h.subject_id
                                 WHERE h.date=? AND h.class_id=? ORDER BY h.id''', (date, class_id)).fetchall()
        else:
            rows = c.execute('''SELECT h.*, sub.name as subject_name FROM homework h
                                 LEFT JOIN subjects sub ON sub.id=h.subject_id
                                 WHERE h.class_id=? ORDER BY h.date DESC, h.id DESC LIMIT 60''', (class_id,)).fetchall()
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
        c.execute('INSERT INTO homework(class_id, date, subject_id, text, created_at) VALUES(?,?,?,?,?)',
                  (me['class_id'], date, subid, text, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_homework_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        c.execute('DELETE FROM homework WHERE id=? AND class_id=?', (b.get('id'), me['class_id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- e'lonlar ----
    def api_announcements_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT * FROM announcements WHERE class_id=? ORDER BY id DESC LIMIT 50',
                          (class_id,)).fetchall()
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
        c.execute('INSERT INTO announcements(class_id, date, text, created_at) VALUES(?,?,?,?)',
                  (me['class_id'], today(), text, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_announcement_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        c = db()
        c.execute('DELETE FROM announcements WHERE id=? AND class_id=?', (b.get('id'), me['class_id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    db().close()
    new_pin = create_admin_if_missing()
    if new_pin:
        print("Birinchi marta ishga tushdi. Boshqaruvchi hisobi yaratildi:")
        print("  Login: admin")
        print("  PIN:   %s" % new_pin)
        print("Bu ma'lumotni saqlab qo'ying - qayta ko'rsatilmaydi (keyin tiklash mumkin).")
    print('kundalik ishga tushdi, port %d' % PORT, flush=True)
    S(('0.0.0.0', PORT), H).serve_forever()
