#!/usr/bin/env python3
"""Toza Gilam CRM: mijoz ilovasi buyurtmalari + ilova admin paneli (/ilova-admin).

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
install-app-order.py o'rniga ham ishlaydi (u o'rnatilgan bo'lsa ham, bo'lmasa ham).
Avval zaxira nusxa oladi. Yangi versiya ishga tushmasa, eski fayllarni qaytaradi.
"""
import os, py_compile, shutil, subprocess, sys, tempfile, time, urllib.request

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))

MODULE = r'''"""Mijoz ilovasi: ochiq so'rovlar (/api/public/) va rahbar paneli (/ilova-admin, /api/appadmin/)."""
import base64, json, re, secrets, sys, threading, time

HITS = {}
CORS = [('Access-Control-Allow-Origin', '*')]
TZ = 5 * 3600


def svc(i, n, p, u='ta', d='1 dona', img=None, sizes=None):
    return {'id': i, 'n': n, 'd': d, 'p': p, 'u': u, 'img': i if img is None else img, 'sizes': sizes or [], 'on': True}


DEFAULT = {
    'bonusOn': True, 'bonus': 50000, 'bonusMin': 100000,
    'phone': '+998938418900', 'hours': '08:00–21:00', 'days': '6–7', 'areas': ['Gijduvon', 'Uchquduq'], 'branches': {}, 'defArea': '',
    'refOn': True, 'refBonus': 20000, 'refMax': 20,
    'promos': [{'title': 'Yangi yil aksiyasi!', 'big': '10–30% chegirma', 'text': 'Barcha xizmatlarimizda!', 'pct': 0, 'on': True}],
    'services': [
        svc('gilam', 'Gilam', 12000, 'm²', '1 m² uchun'), svc('adyol', 'Adyol', 60000), svc('korpa', "Ko'rpa", 70000, img='adyol'),
        svc('korpacha', "Ko'rpacha", 40000, sizes=[['2 m', 40000], ['2,5 m', 45000], ['3 m', 50000]]), svc('yostiq', 'Yostiq', 30000),
        svc('mebel', 'Mebel yuvish', 0, d='xizmat'), svc('parda', 'Parda yuvish', 0, d='xizmat'),
        svc('fasad', 'Fasad yuvish', 0, d='xizmat'), svc('bruschatka', 'Bruschatka yuvish', 0, d='xizmat')],
}


def clean(v, n):
    return re.sub(r'[\x00-\x1f\x7f<>"`\\]+', ' ', str(v if v is not None else '')).strip()[:n]


def money(v, hi=100000000):
    try:
        return max(0, min(hi, int(float(v))))
    except Exception:
        return 0


def limit(key, n, sec):
    now = time.time()
    if len(HITS) > 20000:
        HITS.clear()
    q = [t for t in HITS.get(key, []) if now - t < sec]
    ok = len(q) < n
    if ok:
        q.append(now)
    HITS[key] = q
    return ok


def reply(h, code, obj):
    return h.send(code, obj, extra=CORS)


def phone998(v):
    d = re.sub(r'\D', '', str(v or ''))
    if len(d) == 9:
        d = '998' + d
    return d if re.match(r'^998\d{9}$', d) else ''


def ensure(srv):
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_users(dev TEXT PRIMARY KEY, phone TEXT, name TEXT, area TEXT, lang TEXT, ver TEXT, first INTEGER, last INTEGER, opens INTEGER)')
    if 'addr' not in [r[1] for r in srv.DB.execute('PRAGMA table_info(app_users)').fetchall()]:
        srv.DB.execute("ALTER TABLE app_users ADD COLUMN addr TEXT DEFAULT ''")
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_bonus(phone TEXT PRIMARY KEY, sum INTEGER, ts INTEGER)')
    if not srv.DB.execute("SELECT 1 FROM sqlite_master WHERE name='app_dev'").fetchone():
        srv.DB.execute('CREATE TABLE app_dev(dev TEXT PRIMARY KEY, phone TEXT)')
        srv.DB.execute('INSERT OR IGNORE INTO app_dev SELECT dev,phone FROM app_users WHERE phone IN (SELECT phone FROM app_bonus)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_img(id INTEGER PRIMARY KEY, data BLOB)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_ref(phone TEXT PRIMARY KEY, inviter TEXT, ts INTEGER, paid INTEGER DEFAULT 0)')
    srv.DB.execute('CREATE INDEX IF NOT EXISTS app_ref_i ON app_ref(inviter)')


def config(srv):
    c = dict(DEFAULT)
    try:
        c.update(json.loads(srv.meta('app_cfg') or '{}'))
    except Exception:
        pass
    return c


def check_config(d):
    c = {'bonusOn': bool(d.get('bonusOn')), 'bonus': money(d.get('bonus'), 10000000), 'bonusMin': money(d.get('bonusMin')),
         'phone': '+' + (phone998(d.get('phone')) or DEFAULT['phone'][1:]), 'hours': clean(d.get('hours'), 30), 'days': clean(d.get('days'), 20),
         'areas': list(dict.fromkeys(a for a in (clean(x, 30) for x in (d.get('areas') or [])[:30]) if a)) or DEFAULT['areas'], 'promos': [], 'services': []}
    # filiallar: har bir hudud uchun o'z telefon raqami va manzili (ilovada hudud tanlanganda shu ko'rinadi)
    bd = d.get('branches') if isinstance(d.get('branches'), dict) else {}
    c['branches'] = {}
    for a in c['areas']:
        b = bd.get(a)
        if isinstance(b, dict):
            ph, ad = phone998(b.get('p')), clean(b.get('a'), 80)
            if ph or ad:
                c['branches'][a] = {'p': '+' + ph if ph else '', 'a': ad}
    da = clean(d.get('defArea'), 30)
    c['defArea'] = da if da in c['areas'] else ''
    # do'st taklif qilish
    c['refOn'] = bool(d.get('refOn', True))
    c['refBonus'] = money(d.get('refBonus'), 10000000)
    c['refMax'] = max(1, min(money(d.get('refMax')) or 20, 1000))
    for p in (d.get('promos') or [])[:10]:
        x = {'title': clean(p.get('title'), 60), 'big': clean(p.get('big'), 40), 'text': clean(p.get('text'), 200), 'pct': money(p.get('pct'), 90), 'on': bool(p.get('on'))}
        if x['title'] or x['big']:
            c['promos'].append(x)
    seen = set()
    for s in (d.get('services') or [])[:40]:
        name = clean(s.get('n'), 40)
        if not name:
            continue
        i = re.sub(r'[^a-z0-9]', '', str(s.get('id') or ''))[:20]
        if not i or i in seen:
            i = 'x' + secrets.token_hex(4)
        seen.add(i)
        sizes = [[clean(z[0], 12), money(z[1])] for z in (s.get('sizes') or [])[:6] if isinstance(z, list) and len(z) == 2 and clean(z[0], 12)]
        c['services'].append({'id': i, 'n': name, 'd': clean(s.get('d'), 30) or '1 dona', 'p': sizes[0][1] if sizes else money(s.get('p')),
                              'u': 'm²' if s.get('u') == 'm²' else 'ta', 'img': re.sub(r'[^a-z]', '', str(s.get('img') or ''))[:20], 'sizes': sizes, 'on': bool(s.get('on'))})
    return c


def news(srv):
    try:
        return json.loads(srv.meta('app_news') or '[]')
    except Exception:
        return []


def add_news(srv, title, text, ad=False, img=None):
    """Ilovani o'rnatganlarga bildirishnoma (ilova fonda tekshirib oladi)."""
    title, text = clean(title, 60), clean(text, 500)
    if not title and not img:
        return
    old = news(srv)
    nid = max([int(time.time() * 1000)] + [n['id'] + 1 for n in old])
    item = {'id': nid, 'title': title, 'text': text}
    if ad:
        item['ad'] = True
    if img:
        item['img'] = True
        srv.DB.execute('INSERT OR REPLACE INTO app_img(id,data) VALUES(?,?)', (nid, img))
    set_news(srv, ([item] + old)[:20])


def set_news(srv, items):
    srv.set_meta('app_news', json.dumps(items, ensure_ascii=False))
    keep = [n['id'] for n in items if n.get('img')]
    srv.DB.execute('DELETE FROM app_img WHERE id NOT IN (%s)' % ','.join('?' * len(keep)), keep) if keep else srv.DB.execute('DELETE FROM app_img')


def jpeg(v):
    """Panel yuborgan rasm (data:image/jpeg;base64,...) - tekshirib, baytga aylantiradi."""
    head = 'data:image/jpeg;base64,'
    if not isinstance(v, str) or not v.startswith(head) or len(v) > 900000:
        return None
    try:
        b = base64.b64decode(v[len(head):], validate=True)
    except Exception:
        return None
    return b if b[:3] == b'\xff\xd8\xff' else None


def image(srv, h, d):
    if not limit('img:' + h.ip(), 3000, 600):
        return reply(h, 429, {'error': 'limit'})
    with srv.LOCK:
        ensure(srv)
        r = srv.DB.execute('SELECT data FROM app_img WHERE id=?', (money(d.get('id'), 10**15),)).fetchone()
    if not r:
        return reply(h, 404, {'error': 'notfound'})
    return reply(h, 200, {'ok': True, 'img': 'data:image/jpeg;base64,' + base64.b64encode(r[0]).decode()})


def tg_send(srv, chats, admins, body, img):
    """Reklamani Telegram botdagi mijozlarga navbatga qo'yadi (rasm bir marta yuklanadi)."""
    try:
        photo = None
        if img:
            bot = sys.modules['bot']
            first = admins[0] if admins else chats[0]
            res = bot.call(srv.BOT.token(), 'sendPhoto', {'chat_id': str(first), 'caption': body[:1024]}, ('photo', 'reklama.jpg', img, 'image/jpeg'))
            photo = res['photo'][-1]['file_id']
            chats = [c for c in chats if c != first]
        report = admins[0] if admins else chats[0]
        srv.BOT.q.put(('bcast', chats, photo, body, report))
    except Exception as e:
        sys.stderr.write('reklama tg: %r\n' % (e,))
        for a in admins[:1]:
            srv.BOT.say(a, "Reklamani botdagi mijozlarga yuborib bo'lmadi. Qayta urinib ko'ring.")




def auto_news(srv, old, new):
    """Saqlashda nima yangilanganini aniqlab, bitta-bittadan xabar qiladi."""
    had = {(p['title'], p['big'], p['text'], p['pct']) for p in old['promos'] if p['on']}
    for p in new['promos']:
        if p['on'] and (p['title'], p['big'], p['text'], p['pct']) not in had:
            add_news(srv, p['title'] or p['big'], ' '.join(x for x in (p['big'] if p['title'] else '', p['text']) if x))
    before = {s['id']: s for s in old['services'] if s['on']}
    added = [s['n'] for s in new['services'] if s['on'] and s['id'] not in before]
    if added:
        add_news(srv, 'Yangi xizmat', ', '.join(added))
    if any(s['on'] and s['id'] in before and (s['p'], s['sizes']) != (before[s['id']]['p'], before[s['id']]['sizes']) for s in new['services']):
        add_news(srv, 'Narxlar yangilandi', "Yangi narxlarni ilovada ko'ring.")


def all_orders(srv):
    return [json.loads(x) for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll='orders'")]


def okey(o):
    return phone998(o.get('phoneKey') or o.get('phone'))


CACHE = {'key': None, 'map': {}}
SCACHE = {'key': None, 'map': {}}


def bonus_orders(srv, phone):
    """Shu nomerning bonusli zakazlari. Baza o'zgarmaguncha keshdan (har kirishda hamma zakaz o'qilmaydi)."""
    key = (srv.meta('epoch'), srv.meta('ver', 0))
    if CACHE['key'] != key:
        m = {}
        for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll='orders' AND data LIKE '%\"bonusSum\"%'"):
            o = json.loads(x)
            m.setdefault(okey(o), []).append(o)
        CACHE['key'], CACHE['map'] = key, m
    return CACHE['map'].get(phone, [])


def used_bonus(rows, phone):
    """Ishlatilgan yoki band qilingan bonus. Yetkazilgan, lekin summasi yetmagan zakazniki qaytadi."""
    total = 0
    for o in rows:
        b = o.get('bonusSum') or 0
        if not b or o.get('status') == 'cancelled' or okey(o) != phone:
            continue
        if o.get('status') == 'delivered':
            gross = sum((i.get('sum') or 0) for i in o.get('items') or [])
            gross = gross * (1 - (o.get('disc') or 0) / 100.0)
            if gross < (o.get('bonusMin') or 0) or gross <= 0:
                continue
        total += b
    return total


def grant(srv, phone, cfg, dev):
    """Boshlang'ich bonus: bir nomerga bir marta va bitta telefonga bitta nomer (nomer almashtirib yig'ib bo'lmaydi)."""
    if not (cfg['bonusOn'] and cfg['bonus'] and len(dev) >= 12):
        return
    if srv.DB.execute('SELECT 1 FROM app_bonus WHERE phone=?', (phone,)).fetchone():
        return
    r = srv.DB.execute('SELECT phone FROM app_dev WHERE dev=?', (dev,)).fetchone()
    if (r and r[0] != phone) or not limit('grant', 1000, 86400):
        return
    srv.DB.execute('INSERT OR IGNORE INTO app_dev(dev,phone) VALUES(?,?)', (dev, phone))
    srv.DB.execute('INSERT OR IGNORE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (phone, cfg['bonus'], int(time.time())))


REF_T = {}


def def_area(cfg):
    """Ilovaga birinchi kirganda ko'rinadigan hudud: rahbar tanlagan, bo'lmasa G'ijduvon, bo'lmasa birinchisi."""
    if cfg.get('defArea') in cfg['areas']:
        return cfg['defArea']
    for a in cfg['areas']:
        if re.match(r"^g['’`ʻʼ]?ijduvon", a.strip(), re.I):
            return a
    return cfg['areas'][0]


def ref_link(srv, phone, ref, cfg, now):
    """Do'st taklif qilgan: faqat ilovaga birinchi marta kirgan yangi nomer, taklif qilgan odam ilovada bo'lishi shart."""
    if not cfg['refOn'] or not cfg['refBonus'] or not ref or ref == phone:
        return
    if not srv.DB.execute('SELECT 1 FROM app_users WHERE phone=?', (ref,)).fetchone():
        return
    if srv.DB.execute('SELECT 1 FROM app_ref WHERE phone=?', (phone,)).fetchone():
        return
    if srv.DB.execute('SELECT COUNT(*) FROM app_ref WHERE inviter=?', (ref,)).fetchone()[0] >= cfg['refMax']:
        return
    srv.DB.execute('INSERT OR IGNORE INTO app_ref(phone,inviter,ts,paid) VALUES(?,?,?,0)', (phone, ref, now))


def ref_settle(srv, phone, cfg):
    """Do'stining zakazi yetkazilgan bo'lsa, taklif qilgan odamga bonus qo'shiladi (har do'st uchun bir marta)."""
    if not cfg['refOn'] or not cfg['refBonus']:
        return
    pend = srv.DB.execute('SELECT phone, ts FROM app_ref WHERE inviter=? AND paid=0', (phone,)).fetchall()
    if not pend:
        return
    now = time.time()
    if now - REF_T.get(phone, 0) < 300:
        return
    if len(REF_T) > 5000:
        REF_T.clear()
    REF_T[phone] = now
    for inv, ts in pend:
        for (raw,) in srv.DB.execute("SELECT data FROM docs WHERE coll='orders' AND data LIKE ?", ('%' + inv + '%',)).fetchall():
            o = json.loads(raw)
            if okey(o) == inv and o.get('status') == 'delivered' and (o.get('createdAt') or 0) >= ts \
                    and sum((i.get('sum') or 0) for i in o.get('items') or []) > 0:
                srv.DB.execute('UPDATE app_ref SET paid=1 WHERE phone=?', (inv,))
                if srv.DB.execute('UPDATE app_bonus SET sum=sum+? WHERE phone=?', (cfg['refBonus'], phone)).rowcount == 0:
                    srv.DB.execute('INSERT INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (phone, cfg['refBonus'], int(now)))
                break


def ref_stats(srv, phone, cfg):
    n, p = srv.DB.execute('SELECT COUNT(*), COALESCE(SUM(paid),0) FROM app_ref WHERE inviter=?', (phone,)).fetchone()
    return {'invited': n, 'paid': p, 'earned': p * cfg['refBonus']}


def clean_dev(v):
    return re.sub(r'[^A-Za-z0-9-]', '', str(v or ''))[:40]


def balance(srv, phone, rows):
    r = srv.DB.execute('SELECT sum FROM app_bonus WHERE phone=?', (phone,)).fetchone()
    return max(0, (r[0] if r else 0) - used_bonus(rows, phone))


def handle(srv, h, path):
    if path.startswith('/api/appadmin/'):
        return admin(srv, h, path)
    try:
        n = int(h.headers.get('Content-Length') or 0)
    except ValueError:
        n = 0
    if n <= 0 or n > 8192:
        h.close_connection = True
        return reply(h, 400, {'error': 'bad'})
    try:
        d = json.loads(h.rfile.read(n).decode('utf-8'))
        assert isinstance(d, dict)
    except Exception:
        return reply(h, 400, {'error': 'bad'})
    f = {'/api/public/order': order, '/api/public/status': status, '/api/public/hello': hello, '/api/public/img': image}.get(path)
    if not f:
        return reply(h, 404, {'error': 'notfound'})
    try:
        return f(srv, h, d)
    except Exception as e:
        sys.stderr.write('app_order: %r\n' % (e,))
        return reply(h, 500, {'error': 'server'})


def hello(srv, h, d):
    """Ilova har ochilganda: sozlamalarni beradi, ulangan mijozni yozib qo'yadi, bonusini qaytaradi."""
    bg = bool(d.get('bg'))  # ilova yopiq paytdagi tekshiruv: statistikaga qo'shilmaydi
    # mobil operatorlarda ko'p odam bitta IP'da bo'ladi, shuning uchun chegara keng
    if not limit(('bg:' if bg else 'hi:') + h.ip(), 1200 if bg else 300, 600):
        return reply(h, 429, {'error': 'limit'})
    phone = phone998(d.get('phone'))
    dev = clean_dev(d.get('device'))
    ref = phone998(d.get('ref'))
    now = int(time.time() * 1000)
    bal = 0
    refout = {}
    with srv.LOCK:
        ensure(srv)
        cfg = config(srv)
        if phone and len(dev) >= 12:
            row = (phone, clean(d.get('name'), 60), clean(d.get('area'), 30), clean(d.get('lang'), 4), clean(d.get('ver'), 12), now)
            addr = clean(d.get('addr'), 120)
            old = srv.DB.execute('SELECT 1 FROM app_users WHERE dev=?', (dev,)).fetchone()
            fresh = bool(ref) and not bg and not srv.DB.execute('SELECT 1 FROM app_users WHERE phone=?', (phone,)).fetchone() \
                and not srv.DB.execute('SELECT 1 FROM app_users WHERE dev=? AND phone=?', (dev, ref)).fetchone() \
                and not srv.DB.execute('SELECT 1 FROM app_dev WHERE dev=? AND phone=?', (dev, ref)).fetchone()
            if bg:
                pass
            elif old:
                srv.DB.execute("UPDATE app_users SET phone=?,name=?,area=?,lang=?,ver=?,last=?,opens=opens+1,addr=CASE WHEN ?='' THEN addr ELSE ? END WHERE dev=?", row + (addr, addr, dev))
            elif limit('new:' + h.ip(), 200, 3600) and limit('new', 2000, 86400):
                srv.DB.execute('INSERT INTO app_users(phone,name,area,lang,ver,last,dev,first,opens,addr) VALUES(?,?,?,?,?,?,?,?,1,?)', row + (dev, now, addr))
                old = True
            if old:
                grant(srv, phone, cfg, dev)
                if fresh:
                    ref_link(srv, phone, ref, cfg, now)
                ref_settle(srv, phone, cfg)
                refout = ref_stats(srv, phone, cfg)
                if srv.DB.execute('SELECT 1 FROM app_bonus WHERE phone=?', (phone,)).fetchone():
                    bal = balance(srv, phone, bonus_orders(srv, phone))
        latest = news(srv)
    pub = dict(cfg, defArea=def_area(cfg), services=[s for s in cfg['services'] if s['on']], promos=[p for p in cfg['promos'] if p['on']])
    return reply(h, 200, {'ok': True, 'config': pub, 'bonus': bal, 'news': latest, 'ref': refout})


def order(srv, h, d):
    digits = phone998(d.get('phone'))
    name, addr = clean(d.get('name'), 60), clean(d.get('address'), 200)
    if not digits or not name or not addr:
        return reply(h, 400, {'error': 'fields'})
    now = int(time.time() * 1000)
    num = lambda o: int(o['no']) if str(o.get('no', '')).isdigit() else 0
    with srv.LOCK:
        ensure(srv)
        cfg = config(srv)
        rows = all_orders(srv)
        for o in rows:
            if o.get('pickup') is True and o.get('status') == 'new' and okey(o) == digits:
                return reply(h, 200, {'ok': True, 'dup': True})
        if not limit('tel:' + digits, 4, 86400) or not limit('ip:' + h.ip(), 60, 3600) or not limit('all', 500, 86400):
            return reply(h, 429, {'error': 'limit'})
        no = (num(max(rows, key=lambda o: o.get('createdAt') or 0)) if rows else 0) + 1
        used = {num(o) for o in rows}
        while no in used:
            no += 1
        grant(srv, digits, cfg, clean_dev(d.get('device')))
        # bekor qilingan zakazdagi bonus yangisiga o'tadi: eskisi tiklansa ikki marta ayrilmaydi
        for path, raw in srv.DB.execute("SELECT path,data FROM docs WHERE coll='orders'").fetchall():
            x = json.loads(raw)
            if x.get('status') == 'cancelled' and x.get('bonusSum') and okey(x) == digits:
                x['bonusSum'] = 0
                srv.put_doc(path, x)
        bon = balance(srv, digits, rows)
        pct = max([p['pct'] for p in cfg['promos'] if p['on']] or [0])
        note = 'Mobil ilova orqali'
        for part in (clean(d.get('items'), 900), clean(d.get('note'), 200)):
            if part:
                note += '. ' + part
        extra = {}
        if bon:
            low = max(cfg['bonusMin'], bon)
            extra = {'bonusSum': bon, 'bonusMin': low}
            note += ". BONUS: %s so'm (%s so'mdan yuqori zakazga)" % (format(bon, ',').replace(',', ' '), format(low, ',').replace(',', ' '))
        if pct:
            extra.update(disc=pct, discM=1)
        key = secrets.token_urlsafe(18)
        o = dict({'no': no, 'name': name, 'phone': '+' + digits, 'phoneKey': digits, 'address': addr, 'note': note, 'items': [], 'total': 0,
                  'status': 'new', 'paid': False, 'pickup': True, 'createdAt': now, 'by': 'app', 'byName': 'Mobil ilova',
                  'log': [{'t': now, 'by': 'Mobil ilova', 'st': 'new'}], 'appKey': key}, **extra)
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
    if not limit('st:' + h.ip(), 1500, 600):
        return reply(h, 429, {'error': 'limit'})
    ks = d.get('keys')
    keys = {k for k in (ks if isinstance(ks, list) else [])[:30] if isinstance(k, str) and len(k) >= 20}
    out = {}
    if keys:
        with srv.LOCK:  # holatlar xaritasi baza o'zgarmaguncha keshda (har so'rovda hamma zakaz o'qilmaydi)
            key = (srv.meta('epoch'), srv.meta('ver', 0))
            if SCACHE['key'] != key:
                m = {}
                for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll='orders' AND data LIKE '%\"appKey\"%'"):
                    o = json.loads(x)
                    if o.get('appKey'):
                        st = o.get('status')
                        m[o['appKey']] = {'st': 'wait' if o.get('pickup') is True and st == 'new' else st, 'no': o.get('no'), 'total': o.get('total') or 0}
                SCACHE['key'], SCACHE['map'] = key, m
            smap = SCACHE['map']
        for k in keys:
            if k in smap:
                out[k] = dict(smap[k])
        for k in keys - set(out):  # CRM'dan o'chirilgan zakaz ilovada "Kutilmoqda" bo'lib qolmasin
            out[k] = {'st': 'cancelled', 'no': None, 'total': 0}
    return reply(h, 200, {'ok': True, 'orders': out})


def admin(srv, h, path):
    try:
        d = h.body()  # X-CRM sarlavhasi shart (boshqa saytdan so'rov yuborib bo'lmaydi)
    except Exception:
        h.close_connection = True
        return h.send(400, {'error': 'bad'})
    try:
        with srv.LOCK:
            me, s = h.auth()
            if not me:
                return h.send(401, {'error': 'login'})
            if s.get('role') != 'admin':
                return h.send(403, {'error': 'role'})
            ensure(srv)
            if path == '/api/appadmin/save':
                before, after = config(srv), check_config(d.get('cfg') or {})
                srv.set_meta('app_cfg', json.dumps(after, ensure_ascii=False))
                if d.get('notify'):
                    auto_news(srv, before, after)
            elif path == '/api/appadmin/news':
                if d.get('del'):
                    set_news(srv, [n for n in news(srv) if n['id'] != d['del']])
                else:
                    title, text, img = clean(d.get('title'), 60), clean(d.get('text'), 500), jpeg(d.get('img'))
                    if not title and not img or d.get('img') and not img:
                        return h.send(400, {'error': 'bad'})
                    add_news(srv, title, text, True, img)
                    if d.get('tg') and srv.BOT.token():
                        chats, admins = srv.BOT.recipients(''), srv.BOT.admins()
                        if chats:
                            body = '\n\n'.join(x for x in (title, text) if x)
                            threading.Thread(target=tg_send, args=(srv, chats, admins, body, img), daemon=True).start()
            elif path == '/api/appadmin/bonus':
                rows = all_orders(srv)
                now = int(time.time())
                if d.get('all'):
                    add = money(d.get('sum'), 10000000)
                    for (p,) in srv.DB.execute('SELECT DISTINCT phone FROM app_users').fetchall():
                        have = balance(srv, p, rows)
                        srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, have + add + used_bonus(rows, p), now))
                else:
                    p = phone998(d.get('phone'))
                    if not p:
                        return h.send(400, {'error': 'phone'})
                    srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, money(d.get('sum'), 10000000) + used_bonus(rows, p), now))
            elif path != '/api/appadmin/data':
                return h.send(404, {'error': 'notfound'})
            return h.send(200, data(srv))
    except Exception as e:
        sys.stderr.write('app_admin: %r\n' % (e,))
        return h.send(500, {'error': 'server'})


def data(srv):
    rows = all_orders(srv)
    cnt = {}
    for o in rows:
        if o.get('by') == 'app':
            cnt[okey(o)] = cnt.get(okey(o), 0) + 1
    now = int(time.time())
    today = ((now + TZ) // 86400 * 86400 - TZ) * 1000
    users = {}
    devices = 0
    for dev, phone, name, area, lang, ver, first, last, opens, addr in srv.DB.execute('SELECT dev,phone,name,area,lang,ver,first,last,opens,addr FROM app_users ORDER BY last DESC').fetchall():
        devices += 1
        u = users.get(phone)
        if not u:
            users[phone] = {'phone': phone, 'name': name, 'area': area, 'lang': lang, 'ver': ver, 'first': first, 'last': last, 'opens': opens, 'devices': 1, 'addr': addr or ''}
        else:
            u['first'] = min(u['first'], first)
            u['opens'] += opens
            u['devices'] += 1
            u['name'] = u['name'] or name
            u['addr'] = u['addr'] or addr or ''
    lst = list(users.values())
    invited = dict(srv.DB.execute('SELECT inviter, COUNT(*) FROM app_ref GROUP BY inviter').fetchall())
    cfg = config(srv)
    for u in lst[:500]:
        u['orders'] = cnt.get(u['phone'], 0)
        u['invited'] = invited.get(u['phone'], 0)
        if u['invited']:
            ref_settle(srv, u['phone'], cfg)
        u['bonus'] = balance(srv, u['phone'], bonus_orders(srv, u['phone']))
    stats = {'devices': devices, 'phones': len(lst), 'today': sum(1 for u in lst if u['first'] >= today),
             'week': sum(1 for u in lst if u['last'] >= (now - 7 * 86400) * 1000), 'orders': sum(cnt.values()),
             'invited': sum(invited.values()), 'refPaid': srv.DB.execute('SELECT COALESCE(SUM(paid),0) FROM app_ref').fetchone()[0]}
    items = news(srv)
    for n in items:
        if n.get('img'):
            r = srv.DB.execute('SELECT data FROM app_img WHERE id=?', (n['id'],)).fetchone()
            if r:
                n['src'] = 'data:image/jpeg;base64,' + base64.b64encode(r[0]).decode()
    try:
        tg = len(srv.BOT.recipients('')) if srv.BOT.token() else 0
    except Exception:
        tg = 0
    return {'ok': True, 'cfg': config(srv), 'stats': stats, 'users': lst[:500], 'news': items, 'tg': tg}


def page(h):
    return h.send(200, PAGE.encode('utf-8'), 'text/html; charset=utf-8', [('X-Frame-Options', 'DENY')])


PAGE = r"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mijoz ilovasi - admin</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f3f3;color:#1d1a1a;font:15px/1.4 system-ui,sans-serif}
header{background:#b8121a;color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center}header a{color:#fff;text-decoration:none;font-weight:600}
nav{display:flex;overflow-x:auto;background:#fff;border-bottom:1px solid #e4dede;position:sticky;top:0}nav button{flex:1;border:0;background:none;padding:12px 10px;font:600 13px system-ui;color:#777;white-space:nowrap}nav button.on{color:#b8121a;border-bottom:3px solid #b8121a}
main{padding:12px 16px 90px;max-width:640px;margin:auto}.card{background:#fff;border:1px solid #e4dede;border-radius:14px;padding:14px;margin-bottom:10px}
label{display:block;font-size:12px;color:#777;margin:8px 0 3px}input,textarea,select{width:100%;padding:10px;border:1px solid #d8d0d0;border-radius:10px;font:15px system-ui;background:#fff;color:#1d1a1a}
input[type=checkbox]{width:22px;height:22px;vertical-align:middle;margin-right:8px}
.btn{border:0;border-radius:12px;background:#b8121a;color:#fff;font:700 15px system-ui;padding:12px 16px;width:100%;margin-top:8px}.btn.alt{background:#fff;color:#b8121a;border:1.5px solid #b8121a}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px}.stats div{background:#fff;border:1px solid #e4dede;border-radius:14px;padding:12px}.stats b{display:block;font-size:24px;color:#b8121a}.stats span{font-size:12px;color:#777}
.row{display:flex;justify-content:space-between;gap:8px;align-items:center}.row2{display:grid;grid-template-columns:1fr 1fr;gap:8px}.mut{color:#777;font-size:12px}
#save{position:fixed;left:16px;right:16px;bottom:14px;width:auto;max-width:608px;margin:auto;box-shadow:0 6px 20px #0003}[hidden]{display:none!important}
#msg{position:fixed;left:50%;bottom:80px;transform:translateX(-50%);background:#1d1a1a;color:#fff;border-radius:20px;padding:10px 18px;width:max-content;max-width:90vw}
</style></head><body>
<header><b>Mijoz ilovasi</b><a href="/">← CRM</a></header>
<div id="login" hidden><main><div class="card"><b>Rahbar sifatida kiring</b><label>Login</label><input id="l" autocapitalize="none"><label>Parol</label><input id="p" type="password"><button class="btn" id="go">Kirish</button></div></main></div>
<div id="app" hidden><nav></nav><main></main><button class="btn" id="save" hidden>Saqlash</button></div>
<div id="msg" hidden></div>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const som=n=>String(Math.round(n||0)).replace(/\B(?=(\d{3})+(?!\d))/g,' ')+" so'm";
const day=t=>new Date(t).toLocaleDateString('ru-RU'), IMG=['','gilam','adyol','korpacha','yostiq','mebel','parda','fasad','bruschatka'];
let D, C, tab='users', q='', dirty=false, notify=true, pic='', ad={t:'',x:'',tg:true};
function msg(t){const m=$('#msg');m.textContent=t;m.hidden=false;clearTimeout(m.t);m.t=setTimeout(()=>m.hidden=true,2500)}
async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'X-CRM':'1','Content-Type':'application/json'},body:JSON.stringify(body||{})});
  const j=await r.json().catch(()=>({}));if(!r.ok){const e=new Error(j.error||r.status);e.code=r.status;throw e}return j}
async function load(path,body){
  try{D=await api(path||'/api/appadmin/data',body);if(!dirty){C=D.cfg;C.brs=C.areas.map(n=>({n,p:((C.branches||{})[n]||{}).p||'',a:((C.branches||{})[n]||{}).a||''}))}$('#login').hidden=true;$('#app').hidden=false;draw();return true}
  catch(e){if(e.code===401||e.code===403){$('#app').hidden=true;$('#login').hidden=false;if(e.code===403)msg('Bu panel faqat rahbar uchun')}else msg("Xato. Internetni tekshiring.");return false}}
const TABS={users:'Mijozlar',bonus:'Bonus',promos:'Aksiyalar',services:'Narxlar',set:'Sozlamalar',news:'Reklama'};
const F=(label,path,v,type)=>`<label>${label}</label><input data-f="${path}" value="${esc(v)}" ${type==='n'?'type="number" inputmode="numeric"':''}>`;
const CK=(label,path,v)=>`<label><input type="checkbox" data-f="${path}" ${v?'checked':''}>${label}</label>`;
function userList(){const s=q.toLowerCase();return D.users.filter(u=>!s||(u.name+' '+u.phone+' '+u.area).toLowerCase().includes(s)).map(u=>
  `<div class="card"><div class="row"><b>${esc(u.name||'Ismsiz')}</b><a href="tel:+${esc(u.phone)}">+${esc(u.phone)}</a></div><div class="mut">${esc(u.area)}${u.addr?', '+esc(u.addr):''} · ulangan ${day(u.first)} · oxirgi ${day(u.last)} · ${u.opens} marta kirgan${u.devices>1?' · '+u.devices+' ta telefon':''}</div><div class="row" style="margin-top:8px"><span>Buyurtma: <b>${u.orders}</b> · Bonus: <b>${som(u.bonus)}</b>${u.invited?' · Do\'st taklif qilgan: <b>'+u.invited+'</b>':''}</span><button class="btn alt" style="width:auto;margin:0;padding:7px 12px" data-bonus="${esc(u.phone)}" data-now="${u.bonus}">O'zgartirish</button></div></div>`).join('')||'<div class="card mut">Hali hech kim ulanmagan.</div>'}
function draw(){
  $('#app nav').innerHTML=Object.entries(TABS).map(([k,v])=>`<button data-tab="${k}" class="${k===tab?'on':''}">${v}</button>`).join('');
  const s=D.stats; let h='';
  if(tab==='users')h=`<div class="stats"><div><b>${s.phones}</b><span>ulangan nomer</span></div><div><b>${s.devices}</b><span>ulangan telefon</span></div><div><b>${s.today}</b><span>bugun yangi</span></div><div><b>${s.week}</b><span>7 kunda kirgan</span></div></div><div class="card">Ilovadan kelgan buyurtmalar: <b>${s.orders}</b></div><input id="q" placeholder="Qidirish: ism yoki nomer" value="${esc(q)}" style="margin-bottom:10px"><div id="list">${userList()}</div>`;
  if(tab==='bonus')h=`<div class="card">${CK('Yangi mijozga bonus berilsin','bonusOn',C.bonusOn)}${F("Har bir yangi nomerga bonus (so'm)",'bonus',C.bonus,'n')}${F("Bonus ishlashi uchun eng kam zakaz (so'm)",'bonusMin',C.bonusMin,'n')}<p class="mut">Bonus bir nomerga bir marta beriladi va ilovadan buyurtma berilganda zakaz summasidan ayriladi. Telegram botdagi mijozlarga bu bonus berilmaydi.</p></div><div class="card"><b>Do'stlarni taklif qilish</b>${CK("Do'st taklif qilish yoqilgan",'refOn',C.refOn)}${F("Taklif qilgan mijozga bonus (so'm)",'refBonus',C.refBonus,'n')}${F("Bitta mijoz ko'pi bilan nechta do'st taklif qila oladi",'refMax',C.refMax,'n')}<p class="mut">Do'st ilovaga kirganda taklif qilgan odamning raqamini yozadi. Do'stining birinchi buyurtmasi yetkazib berilgach, bonus taklif qilgan mijozga qo'shiladi. Taklif qilingan: <b>${s.invited||0}</b>, bonus berilgan: <b>${s.refPaid||0}</b>.</p></div><div class="card"><b>Hamma ulanganlarga qo'shimcha bonus</b>${'<label>Summa (so\'m)</label><input id="allsum" type="number" inputmode="numeric">'}<button class="btn alt" id="all">Hammaga qo'shish</button></div>`;
  if(tab==='promos')h=C.promos.map((p,i)=>`<div class="card">${CK("Ilovada ko'rinsin",'promos.'+i+'.on',p.on)}${F('Sarlavha','promos.'+i+'.title',p.title)}${F('Katta yozuv','promos.'+i+'.big',p.big)}${F('Izoh','promos.'+i+'.text',p.text)}${F('Ilova buyurtmasiga avtomatik chegirma, % (0 = yo\'q)','promos.'+i+'.pct',p.pct,'n')}<button class="btn alt" data-del="promos.${i}">O'chirish</button></div>`).join('')+'<button class="btn alt" data-new="promos">+ Yangi aksiya</button>';
  if(tab==='services')h=C.services.map((x,i)=>{const k='services.'+i+'.';return `<div class="card">${CK("Ilovada ko'rinsin",k+'on',x.on)}${F('Nomi',k+'n',x.n)}<div class="row2"><div>${x.sizes.length?'<label>Narx</label><div class="mut">o\'lchamlarda</div>':F("Narx (0 = kelishiladi)",k+'p',x.p,'n')}</div><div><label>O'lchov</label><select data-f="${k}u"><option value="ta" ${x.u!=='m²'?'selected':''}>dona</option><option value="m²" ${x.u==='m²'?'selected':''}>m²</option></select></div></div>${F('Narx yonidagi yozuv',k+'d',x.d)}<label>Rasm</label><select data-f="${k}img">${IMG.map(m=>`<option value="${m}" ${x.img===m?'selected':''}>${m||'rasmsiz'}</option>`).join('')}</select><label>O'lchamlar (har qatorda: 2 m=40000)</label><textarea rows="${Math.max(1,x.sizes.length)}" data-sizes="${i}">${esc(x.sizes.map(z=>z[0]+'='+z[1]).join('\n'))}</textarea><button class="btn alt" data-del="services.${i}">O'chirish</button></div>`}).join('')+'<button class="btn alt" data-new="services">+ Yangi xizmat</button>';
  if(tab==='set')h=`<div class="card">${F('Asosiy telefon raqam (filialning raqami yozilmagan bo\'lsa shu ko\'rinadi)','phone',C.phone)}${F('Ish vaqti','hours',C.hours)}${F('Necha kunda tayyor','days',C.days)}<label>Ilovaga birinchi kirganda ko'rinadigan shahar</label><select data-f="defArea"><option value="">G'ijduvon (avtomatik)</option>${C.brs.filter(b=>b.n.trim()).map(b=>`<option ${C.defArea===b.n.trim()?'selected':''}>${esc(b.n.trim())}</option>`).join('')}</select></div><b>Filiallar (shaharlar)</b><p class="mut">Mijoz ilovada shaharni tanlaganda shu shaharning raqami va manzili ko'rinadi.</p>`+C.brs.map((b,i)=>`<div class="card"><label style="margin-top:0">Shahar nomi</label><input data-br="${i}.n" value="${esc(b.n)}"><label>Shu filialning telefon raqami</label><input data-br="${i}.p" type="tel" value="${esc(b.p)}" placeholder="+998 90 123 45 67"><label>Manzil (shart emas)</label><input data-br="${i}.a" value="${esc(b.a)}"><button class="btn alt" data-delbr="${i}">O'chirish</button></div>`).join('')+'<button class="btn alt" data-newbr="1">+ Filial qo\'shish</button>';
  if(tab==='news')h=`<div class="card"><b>Reklama yuborish</b><label>Rasm (shart emas)</label><input id="pf" type="file" accept="image/*">${pic?`<img src="${pic}" style="width:100%;border-radius:12px;margin-top:8px"><button class="btn alt" id="nopic">Rasmni olib tashlash</button>`:''}<label>Sarlavha</label><input id="nt" maxlength="60" value="${esc(ad.t)}"><label>Matn</label><textarea id="nx" rows="4" maxlength="500">${esc(ad.x)}</textarea><label><input type="checkbox" id="ntg" ${ad.tg?'checked':''}>Telegram botdagi mijozlarga ham (${D.tg||0} kishi)</label><button class="btn" id="send">Yuborish</button><p class="mut">Ilovada bosh sahifada ko'rinadi. Ilova yopiq bo'lsa, bildirishnoma 30 daqiqagacha (ba'zi telefonlarda kechroq) boradi.</p></div>`+(D.news||[]).map(n=>`<div class="card">${n.src?`<img src="${n.src}" style="width:100%;border-radius:10px">`:''}<b>${esc(n.title)}</b><div>${esc(n.text)}</div><div class="row"><span class="mut">${day(n.id)}</span><button class="btn alt" style="width:auto;margin:0;padding:6px 12px" data-ndel="${n.id}">O'chirish</button></div></div>`).join('');
  if(tab==='promos'||tab==='services')h=`<label style="margin:0 0 8px"><input type="checkbox" id="notify" ${notify?'checked':''}>Saqlaganda mijozlarga bildirishnoma yuborilsin</label>`+h;
  $('#app main').innerHTML=h; $('#save').hidden=tab==='users'||tab==='news'}
function set(path,v){const k=path.split('.'),last=k.pop();k.reduce((o,x)=>o[x],C)[last]=v;dirty=true}
document.addEventListener('input',e=>{const t=e.target;
  if(t.id==='notify')notify=t.checked;
  else if(t.id==='nt')ad.t=t.value; else if(t.id==='nx')ad.x=t.value; else if(t.id==='ntg')ad.tg=t.checked;
  else if(t.id==='pf'){}
  else if(t.id==='q'){q=t.value;$('#list').innerHTML=userList()}
  else if(t.dataset.f)set(t.dataset.f,t.type==='checkbox'?t.checked:t.value);
  else if(t.dataset.sizes!==undefined){C.services[t.dataset.sizes].sizes=t.value.split('\n').map(l=>l.split('=')).filter(z=>z.length===2&&z[0].trim()).map(z=>[z[0].trim(),+z[1].replace(/\D/g,'')]);dirty=true}
  else if(t.dataset.br){const [i,k]=t.dataset.br.split('.');C.brs[+i][k]=t.value;dirty=true}});
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.tab){tab=b.dataset.tab;draw();if(tab==='users')load()}
  else if(b.id==='go'){try{await api('/api/login',{login:$('#l').value,pass:$('#p').value});load()}catch(x){msg(x.message)}}
  else if(b.dataset.del){const [k,i]=b.dataset.del.split('.');if(confirm("O'chirilsinmi?")){C[k].splice(+i,1);dirty=true;draw();msg("«Saqlash»ni bosing")}}
  else if(b.dataset.new){C[b.dataset.new].push(b.dataset.new==='promos'?{title:'',big:'',text:'',pct:0,on:true}:{id:'',n:'',d:'1 dona',p:0,u:'ta',img:'',sizes:[],on:true});dirty=true;draw();scrollTo(0,document.body.scrollHeight)}
  else if(b.dataset.delbr){if(C.brs.length>1&&confirm("O'chirilsinmi?")){C.brs.splice(+b.dataset.delbr,1);dirty=true;draw();msg("«Saqlash»ni bosing")}}
  else if(b.dataset.newbr){C.brs.push({n:'',p:'',a:''});dirty=true;draw();scrollTo(0,document.body.scrollHeight)}
  else if(b.id==='save'){C.areas=C.brs.map(x=>x.n.trim()).filter(Boolean);C.branches={};C.brs.forEach(x=>{const n=x.n.trim();if(n&&(x.p.trim()||x.a.trim()))C.branches[n]={p:x.p,a:x.a}});dirty=false;if(await load('/api/appadmin/save',{cfg:C,notify}))msg('Saqlandi. Mijozlar ilovani ochganda ko\'radi.');else dirty=true}
  else if(b.dataset.bonus){const v=prompt('Bu mijozning bonusi (so\'m):',b.dataset.now);if(v!==null&&/^\d+$/.test(v.trim())&&await load('/api/appadmin/bonus',{phone:b.dataset.bonus,sum:+v}))msg('Saqlandi')}
  else if(b.id==='nopic'){pic='';draw()}
  else if(b.id==='send'){const title=ad.t.trim(),text=ad.x.trim();if(!title&&!pic)return msg('Rasm yoki sarlavha kerak');
    try{D=await api('/api/appadmin/data')}catch(e){return msg('Xato. Internetni tekshiring.')}
    const n=ad.tg?D.tg||0:0;
    if(confirm('Yuborilsinmi? Ilovada '+D.stats.phones+' kishi'+(n?', botda '+n+' kishi':''))){b.disabled=true;const body={title,text,img:pic||null,tg:ad.tg};
      pic='';ad.t=ad.x='';if(await load('/api/appadmin/news',body))msg('Yuborildi');else{pic=body.img||'';ad.t=title;ad.x=text;draw()}}}
  else if(b.dataset.ndel){if(confirm("O'chirilsinmi?"))load('/api/appadmin/news',{del:+b.dataset.ndel})}
  else if(b.id==='all'){const v=+$('#allsum').value;if(v>0&&confirm('Hamma mijozga '+som(v)+' qo\'shilsinmi?')&&await load('/api/appadmin/bonus',{all:true,sum:v}))msg('Qo\'shildi')}});
// rasm telefonda kichraytiriladi (eni 1080 gacha, JPEG)
document.addEventListener('change',e=>{if(e.target.id!=='pf'||!e.target.files[0])return;
  const im=new Image(), url=URL.createObjectURL(e.target.files[0]);
  im.onload=()=>{const k=Math.min(1,1080/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.round(im.width*k);c.height=Math.round(im.height*k);
    const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(im,0,0,c.width,c.height);URL.revokeObjectURL(url);
    let q=.85;do{pic=c.toDataURL('image/jpeg',q);q-=.15}while(pic.length>600000&&q>.3);draw()};
  im.onerror=()=>msg("Rasmni o'qib bo'lmadi");im.src=url});
load();
</script></body></html>"""
'''

