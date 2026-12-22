#!/usr/bin/env python3
"""Fayz CRM: Toza Gilam ilovasidan (Buxoro shahar) kelgan zakazlarni qabul qilish.

Nima qiladi:
  - Fayz CRM ga /api/ext/order (zakaz qabul qiladi) va /api/ext/status (holatni beradi) qo'shadi. Ikkalasi ham maxfiy kalit bilan.
  - Kalitni o'zi yaratadi va xuddi shu serverdagi Toza Gilam CRM ga yozib qo'yadi (qo'lda ko'chirish kerak emas).
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Avval zaxira nusxa oladi. Yangi versiya ishga tushmasa, eski fayllarni qaytaradi.
"""
import json, os, py_compile, secrets, shutil, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.request

D = os.environ.get('FAYZ_DIR', '/opt/fayz-crm')
DATA = os.environ.get('FAYZ_DATA', '/var/lib/fayz-crm')
TOZA_DB = os.environ.get('TOZA_DB', '/var/lib/gilam-crm/crm.db')
SVC = os.environ.get('FAYZ_SVC', 'fayz-crm')
PORT = os.environ.get('FAYZ_PORT', '8088')
TEST = bool(os.environ.get('GILAM_TEST'))

MODULE = r'''"""Fayz CRM: Toza Gilam ilovasidan kelgan zakazlar (maxfiy kalit bilan)."""
import hmac, json, secrets, sys, time


def reply(h, code, obj):
    b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    h.send_response(code)
    h.send_header('Content-Type', 'application/json; charset=utf-8')
    h.send_header('Content-Length', str(len(b)))
    h.send_header('Cache-Control', 'no-store')
    h.end_headers()
    h.wfile.write(b)


def clean(v, n):
    return ' '.join(str(v or '').replace('<', '').replace('>', '').split())[:n]


def handle(srv, h, path):
    key = ''
    try:
        with srv.LOCK:
            key = srv.meta('ext_key') or ''
    except Exception:
        pass
    got = h.headers.get('X-Ext-Key') or ''
    if not key or not hmac.compare_digest(got.encode(), key.encode()):
        h.close_connection = True
        return reply(h, 401, {'error': 'auth'})
    try:
        n = int(h.headers.get('Content-Length') or 0)
        d = json.loads(h.rfile.read(n).decode('utf-8')) if 0 < n <= 65536 else None
        assert isinstance(d, dict)
    except Exception:
        return reply(h, 400, {'error': 'bad'})
    try:
        if path == '/api/ext/order':
            return order(srv, h, d)
        if path == '/api/ext/status':
            return status(srv, h, d)
    except Exception as e:
        sys.stderr.write('fayz_ext: %r\n' % (e,))
        return reply(h, 500, {'error': 'server'})
    return reply(h, 404, {'error': 'notfound'})


def find(srv, ak):
    for p, x in srv.DB.execute("SELECT path,data FROM docs WHERE coll='orders' AND data LIKE ?", ('%' + ak + '%',)).fetchall():
        o = json.loads(x)
        if o.get('appKey') == ak:
            return p, o
    return None, None


def order(srv, h, d):
    ak = clean(d.get('appKey'), 60)
    digits = ''.join(c for c in str(d.get('phone') or '') if c.isdigit())
    name, addr = clean(d.get('name'), 60), clean(d.get('address'), 200)
    if len(ak) < 20 or not digits or not name or not addr:
        return reply(h, 400, {'error': 'fields'})
    now = int(time.time() * 1000)
    with srv.LOCK:
        p, o = find(srv, ak)
        if o:  # takror yuborilsa, yangisi ochilmaydi
            return reply(h, 200, {'ok': True, 'no': o.get('no'), 'dup': True})
        nums = [int(x['no']) for x in (json.loads(r[0]) for r in srv.DB.execute("SELECT data FROM docs WHERE coll='orders'")) if str(x.get('no', '')).isdigit()]
        no = (max(nums) if nums else 0) + 1
        note = 'Toza Gilam ilovasi (Buxoro)'
        if clean(d.get('note'), 900):
            note += '. ' + clean(d.get('note'), 900).replace('Mobil ilova orqali', '').strip(' .')
        o = {'no': no, 'name': name, 'phone': '+' + digits, 'phoneKey': digits, 'address': addr, 'note': note, 'items': [], 'total': 0,
             'status': 'new', 'paid': False, 'pickup': True, 'createdAt': now, 'by': 'app', 'byName': 'Mobil ilova',
             'log': [{'t': now, 'by': 'Mobil ilova', 'st': 'new'}], 'appKey': ak}
        try:
            pc = int(d.get('disc') or 0)
            if 0 < pc <= 50:
                o['disc'], o['discM'] = pc, 1
        except Exception:
            pass
        try:
            g = d.get('geo')
            if isinstance(g, list) and len(g) == 2:
                o['geo'] = [round(float(g[0]), 5), round(float(g[1]), 5)]
        except Exception:
            pass
        if o.get('geo'):
            o['locs'] = [{'t': now, 'by': 'Mijoz (ilova)', 'v': '%s, %s' % (o['geo'][0], o['geo'][1])}]
        srv.put_doc('orders/app' + secrets.token_hex(8), o)
        if srv.get_doc('clients/' + digits) is None:
            srv.put_doc('clients/' + digits, {'name': name, 'phone': '+' + digits, 'address': addr, 'updatedAt': now})
    try:
        srv.BOT.staff_event(None, o)
    except Exception as e:
        sys.stderr.write('fayz_ext bot: %r\n' % (e,))
    try:
        with srv.LOCK:
            if hasattr(srv, 'push_event'):
                srv.push_event(None, o, None)
    except Exception as e:
        sys.stderr.write('fayz_ext push: %r\n' % (e,))
    return reply(h, 200, {'ok': True, 'no': no})


def status(srv, h, d):
    ks = d.get('keys')
    out = {}
    with srv.LOCK:
        for k in [x for x in (ks if isinstance(ks, list) else [])[:40] if isinstance(x, str) and len(x) >= 20]:
            p, o = find(srv, k)
            if o:
                out[k] = {x: o[x] for x in ('status', 'pickup', 'items', 'total', 'paid', 'no', 'pays', 'col') if x in o}
    return reply(h, 200, {'ok': True, 'orders': out})
'''

