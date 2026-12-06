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
import struct
import urllib.error
import urllib.parse
import urllib.request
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

ALLOWED_WHEN_BLOCKED_GET = {'/', '/index.html', '/sw.js', '/api/me', '/api/payment_status', '/api/app_info',
                            '/api/push/vapid_public_key'}
ALLOWED_WHEN_BLOCKED_POST = {'/api/login', '/api/login_lookup', '/api/logout', '/api/payment/submit',
                             '/api/name_login', '/api/push/subscribe'}
PORT = int(os.environ.get('KUNDALIK_PORT', '8092'))
TZ = timezone(timedelta(hours=5))
LOCK = threading.Lock()
WEEKDAY_NAMES = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]

# Boshqaruvchi (admin) va direktor - ikkalasi ham butun maktab bo'yicha hammasini
# ko'radi va boshqaradi, faqat kirish ekranida boshqa ism/nom bilan ko'rinadi.
ADMIN_ROLES = ('admin', 'director')

DEFAULT_SUBJECTS = [
    "Ona tili", "Matematika", "O'qish savodxonligi", "Tabiatshunoslik",
    "Tasviriy san'at", "Mehnat ta'limi", "Jismoniy tarbiya", "Musiqa",
]

DEFAULT_APP_NAME = "Onlayn kundalik"

SERVICE_WORKER_JS = """
self.addEventListener('push', function(event){
  var data = {};
  try { data = event.data.json(); } catch(e){}
  var title = data.title || 'Onlayn kundalik';
  var opts = {body: data.body || '', data: {url: data.url || '/'}};
  event.waitUntil(self.registration.showNotification(title, opts));
});
self.addEventListener('notificationclick', function(event){
  event.notification.close();
  var url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(clients.matchAll({type:'window'}).then(function(list){
    for (var i=0; i<list.length; i++){
      if ('focus' in list[i]) return list[i].focus();
    }
    if (clients.openWindow) return clients.openWindow(url);
  }));
});
""".strip()

SESSION_MAX_AGE = 180 * 86400  # 6 oy

# =================== Web Push kriptografiyasi (pure stdlib, RFC 8291/8188/8292) ===================
# ---------------- AES-128 (FIPS-197) ----------------
SBOX = [
0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16]
RCON = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36]

def _xtime(a):
    a <<= 1
    if a & 0x100: a ^= 0x11b
    return a & 0xff

def _mul(a, b):
    p = 0
    for _ in range(8):
        if b & 1: p ^= a
        hi = a & 0x80
        a = (a << 1) & 0xff
        if hi: a ^= 0x1b
        b >>= 1
    return p