# ---------- server.py ----------
HOOK = ("        if u.path.startswith(('/api/public/', '/api/appadmin/')):  # app-admin-v1\n"
        "            import app_order\n"
        "            return app_order.handle(sys.modules[__name__], self, u.path)\n")
OLD_HOOK = ("        if u.path.startswith('/api/public/'):  # app-order-v1\n"
            "            import app_order\n"
            "            return app_order.handle(sys.modules[__name__], self, u.path)\n")
POST = "    def do_POST(self):\n        u = urlparse(self.path)\n"
GET = "    def do_GET(self):\n        u = urlparse(self.path)\n"
GET_HOOK = ("        if u.path == '/ilova-admin':  # app-admin-v1\n"
            "            import app_order\n"
            "            return app_order.page(self)\n")

# ---------- CRM sahifasi ----------
DISC = "const applyDisc=(s,p)=>p?Math.round(s*(1-p/100)):s;"
CHEK = "if(o.disc)L.push({t:'sep'},{t:'kv',a:(o.discM?'Chegirma':'Qaytish bonusi'),b:'-'+o.disc+'%'});"
PAGE_PATCH = [
    (DISC, DISC + "\n/* app-admin-v1: ilova bonusi so'mda ayriladi */\n"
           "const applyBon=(t,o)=>o&&o.bonusSum&&t>=(o.bonusMin||0)?Math.max(0,t-o.bonusSum):t;\n"
           "const _eo=()=>typeof F!=='undefined'&&F&&F.id?S.orders.find(x=>x.id===F.id):null;"),
    ("money(applyDisc(it.reduce((a,i)=>a+i.sum,0),bonPct()))", "money(applyBon(applyDisc(it.reduce((a,i)=>a+i.sum,0),bonPct()),_eo()))"),
    ("total=applyDisc(sum0,dpc);", "total=applyBon(applyDisc(sum0,dpc),_eo());"),
    ("total:applyDisc(items.reduce((x,i)=>x+i.sum,0),o.disc||0)}", "total:applyBon(applyDisc(items.reduce((x,i)=>x+i.sum,0),o.disc||0),o)}"),
    (CHEK, CHEK + "\n    if(o.bonusSum&&applyDisc((o.items||[]).reduce((x,i)=>x+(i.sum||0),0),o.disc||0)>=Math.max(o.bonusMin||0,1))L.push({t:'sep'},{t:'kv',a:'Ilova bonusi',b:'-'+mny(o.bonusSum)});"),
]
SCRIPT = """<script id="app-admin-js">
/* app-admin-v1 */
(function(){
const _c=orderCard;orderCard=function(o){const h=_c(o);if(!o.bonusSum)return h;const i=h.lastIndexOf('</button>');
  return i<0?h:h.slice(0,i)+`<div class="row" style="margin-top:6px"><span class="pill p-yes">Ilova bonusi −${money(o.bonusSum)}</span></div>`+h.slice(i)};
const _d=dashHtml;dashHtml=function(){return (S.me&&S.me.role==='admin'?'<a href="/ilova-admin" style="display:block;margin:0 0 12px;padding:14px;border-radius:14px;background:#b8121a;color:#fff;font-weight:700;text-align:center;text-decoration:none">📱 Mijoz ilovasi — admin panel</a>':'')+_d()};
})();
</script>
"""