POST = "    def do_POST(self):\n        u = urlparse(self.path)\n"
HOOK = ("        if u.path.startswith('/api/ext/'):  # fayz-ext-v1\n"
        "            import fayz_ext\n"
        "            return fayz_ext.handle(sys.modules[__name__], self, u.path)\n")


def patch_server(t):
    if '# fayz-ext-v1' in t:
        return t
    if t.count(POST) != 1:
        sys.exit("Mos kelmadi (server.py, do_POST) - hech narsa o'zgarmadi.")
    return t.replace(POST, POST + HOOK)


def healthy():
    subprocess.run(['systemctl', 'restart', SVC])
    for _ in range(12):
        time.sleep(1)
        try:
            urllib.request.urlopen('http://127.0.0.1:%s/' % PORT, timeout=5)
            try:
                urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%s/api/ext/status' % PORT, b'{}', {'X-Ext-Key': 'x'}), timeout=5)
            except urllib.error.HTTPError as e:
                if e.code != 401:
                    continue
            return True
        except Exception:
            pass
    return False


def db_set(path, k, v):
    c = sqlite3.connect(path, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.execute('INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, v))
    c.commit()
    c.close()


def db_get(path, k):
    try:
        c = sqlite3.connect(path, timeout=30)
        r = c.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
        c.close()
        return r[0] if r else None
    except Exception:
        return None


def main():
    files = {n: os.path.join(D, n) for n in ('server.py', 'fayz_ext.py')}
    src = open(files['server.py'], encoding='utf-8', newline='').read()
    new = {'server.py': patch_server(src), 'fayz_ext.py': MODULE}
    with tempfile.TemporaryDirectory() as tmp:
        for n in new:
            p = os.path.join(tmp, n)
            open(p, 'w', encoding='utf-8').write(new[n])
            try:
                py_compile.compile(p, doraise=True)
            except Exception as e:
                sys.exit("Xato: %s yaroqsiz (%s) - hech narsa o'zgarmadi." % (n, e))
    stamp = time.strftime('%m%d-%H%M%S')
    had = {n: os.path.exists(p) for n, p in files.items()}
    for n, p in files.items():
        if had[n]:
            shutil.copy2(p, p + '.bak-' + stamp)
    for n, p in files.items():
        open(p, 'w', encoding='utf-8', newline='').write(new[n])
    os.chmod(files['fayz_ext.py'], 0o644)
    if TEST:
        print('TEST: fayllar yozildi.')
        return
    key = db_get(os.path.join(DATA, 'crm.db'), 'ext_key') or secrets.token_urlsafe(32)
    db_set(os.path.join(DATA, 'crm.db'), 'ext_key', key)
    if healthy():
        if os.path.exists(TOZA_DB):
            db_set(TOZA_DB, 'app_fwd', json.dumps({'u': 'http://127.0.0.1:%s' % PORT, 'k': key}))
            print("Tayyor: Buxoro zakazlari endi Fayz CRM ga yo'naltiriladi (Toza Gilam bilan bog'landi).")
        else:
            print("Tayyor: Fayz CRM zakaz qabul qiladi. Toza Gilam bazasi topilmadi, bog'lanmadi.")
    else:
        for n, p in files.items():
            if had[n]:
                shutil.copy2(p + '.bak-' + stamp, p)
        if not had['fayz_ext.py']:
            os.remove(files['fayz_ext.py'])
        subprocess.run(['systemctl', 'restart', SVC])
        print("Xato: yangi versiya ishga tushmadi, eski fayllar qaytarildi.")


main()
