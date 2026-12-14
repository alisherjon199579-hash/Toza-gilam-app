#!/usr/bin/env python3
"""Toza Gilam CRM: mijoz ilovasidan kelgan buyurtmani CRM va botga ulaydi.

  POST /api/public/order   yangi buyurtma ("Olinishi kerak" bo'limiga, xodimlarga bot xabari va bildirishnoma)
  POST /api/public/status  ilova o'zi yuborgan buyurtmalar holati (faqat maxfiy kalit bo'yicha)

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Avval zaxira nusxa oladi. Yangi versiya ishga tushmasa, eski fayllarni qaytaradi.
"""
import os, py_compile, shutil, subprocess, sys, tempfile, time, urllib.request

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))

MODULE = r'''"""Mijoz ilovasi uchun ochiq so'rovlar. Loginsiz, shuning uchun qat'iy cheklangan."""
import json, re, secrets, sys, time

HITS = {}
CORS = [('Access-Control-Allow-Origin', '*')]
MAX = 4096


def limit(key, n, sec):
    now = time.time()
    q = [t for t in HITS.get(key, []) if now - t < sec]
    ok = len(q) < n
    if ok:
        q.append(now)
    HITS[key] = q
    return ok


def clean(v, n):
    return re.sub(r'[\x00-\x1f\x7f<>]+', ' ', str(v or '')).strip()[:n]


def reply(h, code, obj):
    return h.send(code, obj, extra=CORS)


def handle(srv, h, path):
    try:
        n = int(h.headers.get('Content-Length') or 0)
    except ValueError:
        n = 0
    if n <= 0 or n > MAX:
        h.close_connection = True
        return reply(h, 400, {'error': 'bad'})
    try:
        d = json.loads(h.rfile.read(n).decode('utf-8'))
        assert isinstance(d, dict)
    except Exception:
        return reply(h, 400, {'error': 'bad'})
    try:
        if path == '/api/public/order':
            return order(srv, h, d)
        if path == '/api/public/status':
            return status(srv, h, d)
        return reply(h, 404, {'error': 'notfound'})
    except Exception as e:
        sys.stderr.write('app_order: %r\n' % (e,))
        return reply(h, 500, {'error': 'server'})


def all_orders(srv):
    return [json.loads(x) for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll='orders'")]


def order(srv, h, d):
    digits = re.sub(r'\D', '', str(d.get('phone') or ''))
    if len(digits) == 9:
        digits = '998' + digits
    name, addr = clean(d.get('name'), 60), clean(d.get('address'), 200)
    if not re.match(r'^998\d{9}$', digits) or not name or not addr:
        return reply(h, 400, {'error': 'fields'})
    now = int(time.time() * 1000)
    num = lambda o: int(o['no']) if str(o.get('no', '')).isdigit() else 0
    p9 = digits[-9:]
    with srv.LOCK:
        rows = all_orders(srv)
        for o in rows:
            if (o.get('pickup') is True and o.get('status') == 'new'
                    and re.sub(r'\D', '', str(o.get('phoneKey') or o.get('phone') or ''))[-9:] == p9):
                return reply(h, 200, {'ok': True, 'dup': True})
        if not limit('ip:' + h.ip(), 5, 3600) or not limit('all', 200, 86400):
            return reply(h, 429, {'error': 'limit'})
        no = (num(max(rows, key=lambda o: o.get('createdAt') or 0)) if rows else 0) + 1
        used = {num(o) for o in rows}
        while no in used:
            no += 1
        note = 'Mobil ilova orqali'
        for part in (clean(d.get('items'), 300), clean(d.get('note'), 200)):
            if part:
                note += '. ' + part
        key = secrets.token_urlsafe(18)
        o = {'no': no, 'name': name, 'phone': '+' + digits, 'phoneKey': digits, 'address': addr, 'note': note, 'items': [], 'total': 0,
             'status': 'new', 'paid': False, 'pickup': True, 'createdAt': now, 'by': 'app', 'byName': 'Mobil ilova',
             'log': [{'t': now, 'by': 'Mobil ilova', 'st': 'new'}], 'appKey': key}
        srv.put_doc('orders/app' + secrets.token_hex(8), o)
        if srv.get_doc('clients/' + digits) is None:
            srv.put_doc('clients/' + digits, {'name': name, 'phone': '+' + digits, 'address': addr, 'updatedAt': now})
    try:
        srv.BOT.staff_event(None, o)
    except Exception as e:
        sys.stderr.write('app_order bot: %r\n' % (e,))
    try:
        with srv.LOCK:
            srv.push_event(None, o, None)
    except Exception as e:
        sys.stderr.write('app_order push: %r\n' % (e,))
    return reply(h, 200, {'ok': True, 'no': no, 'key': key})


def status(srv, h, d):
    if not limit('st:' + h.ip(), 60, 600):
        return reply(h, 429, {'error': 'limit'})
    keys = {k for k in (d.get('keys') or [])[:30] if isinstance(k, str) and len(k) >= 20}
    out = {}
    if keys:
        with srv.LOCK:
            rows = all_orders(srv)
        for o in rows:
            if o.get('appKey') in keys:
                st = o.get('status')
                out[o['appKey']] = {'st': 'wait' if o.get('pickup') is True and st == 'new' else st, 'no': o.get('no'), 'total': o.get('total') or 0}
    return reply(h, 200, {'ok': True, 'orders': out})
'''