def patch_server(t):
    if '# app-admin-v1' in t:
        return t
    if t.count(OLD_HOOK) == 1:
        t = t.replace(OLD_HOOK, HOOK)
    elif t.count(POST) == 1:
        t = t.replace(POST, POST + HOOK)
    else:
        sys.exit("Mos kelmadi (server.py, do_POST) - hech narsa o'zgarmadi.")
    if t.count(GET) != 1:
        sys.exit("Mos kelmadi (server.py, do_GET) - hech narsa o'zgarmadi.")
    return t.replace(GET, GET + GET_HOOK)


QUEUE = "    srv = ThreadingHTTPServer("
BOT_DISC = ("        if o.get('disc'):\n"
            "            L += [('sep',), ('kv', 'Qaytish bonusi', '-%s%%' % o['disc'], 0, 0)]\n")
BOT_NEW = ("        if o.get('disc'):\n"
           "            L += [('sep',), ('kv', 'Chegirma' if o.get('discM') else 'Qaytish bonusi', '-%s%%' % o['disc'], 0, 0)]\n"
           "        _b = o.get('bonusSum') or 0  # app-admin-v2: ilova bonusi chekda ko'rinsin\n"
           "        _g = sum(i.get('sum') or 0 for i in o.get('items') or []) * (1 - (o.get('disc') or 0) / 100.0)\n"
           "        if _b and _g >= max(o.get('bonusMin') or 0, 1):\n"
           "            L += [('sep',), ('kv', 'Ilova bonusi', '-' + mny(_b), 0, 0)]\n")