def aes128_key_expand(key):
    assert len(key) == 16
    Nk, Nr = 4, 10
    w = [list(key[4*i:4*i+4]) for i in range(Nk)]
    for i in range(Nk, 4*(Nr+1)):
        temp = list(w[i-1])
        if i % Nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [SBOX[b] for b in temp]
            temp[0] ^= RCON[i//Nk - 1]
        w.append([w[i-Nk][j] ^ temp[j] for j in range(4)])
    # round keys as 16-byte blocks (column-major -> state)
    round_keys = []
    for r in range(Nr+1):
        cols = w[4*r:4*r+4]
        rk = bytearray(16)
        for c in range(4):
            for row in range(4):
                rk[c*4+row] = cols[c][row]
        round_keys.append(bytes(rk))
    return round_keys

def _sub_bytes(s): return bytes(SBOX[b] for b in s)

def _shift_rows(s):
    s = bytearray(s)
    o = bytearray(16)
    for c in range(4):
        for r in range(4):
            o[((c - r) % 4)*4 + r] = s[c*4 + r]
    return bytes(o)

def _mix_columns(s):
    o = bytearray(16)
    for c in range(4):
        a0,a1,a2,a3 = s[c*4],s[c*4+1],s[c*4+2],s[c*4+3]
        o[c*4+0] = _mul(a0,2) ^ _mul(a1,3) ^ a2 ^ a3
        o[c*4+1] = a0 ^ _mul(a1,2) ^ _mul(a2,3) ^ a3
        o[c*4+2] = a0 ^ a1 ^ _mul(a2,2) ^ _mul(a3,3)
        o[c*4+3] = _mul(a0,3) ^ a1 ^ a2 ^ _mul(a3,2)
    return bytes(o)

def _add_round_key(s, rk):
    return bytes(a ^ b for a, b in zip(s, rk))

def aes128_encrypt_block(round_keys, block):
    s = _add_round_key(block, round_keys[0])
    for rnd in range(1, 10):
        s = _sub_bytes(s)
        s = _shift_rows(s)
        s = _mix_columns(s)
        s = _add_round_key(s, round_keys[rnd])
    s = _sub_bytes(s)
    s = _shift_rows(s)
    s = _add_round_key(s, round_keys[10])
    return s

# ---------------- GCM mode ----------------
R = 0xe1000000000000000000000000000000

def _gf_mult(x, y):
    z = 0
    v = int.from_bytes(y, 'big')
    xi = int.from_bytes(x, 'big')
    for i in range(128):
        if (xi >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ R
        else:
            v = v >> 1
    return z.to_bytes(16, 'big')

def _ghash(h, aad, ct):
    def pad16(b):
        if len(b) % 16 == 0: return b
        return b + b'\x00' * (16 - (len(b) % 16))
    x = b'\x00' * 16
    for block in [aad[i:i+16] for i in range(0, len(aad), 16)] if aad else []:
        block = block.ljust(16, b'\x00')
        x = _gf_mult(bytes(a ^ b for a, b in zip(x, block)), h)
    for i in range(0, len(ct), 16):
        block = ct[i:i+16].ljust(16, b'\x00')
        x = _gf_mult(bytes(a ^ b for a, b in zip(x, block)), h)
    lens = struct.pack('>QQ', len(aad or b'') * 8, len(ct) * 8)
    x = _gf_mult(bytes(a ^ b for a, b in zip(x, lens)), h)
    return x

def _inc32(block):
    i = int.from_bytes(block[-4:], 'big')
    i = (i + 1) & 0xffffffff
    return block[:-4] + i.to_bytes(4, 'big')

def aes128gcm_encrypt(key, iv, plaintext, aad=b''):
    assert len(iv) == 12
    rk = aes128_key_expand(key)
    h = aes128_encrypt_block(rk, b'\x00' * 16)
    j0 = iv + b'\x00\x00\x00\x01'
    # keystream generation in CTR mode starting at inc32(j0)
    ctr = _inc32(j0)
    ct = bytearray()
    for i in range(0, len(plaintext), 16):
        ks = aes128_encrypt_block(rk, ctr)
        chunk = plaintext[i:i+16]
        ct += bytes(a ^ b for a, b in zip(chunk, ks[:len(chunk)]))
        ctr = _inc32(ctr)
    tag_mask = aes128_encrypt_block(rk, j0)
    s = _ghash(h, aad, bytes(ct))
    tag = bytes(a ^ b for a, b in zip(s, tag_mask))
    return bytes(ct), tag

def aes128gcm_decrypt(key, iv, ct, tag, aad=b''):
    rk = aes128_key_expand(key)
    h = aes128_encrypt_block(rk, b'\x00' * 16)
    j0 = iv + b'\x00\x00\x00\x01'
    s = _ghash(h, aad, ct)
    tag_mask = aes128_encrypt_block(rk, j0)
    expected = bytes(a ^ b for a, b in zip(s, tag_mask))
    if not hmac.compare_digest(expected, tag):
        raise ValueError("bad tag")
    ctr = _inc32(j0)
    pt = bytearray()
    for i in range(0, len(ct), 16):
        ks = aes128_encrypt_block(rk, ctr)
        chunk = ct[i:i+16]
        pt += bytes(a ^ b for a, b in zip(chunk, ks[:len(chunk)]))
        ctr = _inc32(ctr)
    return bytes(pt)

# ---------------- P-256 (secp256r1) ECC ----------------
P256_P = 2**256 - 2**224 + 2**192 + 2**96 - 1
P256_A = -3 % P256_P
P256_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
P256_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
P256_GX = 0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296
P256_GY = 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5

def _inv(x, m):
    return pow(x, m - 2, m)

def _point_add(p1, p2):
    if p1 is None: return p2
    if p2 is None: return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % P256_P == 0:
        return None
    if x1 == x2 and y1 == y2:
        lam = (3 * x1 * x1 + P256_A) * _inv(2 * y1, P256_P) % P256_P
    else:
        lam = (y2 - y1) * _inv((x2 - x1) % P256_P, P256_P) % P256_P
    x3 = (lam * lam - x1 - x2) % P256_P
    y3 = (lam * (x1 - x3) - y1) % P256_P
    return (x3, y3)

def _scalar_mult(k, point):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        k >>= 1
    return result

P256_G = (P256_GX, P256_GY)

def p256_generate_keypair():
    d = secrets.randbelow(P256_N - 1) + 1
    Q = _scalar_mult(d, P256_G)
    return d, Q

def p256_pub_to_bytes(Q):
    x, y = Q
    return b'\x04' + x.to_bytes(32, 'big') + y.to_bytes(32, 'big')

def p256_bytes_to_pub(b):
    assert len(b) == 65 and b[0] == 4
    x = int.from_bytes(b[1:33], 'big')
    y = int.from_bytes(b[33:65], 'big')
    return (x, y)

def p256_priv_to_bytes(d):
    return d.to_bytes(32, 'big')

def p256_bytes_to_priv(b):
    return int.from_bytes(b, 'big')

def p256_ecdh(my_priv, their_pub):
    x, _y = _scalar_mult(my_priv, their_pub)
    return x.to_bytes(32, 'big')

def p256_ecdsa_sign(priv, msg_hash):
    # msg_hash: bytes (sha256 digest), returns (r, s) each 32-byte big-endian concatenated (64 bytes, IEEE P1363 / JOSE format)
    z = int.from_bytes(msg_hash, 'big')
    n = P256_N
    while True:
        k = secrets.randbelow(n - 1) + 1
        R = _scalar_mult(k, P256_G)
        if R is None: continue
        r = R[0] % n
        if r == 0: continue
        kinv = _inv(k, n)
        s = (kinv * (z + r * priv)) % n
        if s == 0: continue
        if s > n // 2:
            s = n - s  # low-s normalization (not required but tidy)
        return r.to_bytes(32, 'big') + s.to_bytes(32, 'big')

# ---------------- HKDF (RFC 5869) ----------------
def hkdf_extract(salt, ikm):
    return hmac.new(salt, ikm, hashlib.sha256).digest()

def hkdf_expand(prk, info, length):
    t = b''
    okm = b''
    counter = 1
    while len(okm) < length:
        t = hmac.new(prk, t + info + bytes([counter]), hashlib.sha256).digest()
        okm += t
        counter += 1
    return okm[:length]

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode('ascii')

def b64u_decode(s):
    s = s + '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode('ascii'))

# ---------------- Web Push (RFC8291 aes128gcm) ----------------
WP_INFO_PREFIX = b"WebPush: info\x00"
CEK_INFO = b"Content-Encoding: aes128gcm\x00"
NONCE_INFO = b"Content-Encoding: nonce\x00"

def webpush_encrypt(payload, ua_public_bytes, auth_secret, rs=4096):
    as_priv, as_pub_pt = p256_generate_keypair()
    as_public_bytes = p256_pub_to_bytes(as_pub_pt)
    ua_pub_pt = p256_bytes_to_pub(ua_public_bytes)
    ecdh_secret = p256_ecdh(as_priv, ua_pub_pt)
    key_info = WP_INFO_PREFIX + ua_public_bytes + as_public_bytes
    prk_key = hkdf_extract(auth_secret, ecdh_secret)
    ikm = hkdf_expand(prk_key, key_info, 32)
    salt = secrets.token_bytes(16)
    prk = hkdf_extract(salt, ikm)
    cek = hkdf_expand(prk, CEK_INFO, 16)
    nonce = hkdf_expand(prk, NONCE_INFO, 12)
    padded = payload + b'\x02'
    ct, tag = aes128gcm_encrypt(cek, nonce, padded, b'')
    header = salt + struct.pack('>I', rs) + bytes([len(as_public_bytes)]) + as_public_bytes
    return header + ct + tag

def vapid_jwt(aud, subject, vapid_priv_int, ttl=12*3600):
    header = b64u(json.dumps({"typ":"JWT","alg":"ES256"}).encode())
    claims = b64u(json.dumps({"aud": aud, "exp": int(time.time())+ttl, "sub": subject}).encode())
    signing_input = (header + "." + claims).encode()
    digest = hashlib.sha256(signing_input).digest()
    sig = p256_ecdsa_sign(vapid_priv_int, digest)
    return header + "." + claims + "." + b64u(sig)
# =================== /Web Push kriptografiyasi ===================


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
    c.execute('''CREATE TABLE IF NOT EXISTS push_subs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        endpoint TEXT NOT NULL UNIQUE,
        p256dh TEXT NOT NULL,
        auth TEXT NOT NULL,
        created_at INTEGER
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS push_subs_user ON push_subs(user_id)')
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


def due_date_scheduler():
    """Har oyning 1-sanasida har bir sinf uchun to'lov sanasini avtomatik
    shu kunga qo'yadi va ota-onalarga bildirishnoma yuboradi. Agar to'lov
    sanasidan keyin bir kun o'tsa (ya'ni 2-sanaga o'tilsa) va to'lov
    tasdiqlanmagan bo'lsa, kundalik payment_status_for orqali avtomatik
    yopiladi (blocked=True) — bu allaqachon ishlab turibdi.
    """
    while True:
        try:
            c = db()
            try:
                first_of_month = today()[:8] + '01'
                rows = c.execute('SELECT id FROM classes').fetchall()
                for r in rows:
                    cid = r['id']
                    cur_due = get_due_date(c, cid)
                    if cur_due != first_of_month:
                        set_due_date(c, cid, first_of_month)
                        c.commit()
                        notify_parent_users(
                            c, cid, "To'lov vaqti keldi",
                            "Bu oy uchun oylik to'lovni amalga oshiring. Ertaga (2-sanagacha) "
                            "to'lanmasa, kundalik vaqtincha yopiladi.", '/')
            finally:
                c.close()
        except Exception:
            pass
        time.sleep(3600)


def touch_login(c, user_id):
    c.execute('INSERT INTO logins(user_id, last_login_at) VALUES(?,?) '
              'ON CONFLICT(user_id) DO UPDATE SET last_login_at=excluded.last_login_at',
              (user_id, int(time.time())))


def get_vapid_keys(c):
    priv_hex = get_setting(c, 'vapid_priv')
    pub_hex = get_setting(c, 'vapid_pub')
    if priv_hex and pub_hex:
        return p256_bytes_to_priv(bytes.fromhex(priv_hex)), bytes.fromhex(pub_hex)
    d, Q = p256_generate_keypair()
    pub_bytes = p256_pub_to_bytes(Q)
    set_setting(c, 'vapid_priv', p256_priv_to_bytes(d).hex())
    set_setting(c, 'vapid_pub', pub_bytes.hex())
    c.commit()
    return d, pub_bytes


def send_push_to_user(c, user_id, title, body, url='/'):
    subs = c.execute('SELECT * FROM push_subs WHERE user_id=?', (user_id,)).fetchall()
    if not subs:
        return
    vapid_priv, _vapid_pub = get_vapid_keys(c)
    payload = json.dumps({'title': title, 'body': body, 'url': url}, ensure_ascii=False).encode('utf-8')
    for sub in subs:
        try:
            endpoint = sub['endpoint']
            parsed = urllib.parse.urlparse(endpoint)
            aud = '%s://%s' % (parsed.scheme, parsed.netloc)
            ua_public = b64u_decode(sub['p256dh'])
            auth_secret = b64u_decode(sub['auth'])
            body_bytes = webpush_encrypt(payload, ua_public, auth_secret)
            jwt = vapid_jwt(aud, 'mailto:admin@kundalik.local', vapid_priv)
            req = urllib.request.Request(endpoint, data=body_bytes, method='POST')
            req.add_header('Content-Type', 'application/octet-stream')
            req.add_header('Content-Encoding', 'aes128gcm')
            req.add_header('TTL', '86400')
            req.add_header('Authorization', 'vapid t=%s, k=%s' % (jwt, b64u(_vapid_pub)))
            try:
                urllib.request.urlopen(req, timeout=10)
            except urllib.error.HTTPError as he:
                if he.code in (404, 410):
                    c.execute('DELETE FROM push_subs WHERE id=?', (sub['id'],))
                    c.commit()
        except Exception:
            pass


def notify_user_ids(c, user_ids, title, body, url='/'):
    for uid in set(user_ids):
        if uid:
            send_push_to_user(c, uid, title, body, url)


def notify_class_users(c, class_id, title, body, url='/', exclude_user_id=None):
    rows = c.execute('''SELECT id FROM users WHERE active=1 AND
                        (class_id=? OR student_id IN (SELECT id FROM students WHERE class_id=? AND active=1))''',
                      (class_id, class_id)).fetchall()
    ids = [r['id'] for r in rows if r['id'] != exclude_user_id]
    notify_user_ids(c, ids, title, body, url)


def notify_student_users(c, student_id, title, body, url='/', exclude_user_id=None):
    rows = c.execute("SELECT id FROM users WHERE active=1 AND student_id=?", (student_id,)).fetchall()
    ids = [r['id'] for r in rows if r['id'] != exclude_user_id]
    notify_user_ids(c, ids, title, body, url)


def notify_parent_users(c, class_id, title, body, url='/'):
    rows = c.execute('''SELECT id FROM users WHERE active=1 AND role='parent' AND
                        student_id IN (SELECT id FROM students WHERE class_id=? AND active=1)''',
                      (class_id,)).fetchall()
    notify_user_ids(c, [r['id'] for r in rows], title, body, url)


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
    # Boshqaruvchida parol/PIN yo'q - kirish ekranida "Xodimman" tugmasi orqali
    # "Boshqaruvchi" deb ism yozib kiradi (/api/name_login).
    c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
              'VALUES(?,?,?,?,?,?,?,1)',
              ('admin', 'admin', None, None, 'Boshqaruvchi', None, None))
    c.commit()
    c.close()
    return True


def add_class(class_name):
    """Direktor/boshqaruvchi: o'qituvchisiz, bo'sh yangi sinf yaratadi (keyinroq o'qituvchi tayinlanishi mumkin)."""
    c = db()
    try:
        cls = c.execute('SELECT id FROM classes WHERE name=?', (class_name,)).fetchone()
        if cls:
            raise ValueError("Bu nomdagi sinf allaqachon mavjud.")
        cur = c.execute('INSERT INTO classes(name) VALUES(?)', (class_name,))
        c.commit()
        return {'class_id': cur.lastrowid, 'class_name': class_name}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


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
        # O'qituvchida parol/PIN yo'q - kirish ekranida "Xodimman" tugmasi orqali
        # o'z to'liq ism-familiyasini yozib kiradi (/api/name_login).
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('teacher', login, None, None, full_name, class_id, None))
        c.commit()
        return {'login': login, 'class_id': class_id, 'class_name': class_name, 'full_name': full_name}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def add_director(full_name):
    """Direktor - boshqaruvchi bilan bir xil huquqqa ega, butun maktabni ko'radi."""
    c = db()
    try:
        login = unique_login(c, slugify(full_name))
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('director', login, None, None, full_name, None, None))
        c.commit()
        return {'login': login, 'full_name': full_name}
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
        # ota-ona: login/parol YO'Q - ism-familiyani yozib kiradi (/api/name_login)
        c.execute('INSERT INTO users(role, login, pin_hash, salt, name, class_id, student_id, active) '
                  'VALUES(?,?,?,?,?,?,?,1)',
                  ('parent', p_token, None, None, full_name, None, sid))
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


def normalize_name(s):
    return re.sub(r'\s+', ' ', (s or '').strip()).lower()


def find_login_candidates(c, role, full_name, class_id=None):
    target = normalize_name(full_name)
    if not target:
        return []
    rows = c.execute('''SELECT u.*, s.class_id as sc_class_id FROM users u
                        JOIN students s ON s.id = u.student_id
                        WHERE u.role=? AND u.active=1 AND s.active=1''', (role,)).fetchall()
    matches = [r for r in rows if normalize_name(r['name']) == target]
    if class_id:
        matches = [r for r in matches if r['sc_class_id'] == int(class_id)]
    return matches


def find_staff_login_candidates(c, full_name, class_id=None):
    """O'qituvchi/boshqaruvchi uchun ism-familiya bo'yicha kirish (parolsiz)."""
    target = normalize_name(full_name)
    if not target:
        return []
    rows = c.execute("SELECT * FROM users WHERE role IN ('teacher','admin','director') AND active=1").fetchall()
    matches = [r for r in rows if normalize_name(r['name']) == target]
    if class_id:
        matches = [r for r in matches if r['class_id'] == int(class_id)]
    return matches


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
        if ln <= 0:
            return {}
        if ln > 90_000_000:
            # Juda katta so'rovni ham oxirigacha o'qib tashlaymiz - aks holda
            # soket to'liq o'qilmay qolib, mijoz tarafda so'rov "osilib qoladi"
            # yoki ulanish uzilib ketadi (masalan, telefon kamerasidagi katta
            # chek rasmini yuklashda shu muammo bo'lgan).
            remaining = ln
            while remaining > 0:
                chunk = self.rfile.read(min(1 << 20, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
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
            if u.path == '/sw.js':
                return self.serve_sw()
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
            if u.path == '/api/directors':
                return self.api_directors()
            if u.path == '/api/school/stats':
                return self.api_school_stats()
            if u.path == '/api/app_info':
                return self.api_app_info()
            if u.path == '/api/schedule':
                return self.api_schedule_get(q)
            if u.path == '/api/schedule/pdf':
                return self.api_schedule_pdf(q)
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
            if u.path == '/api/push/vapid_public_key':
                return self.api_push_vapid_key()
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
            if u.path == '/api/name_login':
                return self.api_name_login(b)
            if u.path == '/api/logout':
                return self.api_logout()
            if u.path == '/api/push/subscribe':
                return self.api_push_subscribe(b)
            if u.path == '/api/push/unsubscribe':
                return self.api_push_unsubscribe(b)
            if u.path == '/api/payment/submit':
                return self.api_payment_submit(b)
            if u.path == '/api/student/photo/set':
                return self.api_student_photo_set(b)
            if u.path == '/api/me/photo/set':
                return self.api_me_photo_set(b)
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
            if u.path == '/api/directors/add':
                return self.api_director_add(b)
            if u.path == '/api/directors/delete':
                return self.api_director_delete(b)
            if u.path == '/api/classes/rename':
                return self.api_class_rename(b)
            if u.path == '/api/classes/add':
                return self.api_class_add(b)
            if u.path == '/api/classes/delete':
                return self.api_class_delete(b)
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

    def serve_sw(self):
        return self.send(200, raw=SERVICE_WORKER_JS.encode('utf-8'),
                          ctype='application/javascript; charset=utf-8')

    # ---- bildirishnomalar (Web Push) ----
    def api_push_vapid_key(self):
        c = db()
        _priv, pub = get_vapid_keys(c)
        c.close()
        return self.send(200, {'key': b64u(pub)})

    def api_push_subscribe(self, b):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        endpoint = str(b.get('endpoint') or '').strip()
        keys = b.get('keys') or {}
        p256dh = str(keys.get('p256dh') or '').strip()
        auth_key = str(keys.get('auth') or '').strip()
        if not endpoint or not p256dh or not auth_key:
            return self.send(400, {'error': "Obuna ma'lumotlari to'liq emas."})
        c = db()
        c.execute('''INSERT INTO push_subs(user_id, endpoint, p256dh, auth, created_at) VALUES(?,?,?,?,?)
                     ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id,
                     p256dh=excluded.p256dh, auth=excluded.auth''',
                  (me['id'], endpoint, p256dh, auth_key, int(time.time())))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_push_unsubscribe(self, b):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        endpoint = str(b.get('endpoint') or '').strip()
        c = db()
        c.execute('DELETE FROM push_subs WHERE endpoint=? AND user_id=?', (endpoint, me['id']))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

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

    def api_name_login(self, b):
        role = b.get('role')
        if role not in ('student', 'parent', 'staff'):
            return self.send(400, {'error': "Noto'g'ri rol."})
        full_name = str(b.get('full_name', '')).strip()
        if not full_name:
            return self.send(400, {'error': "Ism-familiyani kiriting."})
        class_id = b.get('class_id')
        c = db()
        try:
            if role == 'staff':
                matches = find_staff_login_candidates(c, full_name, class_id)
            else:
                matches = find_login_candidates(c, role, full_name, class_id)
            if not matches:
                time.sleep(0.3)
                return self.send(404, {'error': "Bunday ism-familiya topilmadi. Diqqat bilan yozing yoki "
                                                 "o'qituvchingizga murojaat qiling."})
            if len(matches) > 1:
                seen = set()
                classes = []
                for m in matches:
                    cid = m['sc_class_id'] if role != 'staff' else m['class_id']
                    if cid is None or cid in seen:
                        continue
                    seen.add(cid)
                    crow = c.execute('SELECT name FROM classes WHERE id=?', (cid,)).fetchone()
                    classes.append({'class_id': cid, 'class_name': crow['name'] if crow else '?'})
                return self.send(200, {'need_class': True, 'classes': classes})
            row = matches[0]
            tok = secrets.token_hex(24)
            cleanup_sessions(c)
            c.execute('INSERT INTO sessions(token, user_id, created_at) VALUES(?,?,?)',
                      (tok, row['id'], int(time.time())))
            touch_login(c, row['id'])
            c.commit()
            cookie = 'sid=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax' % (tok, SESSION_MAX_AGE)
            return self.send(200, self._me_payload(dict(row)), cookie=cookie)
        finally:
            c.close()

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
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        rows = c.execute('''SELECT u.id, u.name, u.login, u.class_id, cl.name as class_name
                             FROM users u JOIN classes cl ON cl.id=u.class_id
                             WHERE u.role='teacher' AND u.active=1 ORDER BY u.name''').fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_school_stats(self):
        """Direktor/boshqaruvchi uchun: butun maktab bo'yicha umumiy statistika."""
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        score_map = {'keldi': 1.0, 'kech': 0.5, 'kelmadi': 0.0}
        classes = c.execute('''SELECT cl.id, cl.name, u.name as teacher_name
                                FROM classes cl LEFT JOIN users u ON u.class_id=cl.id AND u.role='teacher'
                                ORDER BY cl.name''').fetchall()
        class_rows = []
        total_students = 0
        all_att_scores = []
        all_grades = []
        for cl in classes:
            scount = c.execute('SELECT COUNT(*) n FROM students WHERE class_id=? AND active=1',
                                (cl['id'],)).fetchone()['n']
            total_students += scount
            att = c.execute('''SELECT a.status FROM attendance a JOIN students s ON s.id=a.student_id
                                WHERE s.class_id=?''', (cl['id'],)).fetchall()
            scores = [score_map.get(a['status'], 0.0) for a in att]
            all_att_scores.extend(scores)
            att_pct = round(100.0 * sum(scores) / len(scores), 1) if scores else None
            grades = c.execute('''SELECT g.value FROM grades g JOIN students s ON s.id=g.student_id
                                   WHERE s.class_id=?''', (cl['id'],)).fetchall()
            gvals = [g['value'] for g in grades]
            all_grades.extend(gvals)
            avg_grade = round(sum(gvals) / len(gvals), 2) if gvals else None
            class_rows.append({'id': cl['id'], 'name': cl['name'], 'teacher_name': cl['teacher_name'],
                                'students_count': scount, 'attendance_pct': att_pct, 'avg_grade': avg_grade})
        teachers_count = c.execute(
            "SELECT COUNT(*) n FROM users WHERE role='teacher' AND active=1").fetchone()['n']
        directors_count = c.execute(
            "SELECT COUNT(*) n FROM users WHERE role='director' AND active=1").fetchone()['n']
        c.close()
        overall_att = round(100.0 * sum(all_att_scores) / len(all_att_scores), 1) if all_att_scores else None
        overall_grade = round(sum(all_grades) / len(all_grades), 2) if all_grades else None
        return self.send(200, {
            'classes_count': len(classes), 'teachers_count': teachers_count,
            'directors_count': directors_count, 'students_count': total_students,
            'overall_attendance_pct': overall_att, 'overall_avg_grade': overall_grade,
            'classes': class_rows,
        })

    def api_teacher_add(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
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
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        uid = b.get('user_id')
        c = db()
        c.execute("UPDATE users SET active=0 WHERE id=? AND role='teacher'", (uid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_directors(self):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        c = db()
        rows = c.execute("SELECT id, name, login FROM users WHERE role='director' AND active=1 "
                          "ORDER BY name").fetchall()
        c.close()
        return self.send(200, {'list': [dict(r) for r in rows]})

    def api_director_add(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        name = str(b.get('full_name', '')).strip()
        if not name:
            return self.send(400, {'error': "Ism-familiyani kiriting."})
        with LOCK:
            info = add_director(name)
        return self.send(200, info)

    def api_director_delete(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        uid = b.get('user_id')
        c = db()
        c.execute("UPDATE users SET active=0 WHERE id=? AND role='director'", (uid,))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_teacher_rename(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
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
        if not me or me['role'] not in ADMIN_ROLES:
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

    def api_class_add(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        name = str(b.get('name', '')).strip()
        if not name:
            return self.send(400, {'error': "Sinf nomini kiriting."})
        with LOCK:
            try:
                info = add_class(name)
            except ValueError as e:
                return self.send(400, {'error': str(e)})
        return self.send(200, info)

    def api_class_delete(self, b):
        me = self.auth()
        if not me or me['role'] not in ADMIN_ROLES:
            return self.send(403, {'error': "Faqat boshqaruvchi uchun."})
        class_id = b.get('class_id')
        c = db()
        has_teacher = c.execute("SELECT 1 FROM users WHERE class_id=? AND role='teacher' AND active=1",
                                 (class_id,)).fetchone()
        has_students = c.execute('SELECT 1 FROM students WHERE class_id=? AND active=1', (class_id,)).fetchone()
        if has_teacher or has_students:
            c.close()
            return self.send(400, {'error': "Bu sinfda o'qituvchi yoki o'quvchi bor, avval ularni o'chiring."})
        c.execute('DELETE FROM classes WHERE id=?', (class_id,))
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
        if not me or me['role'] not in ADMIN_ROLES:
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
        return self.send(200, {'student_id': info['student_id'], 'full_name': info['full_name']})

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
        subj = c.execute('SELECT name FROM subjects WHERE id=?', (subid,)).fetchone()
        notify_student_users(c, sid, "Yangi baho qo'yildi",
                              '%s — %d baho' % (subj['name'] if subj else '', val), '/')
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
            status_label = {'keldi': 'Keldi', 'kelmadi': 'Kelmadi', 'kech': 'Kechikdi'}.get(status, status)
            notify_student_users(c, sid, 'Davomat belgilandi', '%s — %s' % (date, status_label), '/')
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
        notify_class_users(c, me['class_id'], 'Yangi uyga vazifa', text[:120], '/', exclude_user_id=me['id'])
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
        notify_class_users(c, me['class_id'], "Yangi e'lon", text[:120], '/', exclude_user_id=me['id'])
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
        if me['role'] in ADMIN_ROLES:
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
        if me['role'] in ADMIN_ROLES:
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
        if me['role'] in ADMIN_ROLES:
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
        notify_class_users(c, class_id, 'Yangi kutubxona fayli', title[:120], '/', exclude_user_id=me['id'])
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
        if me['role'] in ADMIN_ROLES:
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
        notify_class_users(c, class_id, 'Yangi video dars', title[:120], '/', exclude_user_id=me['id'])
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
        notify_class_users(c, class_id, 'Yangi xabar: ' + me['name'], text[:120], '/', exclude_user_id=me['id'])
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
        if me['role'] in ADMIN_ROLES:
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

    def api_schedule_pdf(self, q):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] in ADMIN_ROLES:
            class_id = q.get('class_id')
            if not class_id:
                c.close()
                return self.send(400, {'error': "class_id kerak."})
            class_id = int(class_id)
        else:
            class_id = self.my_class_id(me, c)
        if not class_id:
            c.close()
            return self.send(400, {'error': "Sinf topilmagan."})
        cls = c.execute('SELECT name FROM classes WHERE id=?', (class_id,)).fetchone()
        rows = c.execute('''SELECT sc.weekday, sc.period_order, sub.name as subject_name
                             FROM schedule sc LEFT JOIN subjects sub ON sub.id=sc.subject_id
                             WHERE sc.class_id=? ORDER BY sc.weekday, sc.period_order''', (class_id,)).fetchall()
        c.close()
        by_day = {}
        max_period = 0
        for r in rows:
            by_day.setdefault(r['weekday'], {})[r['period_order']] = r['subject_name'] or ''
            max_period = max(max_period, r['period_order'])
        max_period = max(max_period, 1)
        headers = ['Kun'] + ['%d-dars' % i for i in range(1, max_period + 1)]
        out_rows = []
        for wd in range(7):
            if wd not in by_day:
                continue
            day_map = by_day[wd]
            out_rows.append([WEEKDAY_NAMES[wd]] + [day_map.get(i, '') for i in range(1, max_period + 1)])
        if not out_rows:
            out_rows = [['Hali dars jadvali kiritilmagan'] + [''] * max_period]
        day_w = max([len('Kun')] + [len(r[0]) for r in out_rows]) + 1
        subj_w = max([len('N-dars')] + [len(cell) for r in out_rows for cell in r[1:]]) + 1
        subj_w = min(subj_w, max(6, (90 - day_w) // max_period))
        col_widths = [day_w] + [subj_w] * max_period
        title = 'Dars jadvali: ' + (cls['name'] if cls else '')
        pdf_bytes = build_simple_pdf(title, headers, out_rows, col_widths=col_widths)
        fname = 'dars_jadvali.pdf'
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
        if me['role'] in ADMIN_ROLES:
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
        if me['role'] in ADMIN_ROLES:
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
        if me['role'] in ADMIN_ROLES:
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
        if not me or me['role'] not in ADMIN_ROLES:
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
        if not me or me['role'] not in ADMIN_ROLES:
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
        if not me or me['role'] not in ADMIN_ROLES:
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
        if me['role'] in ADMIN_ROLES:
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
            crow = c.execute('SELECT name FROM classes WHERE id=?', (me['class_id'],)).fetchone()
            out['class_name'] = crow['name'] if crow else None
            out['photo'] = get_setting(c, 'photo:teacher:%d' % me['id'])
            wd = today_weekday()
            sch_rows = c.execute('''SELECT sc.period_order, sub.name as subject_name FROM schedule sc
                                     LEFT JOIN subjects sub ON sub.id=sc.subject_id
                                     WHERE sc.class_id=? AND sc.weekday=? ORDER BY sc.period_order''',
                                  (me['class_id'], wd)).fetchall()
            out['today_lessons'] = [dict(r) for r in sch_rows]
            att_rows = c.execute('''SELECT a.status FROM attendance a
                                     JOIN students s ON s.id=a.student_id
                                     WHERE s.class_id=? AND a.date=?''', (me['class_id'], today())).fetchall()
            counts = {'keldi': 0, 'kech': 0, 'kelmadi': 0}
            for r in att_rows:
                if r['status'] in counts:
                    counts[r['status']] += 1
            marked = sum(counts.values())
            out['attendance_today'] = {
                'keldi': counts['keldi'], 'kech': counts['kech'], 'kelmadi': counts['kelmadi'],
                'marked': marked, 'total': out['students_count'],
                'pct': round(100.0 * (counts['keldi'] + 0.5 * counts['kech']) / marked, 1) if marked else None
            }
            # So'nggi faoliyat - haqiqiy ma'lumotlardan (vazifa, baho, e'lon)
            activity = []
            for r in c.execute('''SELECT text, created_at FROM homework WHERE class_id=?
                                   ORDER BY created_at DESC LIMIT 3''', (me['class_id'],)).fetchall():
                activity.append({'kind': 'homework', 'text': "Uy vazifasi berildi: " + (r['text'] or '')[:60],
                                  'at': r['created_at'] or 0})
            for r in c.execute('''SELECT g.created_at, sub.name as subject_name FROM grades g
                                   JOIN students s ON s.id=g.student_id
                                   JOIN subjects sub ON sub.id=g.subject_id
                                   WHERE s.class_id=? ORDER BY g.created_at DESC LIMIT 3''',
                                (me['class_id'],)).fetchall():
                activity.append({'kind': 'grade', 'text': "Baho kiritildi: " + (r['subject_name'] or ''),
                                  'at': r['created_at'] or 0})
            for r in c.execute('''SELECT text, created_at FROM announcements WHERE class_id=?
                                   ORDER BY created_at DESC LIMIT 3''', (me['class_id'],)).fetchall():
                activity.append({'kind': 'news', 'text': "E'lon: " + (r['text'] or '')[:60],
                                  'at': r['created_at'] or 0})
            activity.sort(key=lambda a: a['at'], reverse=True)
            out['recent_activity'] = activity[:5]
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
            att = c.execute('SELECT status FROM attendance WHERE student_id=?', (me['student_id'],)).fetchall()
            if att:
                score_map = {'keldi': 1.0, 'kech': 0.5, 'kelmadi': 0.0}
                out['attendance_pct'] = round(100.0 * sum(score_map.get(a['status'], 0.0) for a in att) / len(att), 1)
            else:
                out['attendance_pct'] = 100.0
            out['photo'] = get_setting(c, 'photo:%d' % me['student_id'])
        c.close()
        return self.send(200, out)

    def api_student_photo_set(self, b):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        c = db()
        if me['role'] in ('student', 'parent'):
            student_id = me['student_id']
            if not student_id:
                c.close()
                return self.send(400, {'error': "O'quvchi topilmagan."})
        elif me['role'] in ('teacher', 'admin'):
            student_id = b.get('student_id')
            if not student_id:
                c.close()
                return self.send(400, {'error': "student_id kerak."})
            student_id = int(student_id)
            srow = c.execute('SELECT class_id FROM students WHERE id=? AND active=1', (student_id,)).fetchone()
            if not srow:
                c.close()
                return self.send(404, {'error': "O'quvchi topilmadi."})
            if me['role'] == 'teacher' and srow['class_id'] != me['class_id']:
                c.close()
                return self.send(403, {'error': "Ruxsat yo'q."})
        else:
            c.close()
            return self.send(403, {'error': "Ruxsat yo'q."})
        b64 = b.get('content_base64')
        mime = str(b.get('mime') or 'image/jpeg')
        if not b64:
            c.close()
            return self.send(400, {'error': "Rasm kerak."})
        try:
            raw = base64.b64decode(b64)
        except Exception:
            c.close()
            return self.send(400, {'error': "Rasm formati noto'g'ri."})
        if len(raw) > 5_000_000:
            c.close()
            return self.send(400, {'error': "Rasm hajmi juda katta (5MB dan oshmasin)."})
        if not mime.startswith('image/'):
            mime = 'image/jpeg'
        set_setting(c, 'photo:%d' % student_id, 'data:%s;base64,%s' % (mime, b64))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})

    def api_me_photo_set(self, b):
        me = self.auth()
        if not me:
            return self.send(401, {'error': "Tizimga kiring."})
        b64 = b.get('content_base64')
        mime = str(b.get('mime') or 'image/jpeg')
        if not b64:
            return self.send(400, {'error': "Rasm kerak."})
        try:
            raw = base64.b64decode(b64)
        except Exception:
            return self.send(400, {'error': "Rasm formati noto'g'ri."})
        if len(raw) > 5_000_000:
            return self.send(400, {'error': "Rasm hajmi juda katta (5MB dan oshmasin)."})
        if not mime.startswith('image/'):
            mime = 'image/jpeg'
        c = db()
        set_setting(c, 'photo:teacher:%d' % me['id'], 'data:%s;base64,%s' % (mime, b64))
        c.commit()
        c.close()
        return self.send(200, {'ok': True})


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    db().close()
    created_admin = create_admin_if_missing()
    if created_admin:
        print("Birinchi marta ishga tushdi. Boshqaruvchi hisobi yaratildi.")
        print("Kirish ekranida \"Xodimman\" tugmasini bosib, \"Boshqaruvchi\" deb ism yozib kiring (parol kerak emas).")
    # Eski versiyada o'qituvchi/boshqaruvchida PIN bo'lgan - endi hammaga
    # faqat ism-familiya bilan (parolsiz) kirish, shuning uchun saqlangan
    # PIN'larni tozalaymiz.
    _c = db()
    _c.execute("UPDATE users SET pin_hash=NULL, salt=NULL WHERE role IN ('teacher','admin') AND pin_hash IS NOT NULL")
    _c.commit()
    _c.close()
    threading.Thread(target=due_date_scheduler, daemon=True).start()
    print('kundalik ishga tushdi, port %d' % PORT, flush=True)
    S(('0.0.0.0', PORT), H).serve_forever()
