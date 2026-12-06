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
import base64
import csv
import hashlib
import hmac
import http.server
import io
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
LIBRARY_DIR = os.path.join(DATA_DIR, 'library')
os.makedirs(LIBRARY_DIR, exist_ok=True)
VIDEO_DIR = os.path.join(DATA_DIR, 'videos')
os.makedirs(VIDEO_DIR, exist_ok=True)
RECEIPT_DIR = os.path.join(DATA_DIR, 'receipts')
os.makedirs(RECEIPT_DIR, exist_ok=True)

ALLOWED_WHEN_BLOCKED_GET = {'/', '/index.html', '/api/me', '/api/payment_status', '/api/app_info'}
ALLOWED_WHEN_BLOCKED_POST = {'/api/login', '/api/login_lookup', '/api/logout', '/api/payment/submit'}
PORT = int(os.environ.get('KUNDALIK_PORT', '8092'))
TZ = timezone(timedelta(hours=5))
LOCK = threading.Lock()
WEEKDAY_NAMES = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]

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
    c.execute('''CREATE TABLE IF NOT EXISTS schedule(
        class_id INTEGER NOT NULL,
        weekday INTEGER NOT NULL,
        period_order INTEGER NOT NULL,
        subject_id INTEGER,
        PRIMARY KEY(class_id, weekday, period_order)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS exams(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        created_at INTEGER,
        active INTEGER NOT NULL DEFAULT 1
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS exam_questions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        q_order INTEGER NOT NULL,
        text TEXT NOT NULL,
        options TEXT NOT NULL,
        correct_index INTEGER NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS exam_submissions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        answers TEXT NOT NULL,
        score INTEGER NOT NULL,
        total INTEGER NOT NULL,
        submitted_at INTEGER,
        UNIQUE(exam_id, student_id)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS library_files(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        filename TEXT NOT NULL,
        stored_name TEXT NOT NULL,
        size INTEGER,
        uploaded_by TEXT,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS videos(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        kind TEXT NOT NULL,
        url TEXT,
        filename TEXT,
        stored_name TEXT,
        size INTEGER,
        uploaded_by TEXT,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_id INTEGER NOT NULL,
        sender_name TEXT NOT NULL,
        sender_role TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        status TEXT NOT NULL,
        due_date_snapshot TEXT NOT NULL,
        receipt_stored_name TEXT,
        receipt_filename TEXT,
        submitted_at INTEGER,
        approved_at INTEGER,
        approved_by TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS logins(
        user_id INTEGER PRIMARY KEY,
        last_login_at INTEGER
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS grades_sd ON grades(student_id, date)')
    c.execute('CREATE INDEX IF NOT EXISTS hw_class_date ON homework(class_id, date)')
    c.execute('CREATE INDEX IF NOT EXISTS ann_class ON announcements(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS students_class ON students(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS schedule_class ON schedule(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS examq_exam ON exam_questions(exam_id)')
    c.execute('CREATE INDEX IF NOT EXISTS examsub_exam ON exam_submissions(exam_id)')
    c.execute('CREATE INDEX IF NOT EXISTS library_class ON library_files(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS videos_class ON videos(class_id)')
    c.execute('CREATE INDEX IF NOT EXISTS messages_class ON messages(class_id, id)')
    c.execute('CREATE INDEX IF NOT EXISTS payments_student ON payments(student_id, due_date_snapshot)')
    if not c.execute('SELECT 1 FROM subjects LIMIT 1').fetchone():
        for s in DEFAULT_SUBJECTS:
            c.execute('INSERT OR IGNORE INTO subjects(name) VALUES(?)', (s,))
    c.commit()
    return c


def today():
    return datetime.now(TZ).strftime('%Y-%m-%d')


def today_weekday():
    return datetime.now(TZ).weekday()


def get_setting(c, key, default=None):
    row = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    return row['value'] if row else default


def set_setting(c, key, value):
    c.execute('INSERT INTO settings(key, value) VALUES(?,?) '
              'ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, value))


def get_due_date(c, class_id):
    return get_setting(c, 'due_date:%d' % class_id)


def set_due_date(c, class_id, date_str):
    set_setting(c, 'due_date:%d' % class_id, date_str)


def payment_status_for(c, student_id, class_id):
    due = get_due_date(c, class_id)
    if not due:
        return {'due_date': None, 'blocked': False, 'status': 'none'}
    row = c.execute('SELECT * FROM payments WHERE student_id=? AND due_date_snapshot=? '
                     'ORDER BY id DESC LIMIT 1', (student_id, due)).fetchone()
    status = row['status'] if row else 'none'
    blocked = (today() > due) and status != 'tasdiqlangan'
    return {'due_date': due, 'blocked': blocked, 'status': status}


def touch_login(c, user_id):
    c.execute('INSERT INTO logins(user_id, last_login_at) VALUES(?,?) '
              'ON CONFLICT(user_id) DO UPDATE SET last_login_at=excluded.last_login_at',
              (user_id, int(time.time())))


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


def _pdf_esc(s):
    return str(s).replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)')


def build_simple_pdf(title, col_headers, rows, col_widths=None):
    """Stdlib-only (hech qanday tashqi kutubxonasiz) oddiy PDF hosil qilish:
    sarlavha + monospace jadval, A4, kerak bo'lsa bir nechta sahifaga bo'linadi."""
    page_w, page_h = 595, 842
    margin_x, top_y, bottom_y = 40, 800, 40
    line_h = 14
    title_size = 14
    body_size = 9

    if col_widths is None:
        col_widths = [max(8, len(str(h)) + 2) for h in col_headers]

    def fmt_row(cells):
        parts = []
        for i, cell in enumerate(cells):
            w = col_widths[i] if i < len(col_widths) else 12
            parts.append(str(cell)[:w].ljust(w))
        return ' '.join(parts)

    header_line = fmt_row(col_headers)
    sep_line = '-' * len(header_line)
    all_lines = [header_line, sep_line] + [fmt_row(r) for r in rows]

    lines_per_first_page = (top_y - 60 - bottom_y) // line_h
    lines_per_page = (top_y - bottom_y) // line_h

    pages_lines = []
    idx = 0
    first = True
    while idx < len(all_lines) or not pages_lines:
        cap = lines_per_first_page if first else lines_per_page
        chunk = all_lines[idx:idx + cap]
        pages_lines.append((chunk, first))
        idx += cap
        first = False
        if idx >= len(all_lines):
            break

    objects = []

    def add_obj(content_bytes):
        objects.append(content_bytes)
        return len(objects)

    content_obj_nums = []
    for chunk, is_first in pages_lines:
        stream_parts = []
        y = top_y
        if is_first:
            stream_parts.append('BT /FB %d Tf %d %d Td (%s) Tj ET' % (title_size, margin_x, y, _pdf_esc(title)))
            y -= title_size + 10
        for ln in chunk:
            stream_parts.append('BT /FC %d Tf %d %d Td (%s) Tj ET' % (body_size, margin_x, y, _pdf_esc(ln)))
            y -= line_h
        stream = '\n'.join(stream_parts).encode('latin-1', errors='replace')
        content_bytes = b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream'
        content_obj_nums.append(add_obj(content_bytes))

    font_courier_num = add_obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>')
    font_helv_bold_num = add_obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')

    page_obj_nums = []
    for _ in content_obj_nums:
        page_obj_nums.append(add_obj(b'PLACEHOLDER_PAGE'))

    pages_root_num = add_obj(b'PLACEHOLDER_PAGES')
    kids = b' '.join(b'%d 0 R' % n for n in page_obj_nums)
    objects[pages_root_num - 1] = b'<< /Type /Pages /Kids [ ' + kids + b' ] /Count %d >>' % len(page_obj_nums)
    for pn, cn in zip(page_obj_nums, content_obj_nums):
        objects[pn - 1] = (
            b'<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] '
            b'/Resources << /Font << /FC %d 0 R /FB %d 0 R >> >> /Contents %d 0 R >>'
        ) % (pages_root_num, page_w, page_h, font_courier_num, font_helv_bold_num, cn)

    catalog_num = add_obj(b'<< /Type /Catalog /Pages %d 0 R >>' % pages_root_num)

    out = bytearray()
    out += b'%PDF-1.4\n'
    offsets = [0] * (len(objects) + 1)
    for i, obj in enumerate(objects, start=1):
        offsets[i] = len(out)
        out += b'%d 0 obj\n' % i
        out += obj
        out += b'\nendobj\n'
    xref_start = len(out)
    out += b'xref\n0 %d\n' % (len(objects) + 1)
    out += b'0000000000 65535 f \n'
    for i in range(1, len(objects) + 1):
        out += b'%010d 00000 n \n' % offsets[i]
    out += b'trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF' % (
        len(objects) + 1, catalog_num, xref_start)
    return bytes(out)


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
        if ln <= 0 or ln > 20_000_000:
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

    def _blocked_check(self):
        me = self.auth()
        if not me or me['role'] != 'parent':
            return None
        c = db()
        cid = self.my_class_id(me, c)
        if not cid:
            c.close()
            return None
        st = payment_status_for(c, me['student_id'], cid)
        c.close()
        if st['blocked']:
            return {'error': "To'lov qilinmagan. Iltimos, to'lovni amalga oshiring.", 'blocked': True}
        return None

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
            if u.path not in ALLOWED_WHEN_BLOCKED_GET:
                blocked = self._blocked_check()
                if blocked:
                    return self.send(403, blocked)
            if u.path == '/api/me':
                return self.api_me()
            if u.path == '/api/payment_status':
                return self.api_payment_status()
            if u.path == '/api/payments':
                return self.api_payments_list(q)
            if u.path == '/api/payments/pending':
                return self.api_payments_pending()
            if u.path == '/api/receipts/download':
                return self.api_receipt_download(q)
            if u.path == '/api/class/due_date':
                return self.api_due_date_get(q)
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
            if u.path == '/api/schedule':
                return self.api_schedule_get(q)
            if u.path == '/api/diary_today':
                return self.api_diary_today()
            if u.path == '/api/exams':
                return self.api_exams_list()
            if u.path == '/api/exam':
                return self.api_exam_get(q)
            if u.path == '/api/exam_results':
                return self.api_exam_results(q)
            if u.path == '/api/library':
                return self.api_library_list()
            if u.path == '/api/library/download':
                return self.api_library_download(q)
            if u.path == '/api/home':
                return self.api_home()
            if u.path == '/api/videos':
                return self.api_videos_list()
            if u.path == '/api/videos/download':
                return self.api_video_download(q)
            if u.path == '/api/chat':
                return self.api_chat_get(q)
            if u.path == '/api/rating':
                return self.api_rating(q)
            if u.path == '/api/report/csv':
                return self.api_report_csv(q)
            if u.path == '/api/report/pdf':
                return self.api_report_pdf(q)
            if u.path == '/ping':
                return self.send(200, {'ok': True})
        except Exception as e:
            return self.send(500, {'error': str(e)})
        self.send(404, {'error': 'topilmadi'})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        b = self.body_json()
        try:
            if u.path not in ALLOWED_WHEN_BLOCKED_POST:
                blocked = self._blocked_check()
                if blocked:
                    return self.send(403, blocked)
            if u.path == '/api/login_lookup':
                return self.api_login_lookup(b)
            if u.path == '/api/login':
                return self.api_login(b)
            if u.path == '/api/logout':
                return self.api_logout()
            if u.path == '/api/payment/submit':
                return self.api_payment_submit(b)
            if u.path == '/api/payments/approve':
                return self.api_payment_approve(b)
            if u.path == '/api/payments/reject':
                return self.api_payment_reject(b)
            if u.path == '/api/class/due_date/set':
                return self.api_due_date_set(b)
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
            if u.path == '/api/schedule/set':
                return self.api_schedule_set(b)
            if u.path == '/api/exams/create':
                return self.api_exam_create(b)
            if u.path == '/api/exams/delete':
                return self.api_exam_delete(b)
            if u.path == '/api/exams/submit':
                return self.api_exam_submit(b)
            if u.path == '/api/library/upload':
                return self.api_library_upload(b)
            if u.path == '/api/library/delete':
                return self.api_library_delete(b)
            if u.path == '/api/videos/add':
                return self.api_video_add(b)
            if u.path == '/api/videos/delete':
                return self.api_video_delete(b)
            if u.path == '/api/chat/send':
                return self.api_chat_send(b)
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
        touch_login(c, row['id'])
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
        touch_login(c, row['id'])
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
        out = {'role': me['role'], 'name': me['name'], 'login': me['login'], 'student_id': me['student_id']}
        if me['role'] in ('student', 'parent') and me['student_id']:
            c = db()
            srow = c.execute('SELECT full_name FROM students WHERE id=?', (me['student_id'],)).fetchone()
            c.close()
            out['student_full_name'] = srow['full_name'] if srow else None
        return out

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

    # ---- dars jadvali ----
    def api_schedule_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] == 'admin':
            class_id = q.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
        else:
            class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('''SELECT sc.weekday, sc.period_order, sc.subject_id, sub.name as subject_name
                             FROM schedule sc LEFT JOIN subjects sub ON sub.id=sc.subject_id
                             WHERE sc.class_id=? ORDER BY sc.weekday, sc.period_order''', (class_id,)).fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_schedule_set(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'admin':
            class_id = b.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
            if not c.execute('SELECT 1 FROM classes WHERE id=?', (class_id,)).fetchone():
                c.close()
                return self.send(404, {'error': "Sinf topilmadi."})
        else:
            class_id = me['class_id']
        entries = b.get('entries') or []
        c.execute('DELETE FROM schedule WHERE class_id=?', (class_id,))
        for e in entries:
            try:
                wd = int(e['weekday'])
                po = int(e['period_order'])
            except Exception:
                continue
            if not (0 <= wd <= 6) or po < 1:
                continue
            subid = e.get('subject_id')
            subid = int(subid) if subid else None
            if subid is None:
                continue
            c.execute('INSERT INTO schedule(class_id, weekday, period_order, subject_id) VALUES(?,?,?,?)',
                      (class_id, wd, po, subid))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- mening kundaligim (bugungi kun) ----
    def api_diary_today(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        d = today()
        wd = today_weekday()
        lessons = []
        hw = []
        if class_id:
            rows = c.execute('''SELECT sc.period_order, sub.name as subject_name FROM schedule sc
                                 LEFT JOIN subjects sub ON sub.id=sc.subject_id
                                 WHERE sc.class_id=? AND sc.weekday=? ORDER BY sc.period_order''',
                              (class_id, wd)).fetchall()
            lessons = [dict(r) for r in rows]
            rows = c.execute('''SELECT h.*, sub.name as subject_name FROM homework h
                                 LEFT JOIN subjects sub ON sub.id=h.subject_id
                                 WHERE h.date=? AND h.class_id=? ORDER BY h.id''', (d, class_id)).fetchall()
            hw = [dict(r) for r in rows]
        grades = []
        if me['role'] in ('student', 'parent'):
            rows = c.execute('''SELECT g.*, sub.name as subject_name FROM grades g
                                 JOIN subjects sub ON sub.id=g.subject_id
                                 WHERE g.student_id=? AND g.date=? ORDER BY g.id''',
                              (me['student_id'], d)).fetchall()
            grades = [dict(r) for r in rows]
        elif me['role'] == 'teacher' and class_id:
            rows = c.execute('''SELECT g.*, s.full_name, sub.name as subject_name FROM grades g
                                 JOIN students s ON s.id=g.student_id
                                 JOIN subjects sub ON sub.id=g.subject_id
                                 WHERE s.class_id=? AND g.date=? ORDER BY g.id''', (class_id, d)).fetchall()
            grades = [dict(r) for r in rows]
        c.close()
        return self.send(200, {'date': d, 'weekday': wd, 'weekday_name': WEEKDAY_NAMES[wd],
                                'lessons': lessons, 'homework': hw, 'grades': grades})

    # ---- imtihonlar ----
    def api_exams_list(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT * FROM exams WHERE class_id=? AND active=1 ORDER BY id DESC', (class_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d['question_count'] = c.execute('SELECT COUNT(*) n FROM exam_questions WHERE exam_id=?',
                                              (r['id'],)).fetchone()['n']
            if me['role'] == 'teacher':
                d['submission_count'] = c.execute('SELECT COUNT(*) n FROM exam_submissions WHERE exam_id=?',
                                                    (r['id'],)).fetchone()['n']
            else:
                sub = c.execute('SELECT score, total FROM exam_submissions WHERE exam_id=? AND student_id=?',
                                 (r['id'], me['student_id'])).fetchone()
                d['taken'] = bool(sub)
                if sub:
                    d['score'] = sub['score']
                    d['total'] = sub['total']
            out.append(d)
        c.close()
        return self.send(200, {'list': out})

    def api_exam_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        eid = q.get('id')
        if not eid:
            return self.send(400, {'error': "id kerak."})
        c = db()
        exam = c.execute('SELECT * FROM exams WHERE id=?', (eid,)).fetchone()
        if not exam:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        class_id = self.my_class_id(me, c)
        if exam['class_id'] != class_id:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        qs = c.execute('SELECT * FROM exam_questions WHERE exam_id=? ORDER BY q_order', (eid,)).fetchall()
        already = None
        if me['role'] in ('student', 'parent'):
            already = c.execute('SELECT * FROM exam_submissions WHERE exam_id=? AND student_id=?',
                                 (eid, me['student_id'])).fetchone()
        c.close()
        show_answers = (me['role'] == 'teacher') or bool(already)
        questions = []
        for r in qs:
            qd = {'id': r['id'], 'text': r['text'], 'options': json.loads(r['options'])}
            if show_answers:
                qd['correct_index'] = r['correct_index']
            questions.append(qd)
        result = {'id': exam['id'], 'title': exam['title'], 'questions': questions}
        if already:
            result['my_submission'] = {'answers': json.loads(already['answers']),
                                        'score': already['score'], 'total': already['total']}
        return self.send(200, result)

    def api_exam_create(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        title = str(b.get('title') or '').strip()
        questions = b.get('questions') or []
        if not title:
            return self.send(400, {'error': "Imtihon nomini kiriting."})
        if not questions:
            return self.send(400, {'error': "Kamida bitta savol kerak."})
        clean_qs = []
        for qq in questions:
            text = str(qq.get('text') or '').strip()
            opts = [str(o).strip() for o in (qq.get('options') or []) if str(o).strip()]
            try:
                ci = int(qq.get('correct_index'))
            except Exception:
                ci = -1
            if not text or len(opts) < 2 or not (0 <= ci < len(opts)):
                return self.send(400, {'error': "Savollarni to'liq to'ldiring (kamida 2 variant, to'g'ri javob belgilangan)."})
            clean_qs.append((text, opts, ci))
        c = db()
        c.execute('INSERT INTO exams(class_id, title, created_at, active) VALUES(?,?,?,1)',
                  (me['class_id'], title, int(time.time())))
        eid = c.execute('SELECT last_insert_rowid() id').fetchone()['id']
        for i, (text, opts, ci) in enumerate(clean_qs, 1):
            c.execute('INSERT INTO exam_questions(exam_id, q_order, text, options, correct_index) VALUES(?,?,?,?,?)',
                      (eid, i, text, json.dumps(opts, ensure_ascii=False), ci))
        c.commit()
        c.close()
        return self.send(200, {'id': eid, 'ok': True})

    def api_exam_delete(self, b):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        eid = b.get('id')
        c = db()
        row = c.execute('SELECT class_id FROM exams WHERE id=?', (eid,)).fetchone()
        if not row or row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        c.execute('UPDATE exams SET active=0 WHERE id=?', (eid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_exam_submit(self, b):
        me = self.auth()
        if not me or me['role'] != 'student':
            return self.send(403, {'error': "Faqat o'quvchi topshira oladi."})
        eid = b.get('id')
        answers = b.get('answers') or []
        c = db()
        exam = c.execute('SELECT * FROM exams WHERE id=? AND active=1', (eid,)).fetchone()
        if not exam:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        if exam['class_id'] != student_class_id(c, me['student_id']):
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        existing = c.execute('SELECT 1 FROM exam_submissions WHERE exam_id=? AND student_id=?',
                              (eid, me['student_id'])).fetchone()
        if existing:
            c.close()
            return self.send(400, {'error': "Siz bu imtihonni allaqachon topshirgansiz."})
        qs = c.execute('SELECT * FROM exam_questions WHERE exam_id=? ORDER BY q_order', (eid,)).fetchall()
        score = 0
        for i, qr in enumerate(qs):
            a = answers[i] if i < len(answers) else None
            try:
                if int(a) == qr['correct_index']:
                    score += 1
            except Exception:
                pass
        c.execute('INSERT INTO exam_submissions(exam_id, student_id, answers, score, total, submitted_at) '
                  'VALUES(?,?,?,?,?,?)',
                  (eid, me['student_id'], json.dumps(answers), score, len(qs), int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'score': score, 'total': len(qs)})

    def api_exam_results(self, q):
        me = self.auth()
        if not me or me['role'] != 'teacher':
            return self.send(403, {'error': "Faqat o'qituvchi uchun."})
        eid = q.get('id')
        c = db()
        exam = c.execute('SELECT * FROM exams WHERE id=?', (eid,)).fetchone()
        if not exam or exam['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        rows = c.execute('''SELECT es.score, es.total, es.submitted_at, s.full_name FROM exam_submissions es
                             JOIN students s ON s.id=es.student_id
                             WHERE es.exam_id=? ORDER BY s.full_name''', (eid,)).fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    # ---- kutubxona ----
    def api_library_list(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT id, title, filename, size, created_at FROM library_files '
                          'WHERE class_id=? ORDER BY id DESC', (class_id,)).fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_library_upload(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'admin':
            class_id = b.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
        else:
            class_id = me['class_id']
        title = str(b.get('title') or '').strip()
        filename = str(b.get('filename') or '').strip()
        content_b64 = b.get('content_base64') or ''
        if not title or not filename or not content_b64:
            c.close()
            return self.send(400, {'error': "Fayl, nomi va sarlavhasini kiriting."})
        try:
            raw = base64.b64decode(content_b64)
        except Exception:
            c.close()
            return self.send(400, {'error': "Fayl noto'g'ri."})
        if len(raw) > 15_000_000:
            c.close()
            return self.send(400, {'error': "Fayl juda katta (15MB dan oshmasin)."})
        stored_name = secrets.token_hex(16) + '_' + re.sub(r'[^A-Za-z0-9_.-]', '_', filename)[-120:]
        with open(os.path.join(LIBRARY_DIR, stored_name), 'wb') as f:
            f.write(raw)
        c.execute('INSERT INTO library_files(class_id, title, filename, stored_name, size, uploaded_by, created_at) '
                  'VALUES(?,?,?,?,?,?,?)',
                  (class_id, title, filename, stored_name, len(raw), me['name'], int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_library_download(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        fid = q.get('id')
        c = db()
        row = c.execute('SELECT * FROM library_files WHERE id=?', (fid,)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        class_id = self.my_class_id(me, c)
        c.close()
        if row['class_id'] != class_id:
            return self.send(403, {'error': "Ruxsat yo'q."})
        path = os.path.join(LIBRARY_DIR, row['stored_name'])
        try:
            data = open(path, 'rb').read()
        except Exception:
            return self.send(404, {'error': "Fayl topilmadi."})
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(len(data)))
        safe_name = row['filename'].replace('"', '')
        self.send_header('Content-Disposition', 'attachment; filename="%s"' % safe_name)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def api_library_delete(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        fid = b.get('id')
        c = db()
        row = c.execute('SELECT * FROM library_files WHERE id=?', (fid,)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        if me['role'] == 'teacher' and row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        c.execute('DELETE FROM library_files WHERE id=?', (fid,))
        c.commit()
        c.close()
        try:
            os.remove(os.path.join(LIBRARY_DIR, row['stored_name']))
        except Exception:
            pass
        return self.send(200, {'ok': True})

    # ---- video darslar ----
    def api_videos_list(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT id, title, kind, url, filename, size, created_at FROM videos '
                          'WHERE class_id=? ORDER BY id DESC', (class_id,)).fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_video_add(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'admin':
            class_id = b.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
        else:
            class_id = me['class_id']
        title = str(b.get('title') or '').strip()
        url = str(b.get('url') or '').strip()
        filename = str(b.get('filename') or '').strip()
        content_b64 = b.get('content_base64') or ''
        if not title:
            c.close()
            return self.send(400, {'error': "Video nomini kiriting."})
        if not url and not content_b64:
            c.close()
            return self.send(400, {'error': "Havola kiriting yoki video fayl yuklang."})
        stored_name = None
        size = None
        kind = 'link'
        if content_b64:
            kind = 'file'
            try:
                raw = base64.b64decode(content_b64)
            except Exception:
                c.close()
                return self.send(400, {'error': "Fayl noto'g'ri."})
            if len(raw) > 60_000_000:
                c.close()
                return self.send(400, {'error': "Video fayl juda katta (60MB dan oshmasin)."})
            stored_name = secrets.token_hex(16) + '_' + re.sub(r'[^A-Za-z0-9_.-]', '_', filename or 'video.mp4')[-120:]
            with open(os.path.join(VIDEO_DIR, stored_name), 'wb') as f:
                f.write(raw)
            size = len(raw)
            url = None
        c.execute('INSERT INTO videos(class_id, title, kind, url, filename, stored_name, size, uploaded_by, created_at) '
                  'VALUES(?,?,?,?,?,?,?,?,?)',
                  (class_id, title, kind, url, filename or None, stored_name, size, me['name'], int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_video_download(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        vid = q.get('id')
        c = db()
        row = c.execute('SELECT * FROM videos WHERE id=?', (vid,)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        class_id = self.my_class_id(me, c)
        c.close()
        if row['class_id'] != class_id or row['kind'] != 'file':
            return self.send(403, {'error': "Ruxsat yo'q."})
        path = os.path.join(VIDEO_DIR, row['stored_name'])
        try:
            data = open(path, 'rb').read()
        except Exception:
            return self.send(404, {'error': "Fayl topilmadi."})
        self.send_response(200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Content-Length', str(len(data)))
        safe_name = (row['filename'] or 'video.mp4').replace('"', '')
        self.send_header('Content-Disposition', 'inline; filename="%s"' % safe_name)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def api_video_delete(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        vid = b.get('id')
        c = db()
        row = c.execute('SELECT * FROM videos WHERE id=?', (vid,)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        if me['role'] == 'teacher' and row['class_id'] != me['class_id']:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        c.execute('DELETE FROM videos WHERE id=?', (vid,))
        c.commit()
        c.close()
        if row['stored_name']:
            try:
                os.remove(os.path.join(VIDEO_DIR, row['stored_name']))
            except Exception:
                pass
        return self.send(200, {'ok': True})

    # ---- chat (sinf guruh chati) ----
    def api_chat_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        rows = c.execute('SELECT id, sender_name, sender_role, text, created_at FROM messages '
                          'WHERE class_id=? ORDER BY id DESC LIMIT 200', (class_id,)).fetchall()
        c.close()
        out = [dict(r) for r in rows]
        out.reverse()
        return self.send(200, {'list': out})

    def api_chat_send(self, b):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(400, {'error': "Sinf topilmadi."})
        text = str(b.get('text') or '').strip()
        if not text:
            c.close()
            return self.send(400, {'error': "Xabar matnini kiriting."})
        c.execute('INSERT INTO messages(class_id, sender_name, sender_role, text, created_at) VALUES(?,?,?,?,?)',
                  (class_id, me['name'], me['role'], text[:2000], int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    # ---- reyting ----
    def _class_rating_rows(self, c, class_id):
        students = c.execute('SELECT id, full_name FROM students WHERE class_id=? AND active=1 '
                              'ORDER BY full_name', (class_id,)).fetchall()
        out = []
        for s in students:
            grades = c.execute('SELECT value FROM grades WHERE student_id=?', (s['id'],)).fetchall()
            avg_grade = (sum(g['value'] for g in grades) / len(grades)) if grades else 0.0
            att = c.execute('SELECT status FROM attendance WHERE student_id=?', (s['id'],)).fetchall()
            if att:
                score_map = {'keldi': 1.0, 'kech': 0.5, 'kelmadi': 0.0}
                att_pct = 100.0 * sum(score_map.get(a['status'], 0.0) for a in att) / len(att)
            else:
                att_pct = 100.0
            combined = (avg_grade / 5.0 * 100.0 * 0.6) + (att_pct * 0.4) if avg_grade or grades else att_pct * 0.4
            out.append({'student_id': s['id'], 'full_name': s['full_name'],
                        'avg_grade': round(avg_grade, 2), 'attendance_pct': round(att_pct, 1),
                        'score': round(combined, 1)})
        out.sort(key=lambda r: r['score'], reverse=True)
        for i, r in enumerate(out, start=1):
            r['rank'] = i
        return out

    def api_rating(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] == 'admin':
            class_id = q.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
        else:
            class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(200, {'list': []})
        out = self._class_rating_rows(c, class_id)
        c.close()
        return self.send(200, {'list': out})

    # ---- hisobot ----
    def api_report_csv(self, q):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        buf = io.StringIO()
        w = csv.writer(buf)
        if me['role'] == 'teacher' or q.get('scope') == 'class':
            class_id = me['class_id'] if me['role'] == 'teacher' else q.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
            cls = c.execute('SELECT name FROM classes WHERE id=?', (class_id,)).fetchone()
            w.writerow(['Sinf hisoboti: ' + (cls['name'] if cls else '')])
            w.writerow(["O'quvchi", "O'rtacha baho", "Davomat %", 'Reyting o\'rni'])
            for r in self._class_rating_rows(c, class_id):
                w.writerow([r['full_name'], r['avg_grade'], r['attendance_pct'], r['rank']])
            fname = 'sinf_hisoboti.csv'
        else:
            w.writerow(["Maktab bo'yicha hisobot"])
            w.writerow(['Sinf', "O'qituvchi", "O'quvchilar soni", "O'rtacha baho", 'Davomat %'])
            classes = c.execute('SELECT id, name FROM classes ORDER BY name').fetchall()
            for cls in classes:
                rows = self._class_rating_rows(c, cls['id'])
                teacher = c.execute("SELECT name FROM users WHERE role='teacher' AND class_id=? AND active=1",
                                    (cls['id'],)).fetchone()
                n = len(rows)
                avg_g = round(sum(r['avg_grade'] for r in rows) / n, 2) if n else 0
                avg_a = round(sum(r['attendance_pct'] for r in rows) / n, 1) if n else 0
                w.writerow([cls['name'], teacher['name'] if teacher else '', n, avg_g, avg_a])
            fname = 'maktab_hisoboti.csv'
        c.close()
        data = ('﻿' + buf.getvalue()).encode('utf-8')
        if q.get('as') == 'json':
            return self.send(200, {'filename': fname, 'content_base64': base64.b64encode(data).decode('ascii'),
                                    'mime': 'text/csv'})
        self.send_response(200)
        self.send_header('Content-Type', 'text/csv; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Disposition', 'attachment; filename="%s"' % fname)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def api_report_pdf(self, q):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'teacher' or q.get('scope') == 'class':
            class_id = me['class_id'] if me['role'] == 'teacher' else q.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
            cls = c.execute('SELECT name FROM classes WHERE id=?', (class_id,)).fetchone()
            title = 'Sinf hisoboti: ' + (cls['name'] if cls else '')
            headers = ["O'quvchi", "O'rtacha baho", "Davomat %", "O'rin"]
            rows = [[r['full_name'], r['avg_grade'], r['attendance_pct'], r['rank']]
                    for r in self._class_rating_rows(c, class_id)]
            widths = [26, 14, 12, 6]
            fname = 'sinf_hisoboti.pdf'
        else:
            title = "Maktab bo'yicha hisobot"
            headers = ['Sinf', "O'qituvchi", "O'quvchilar", "O'rtacha baho", 'Davomat %']
            rows = []
            classes = c.execute('SELECT id, name FROM classes ORDER BY name').fetchall()
            for cls in classes:
                rr = self._class_rating_rows(c, cls['id'])
                teacher = c.execute("SELECT name FROM users WHERE role='teacher' AND class_id=? AND active=1",
                                    (cls['id'],)).fetchone()
                n = len(rr)
                avg_g = round(sum(x['avg_grade'] for x in rr) / n, 2) if n else 0
                avg_a = round(sum(x['attendance_pct'] for x in rr) / n, 1) if n else 0
                rows.append([cls['name'], teacher['name'] if teacher else '', n, avg_g, avg_a])
            widths = [16, 20, 10, 12, 10]
            fname = 'maktab_hisoboti.pdf'
        c.close()
        pdf_bytes = build_simple_pdf(title, headers, rows, col_widths=widths)
        if q.get('as') == 'json':
            return self.send(200, {'filename': fname, 'content_base64': base64.b64encode(pdf_bytes).decode('ascii'),
                                    'mime': 'application/pdf'})
        self.send_response(200)
        self.send_header('Content-Type', 'application/pdf')
        self.send_header('Content-Length', str(len(pdf_bytes)))
        self.send_header('Content-Disposition', 'attachment; filename="%s"' % fname)
        self.end_headers()
        try:
            self.wfile.write(pdf_bytes)
        except Exception:
            pass

    # ---- to'lov ----
    def api_payment_status(self):
        me = self.auth()
        if not me or me['role'] != 'parent':
            return self.send(403, {'error': "Faqat ota-ona uchun."})
        c = db()
        cid = self.my_class_id(me, c)
        if not cid:
            c.close()
            return self.send(200, {'due_date': None, 'blocked': False, 'status': 'none'})
        st = payment_status_for(c, me['student_id'], cid)
        c.close()
        return self.send(200, st)

    def api_payment_submit(self, b):
        me = self.auth()
        if not me or me['role'] != 'parent':
            return self.send(403, {'error': "Faqat ota-ona uchun."})
        c = db()
        cid = self.my_class_id(me, c)
        due = get_due_date(c, cid) if cid else None
        if not due:
            c.close()
            return self.send(400, {'error': "To'lov sanasi belgilanmagan."})
        content = b.get('content_base64') or ''
        filename = str(b.get('filename') or '').strip()
        if not content:
            c.close()
            return self.send(400, {'error': "Chek rasmini yuklang."})
        try:
            raw = base64.b64decode(content)
        except Exception:
            c.close()
            return self.send(400, {'error': "Fayl noto'g'ri."})
        if len(raw) > 15_000_000:
            c.close()
            return self.send(400, {'error': "Fayl juda katta (15MB dan oshmasin)."})
        stored_name = secrets.token_hex(16) + '_' + re.sub(r'[^A-Za-z0-9_.-]', '_', filename or 'chek.jpg')[-120:]
        with open(os.path.join(RECEIPT_DIR, stored_name), 'wb') as f:
            f.write(raw)
        # shu davr uchun eski kutilayotgan yozuvni almashtiramiz
        c.execute("DELETE FROM payments WHERE student_id=? AND due_date_snapshot=? AND status='kutilmoqda'",
                  (me['student_id'], due))
        c.execute('INSERT INTO payments(student_id, status, due_date_snapshot, receipt_stored_name, '
                  'receipt_filename, submitted_at) VALUES(?,?,?,?,?,?)',
                  (me['student_id'], 'kutilmoqda', due, stored_name, filename or None, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_due_date_get(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] == 'admin':
            cid = q.get('class_id')
            if not cid:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            cid = int(cid)
        else:
            cid = self.my_class_id(me, c)
        due = get_due_date(c, cid) if cid else None
        c.close()
        return self.send(200, {'due_date': due})

    def api_due_date_set(self, b):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'admin':
            cid = b.get('class_id')
            if not cid:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            cid = int(cid)
        else:
            cid = me['class_id']
        due = str(b.get('due_date') or '').strip()
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', due):
            c.close()
            return self.send(400, {'error': "Sanani YYYY-MM-DD ko'rinishida kiriting."})
        set_due_date(c, cid, due)
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_payments_list(self, q):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        if me['role'] == 'admin':
            cid = q.get('class_id')
            if not cid:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            cid = int(cid)
        else:
            cid = me['class_id']
        due = get_due_date(c, cid)
        students = c.execute('SELECT id, full_name FROM students WHERE class_id=? AND active=1 '
                              'ORDER BY full_name', (cid,)).fetchall()
        out = []
        for s in students:
            st = payment_status_for(c, s['id'], cid)
            parent = c.execute("SELECT u.id FROM users u WHERE u.role='parent' AND u.student_id=? AND u.active=1",
                                (s['id'],)).fetchone()
            last_login = None
            if parent:
                lrow = c.execute('SELECT last_login_at FROM logins WHERE user_id=?', (parent['id'],)).fetchone()
                last_login = lrow['last_login_at'] if lrow else None
            out.append({'student_id': s['id'], 'full_name': s['full_name'], 'status': st['status'],
                        'blocked': st['blocked'], 'last_parent_login': last_login})
        c.close()
        return self.send(200, {'due_date': due, 'list': out})

    def api_payments_pending(self):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        rows = c.execute('''SELECT p.id, p.student_id, p.due_date_snapshot, p.receipt_filename, p.submitted_at,
                                   s.full_name, cl.name as class_name
                            FROM payments p
                            JOIN students s ON s.id = p.student_id
                            JOIN classes cl ON cl.id = s.class_id
                            WHERE p.status='kutilmoqda'
                            ORDER BY p.submitted_at''').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_payment_approve(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        row = c.execute('SELECT * FROM payments WHERE id=?', (b.get('id'),)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        c.execute("UPDATE payments SET status='tasdiqlangan', approved_at=?, approved_by=? WHERE id=?",
                  (int(time.time()), me['name'], row['id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_payment_reject(self, b):
        me = self.auth()
        if not me or me['role'] != 'admin':
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        row = c.execute('SELECT * FROM payments WHERE id=?', (b.get('id'),)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        c.execute("UPDATE payments SET status='rad etildi', approved_at=?, approved_by=? WHERE id=?",
                  (int(time.time()), me['name'], row['id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_receipt_download(self, q):
        me = self.auth()
        if not me or me['role'] not in ('teacher', 'admin'):
            return self.send(403, {'error': "Ruxsat yo'q."})
        c = db()
        row = c.execute('SELECT * FROM payments WHERE id=?', (q.get('id'),)).fetchone()
        if not row:
            c.close()
            return self.send(404, {'error': "Topilmadi."})
        if me['role'] == 'teacher':
            scid = student_class_id(c, row['student_id'])
            if scid != me['class_id']:
                c.close()
                return self.send(403, {'error': "Ruxsat yo'q."})
        c.close()
        try:
            data = open(os.path.join(RECEIPT_DIR, row['receipt_stored_name']), 'rb').read()
        except Exception:
            return self.send(404, {'error': "Fayl topilmadi."})
        self.send_response(200)
        self.send_header('Content-Type', 'image/jpeg')
        self.send_header('Content-Length', str(len(data)))
        safe_name = (row['receipt_filename'] or 'chek.jpg').replace('"', '')
        self.send_header('Content-Disposition', 'inline; filename="%s"' % safe_name)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    # ---- bosh sahifa ----
    def api_home(self):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        out = {'role': me['role'], 'name': me['name']}
        if me['role'] == 'admin':
            out['teachers_count'] = c.execute(
                "SELECT COUNT(*) n FROM users WHERE role='teacher' AND active=1").fetchone()['n']
            out['classes_count'] = c.execute('SELECT COUNT(*) n FROM classes').fetchone()['n']
        elif me['role'] == 'teacher':
            out['students_count'] = c.execute(
                'SELECT COUNT(*) n FROM students WHERE class_id=? AND active=1', (me['class_id'],)).fetchone()['n']
            out['exams_count'] = c.execute(
                'SELECT COUNT(*) n FROM exams WHERE class_id=? AND active=1', (me['class_id'],)).fetchone()['n']
            out['today_homework_count'] = c.execute(
                'SELECT COUNT(*) n FROM homework WHERE class_id=? AND date=?',
                (me['class_id'], today())).fetchone()['n']
            out['library_count'] = c.execute(
                'SELECT COUNT(*) n FROM library_files WHERE class_id=?', (me['class_id'],)).fetchone()['n']
        else:
            class_id = student_class_id(c, me['student_id'])
            out['class_name'] = None
            if class_id:
                row = c.execute('SELECT name FROM classes WHERE id=?', (class_id,)).fetchone()
                out['class_name'] = row['name'] if row else None
            last_grade = c.execute(
                '''SELECT g.value, sub.name as subject_name, g.date FROM grades g
                   JOIN subjects sub ON sub.id=g.subject_id
                   WHERE g.student_id=? ORDER BY g.id DESC LIMIT 1''', (me['student_id'],)).fetchone()
            out['last_grade'] = dict(last_grade) if last_grade else None
            out['today_homework_count'] = c.execute(
                'SELECT COUNT(*) n FROM homework WHERE class_id=? AND date=?',
                (class_id, today())).fetchone()['n'] if class_id else 0
            pending_exams = 0
            if class_id:
                all_exams = c.execute('SELECT id FROM exams WHERE class_id=? AND active=1', (class_id,)).fetchall()
                for e in all_exams:
                    taken = c.execute('SELECT 1 FROM exam_submissions WHERE exam_id=? AND student_id=?',
                                       (e['id'], me['student_id'])).fetchone()
                    if not taken:
                        pending_exams += 1
            out['pending_exams'] = pending_exams
        c.close()
        return self.send(200, out)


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