def patch_queue(t):
    """Bir paytda ko'p mijoz kirsa ulanishlar uzilmasin (standart navbat atigi 5 ta)."""
    if 'request_queue_size' in t or t.count(QUEUE) != 1:
        return t
    return t.replace(QUEUE, "    ThreadingHTTPServer.request_queue_size = 256  # app-admin-v2\n" + QUEUE)


def patch_bot(t):
    if 'app-admin-v2' in t:
        return t
    if t.count(BOT_DISC) != 1:
        print("Eslatma: bot.py cheki mos kelmadi, o'zgartirilmadi.")
        return t
    return t.replace(BOT_DISC, BOT_NEW)


def patch_page(t):
    if 'app-admin-v1' in t:
        return t
    for old, new in PAGE_PATCH:
        if t.count(old) != 1:
            sys.exit("Mos kelmadi (index.html: %s...) - hech narsa o'zgarmadi." % old[:40])
        t = t.replace(old, new)
    i = t.rfind('</body>')
    if i < 0:
        sys.exit("Mos kelmadi (index.html oxiri) - hech narsa o'zgarmadi.")
    return t[:i] + SCRIPT + t[i:]


def healthy():
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    for _ in range(12):
        time.sleep(1)
        try:
            base = 'http://127.0.0.1:%s' % PORT
            urllib.request.urlopen(urllib.request.Request(base + '/api/public/hello', b'{"x":1}'), timeout=5)
            urllib.request.urlopen(base + '/ilova-admin', timeout=5)
            urllib.request.urlopen(base + '/', timeout=5)
            return True
        except Exception:
            pass
    return False


def main():
    files = {n: os.path.join(D, n) for n in ('server.py', 'index.html', 'app_order.py', 'bot.py')}
    read = lambda n: open(files[n], encoding='utf-8', newline='').read()
    new = {'server.py': patch_queue(patch_server(read('server.py'))), 'index.html': patch_page(read('index.html')),
           'app_order.py': MODULE, 'bot.py': patch_bot(read('bot.py'))}
    with tempfile.TemporaryDirectory() as tmp:
        for n in ('server.py', 'app_order.py', 'bot.py'):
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
    os.chmod(files['app_order.py'], 0o644)
    if TEST:
        print('TEST: fayllar yozildi.')
        return
    if healthy():
        print("Tayyor: ilova admin paneli va buyurtmalar ulandi.")
    else:
        for n, p in files.items():
            if had[n]:
                shutil.copy2(p + '.bak-' + stamp, p)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        print("Xato: yangi versiya ishga tushmadi, eski fayllar qaytarildi.")


main()