OLD = ("    def do_POST(self):\n"
       "        u = urlparse(self.path)\n"
       "        try:\n"
       "            d = self.body()\n")
NEW = ("    def do_POST(self):\n"
       "        u = urlparse(self.path)\n"
       "        if u.path.startswith('/api/public/'):  # app-order-v1\n"
       "            import app_order\n"
       "            return app_order.handle(sys.modules[__name__], self, u.path)\n"
       "        try:\n"
       "            d = self.body()\n")


def healthy():
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    for _ in range(12):
        time.sleep(1)
        try:
            urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%s/api/public/status' % PORT, b'{"keys":[]}'), timeout=5)
            return True
        except Exception:
            pass
    return False


def main():
    sp, mp = os.path.join(D, 'server.py'), os.path.join(D, 'app_order.py')
    t = open(sp, encoding='utf-8').read()
    done = '# app-order-v1' in t
    if not done and t.count(OLD) != 1:
        sys.exit("Mos kelmadi (server.py, do_POST) - hech narsa o'zgarmadi.")
    new_t = t if done else t.replace(OLD, NEW)
    with tempfile.TemporaryDirectory() as tmp:
        for name, src in (('server.py', new_t), ('app_order.py', MODULE)):
            p = os.path.join(tmp, name)
            open(p, 'w', encoding='utf-8').write(src)
            try:
                py_compile.compile(p, doraise=True)
            except Exception as e:
                sys.exit("Xato: %s yaroqsiz (%s) - hech narsa o'zgarmadi." % (name, e))
    stamp = time.strftime('%m%d-%H%M%S')
    had = os.path.exists(mp)
    shutil.copy2(sp, sp + '.bak-' + stamp)
    if had:
        shutil.copy2(mp, mp + '.bak-' + stamp)
    open(mp, 'w', encoding='utf-8').write(MODULE)
    os.chmod(mp, 0o644)
    open(sp, 'w', encoding='utf-8').write(new_t)
    if TEST:
        print('TEST: fayllar yozildi.')
        return
    if healthy():
        print("Tayyor: ilova buyurtmalari endi CRM va botga tushadi.")
    else:
        shutil.copy2(sp + '.bak-' + stamp, sp)
        if had:
            shutil.copy2(mp + '.bak-' + stamp, mp)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        print("Xato: yangi versiya ishga tushmadi, eski fayllar qaytarildi.")


main()
