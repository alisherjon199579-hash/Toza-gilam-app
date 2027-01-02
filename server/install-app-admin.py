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
import base64, hashlib, hmac, json, math, os, re, secrets, sys, threading, time, urllib.error, urllib.parse, urllib.request

HITS = {}
CORS = [('Access-Control-Allow-Origin', '*')]
TZ = 5 * 3600
SMS_BASE = os.environ.get('GILAM_SMS_BASE', 'https://notify.eskiz.uz')


def svc(i, n, p, u='ta', d='1 dona', img=None, sizes=None):
    return {'id': i, 'n': n, 'd': d, 'p': p, 'u': u, 'img': i if img is None else img, 'sizes': sizes or [], 'on': True}


LV_NAMES = ['Temir', 'Mis', 'Alyuminiy', 'Bronza', "Po'lat", 'Kumush', 'Oltin', 'Platina', 'Titan', 'Olmos']
LV_AT = [0, 1, 3, 5, 8, 12, 17, 23, 30, 40]
DEFAULT = {
    'bonusOn': True, 'bonus': 50000, 'bonusMin': 100000,
    'phone': '+998938418900', 'hours': '08:00–21:00', 'days': '6–7', 'areas': ['Gijduvon', 'Uchquduq'], 'branches': {}, 'defArea': '',
    'refOn': True, 'refBonus': 20000, 'refMax': 20,
    'appName': 'Toza Gilam', 'slogan': 'Gilam yuvish xizmati', 'color': '#d5151d', 'slides': [], 'about': '',
    'insta': 'https://www.instagram.com/gilam_yuvish_korxonasii', 'telegram': '', 'wa': '', 'notice': '',
    'orderOn': True, 'closedMsg': '', 'slotsOn': True, 'slots': ['09:00–12:00', '12:00–15:00', '15:00–18:00', '18:00–21:00'],
    'geoOn': True, 'rateOn': True,
    'remOn': True, 'remDays': 180, 'remBonus': 0, 'remText': '',
    'bdayOn': True, 'bdayBonus': 20000,
    'lvOn': True, 'levels': [{'n': a, 'at': b, 'pct': 0} for a, b in zip(LV_NAMES, LV_AT)], 'sepAreas': [],
    'holidays': [{'d': '03-08', 'n': '8-mart', 'bonus': 0, 'on': False, 't': '', 'g': 'f'}, {'d': '03-21', 'n': "Navro'z", 'bonus': 0, 'on': False, 't': ''},
                 {'d': '09-01', 'n': 'Mustaqillik kuni', 'bonus': 0, 'on': False, 't': ''}, {'d': '12-31', 'n': 'Yangi yil', 'bonus': 0, 'on': False, 't': ''},
                 {'d': '03-09', 'y': 2027, 'n': 'Ramazon hayiti', 'bonus': 0, 'on': False, 't': ''}, {'d': '05-16', 'y': 2027, 'n': 'Qurbon hayiti', 'bonus': 0, 'on': False, 't': ''}],
    'promos': [{'title': 'Yangi yil aksiyasi!', 'big': '10–30% chegirma', 'text': 'Barcha xizmatlarimizda!', 'pct': 0, 'on': True}],
    'services': [
        svc('gilam', 'Gilam', 12000, 'm²', '1 m² uchun'), svc('adyol', 'Adyol', 60000), svc('korpa', "Ko'rpa", 70000, img='adyol'),
        svc('korpacha', "Ko'rpacha", 40000, sizes=[['2 m', 40000], ['2,5 m', 45000], ['3 m', 50000]]), svc('yostiq', 'Yostiq', 30000),
        svc('mebel', 'Mebel yuvish', 0, d='xizmat'), svc('parda', 'Parda yuvish', 0, d='xizmat'),
        svc('fasad', 'Fasad yuvish', 0, d='xizmat'), svc('bruschatka', 'Bruschatka yuvish', 0, d='xizmat')],
}


DIM = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def mdate(v):
    """'21.03' (kun.oy) yoki '03-21' (oy-kun) ni '03-21' ga aylantiradi; noto'g'ri bo'lsa ''."""
    s = str(v or '').strip()
    m = re.match(r'^(\d{1,2})\s*[./]\s*(\d{1,2})$', s)
    if m:
        dd, mm = int(m.group(1)), int(m.group(2))
    else:
        m = re.match(r'^(\d{1,2})-(\d{1,2})$', s)
        if not m:
            return ''
        mm, dd = int(m.group(1)), int(m.group(2))
    if not 1 <= mm <= 12 or not 1 <= dd <= DIM[mm - 1]:
        return ''
    return '%02d-%02d' % (mm, dd)


def hdate(v):
    """'21.03' (har yili) yoki '09.03.2027' (faqat shu yil) -> ('03-21', 0) / ('03-09', 2027); noto'g'ri bo'lsa ('', 0)."""
    s = str(v or '').strip()
    m = re.match(r'^(\d{1,2}\s*[./]\s*\d{1,2})\s*[./]\s*(\d{4})$', s)
    if m:
        md, y = mdate(m.group(1)), int(m.group(2))
        return (md, y) if md and 2020 <= y <= 2100 else ('', 0)
    return mdate(s), 0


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


IDX = {'ok': False, 'err': ''}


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
    if not IDX['ok']:  # zakazlarni tez topish uchun indekslar (baza katta bo'lsa ham zakaz berish tez qolsin)
        try:
            for nm, fld in (('st', 'status'), ('ak', 'appKey'), ('ca', 'createdAt'), ('no', 'no'), ('bs', 'bonusSum')):
                srv.DB.execute("CREATE INDEX IF NOT EXISTS docs_j%s ON docs(json_extract(data,'$.%s'))" % (nm, fld))
            IDX['ok'] = True
        except Exception as e:
            IDX['ok'] = False
            IDX['err'] = repr(e)
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_otp(phone TEXT PRIMARY KEY, dev TEXT, h TEXT, ts INTEGER, tries INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_auth(dev TEXT PRIMARY KEY, phone TEXT, th TEXT, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_rate(key TEXT PRIMARY KEY, phone TEXT, no INTEGER, name TEXT, stars INTEGER, text TEXT, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_delreq(phone TEXT PRIMARY KEY, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_fcm(dev TEXT PRIMARY KEY, phone TEXT, tok TEXT, lang TEXT, ts INTEGER)')
    srv.DB.execute('CREATE INDEX IF NOT EXISTS app_fcm_p ON app_fcm(phone)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_pst(key TEXT PRIMARY KEY, st TEXT)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_fcmw(tok TEXT PRIMARY KEY, who TEXT, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_bday(phone TEXT PRIMARY KEY, md TEXT, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_err(h TEXT PRIMARY KEY, kind TEXT, msg TEXT, stack TEXT, dev TEXT, ver TEXT, n INTEGER, first INTEGER, last INTEGER, tg INTEGER DEFAULT 0)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_gender(phone TEXT PRIMARY KEY, g TEXT, ts INTEGER)')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_gift(phone TEXT, kind TEXT, yr INTEGER, ts INTEGER, PRIMARY KEY(phone, kind, yr))')
    srv.DB.execute('CREATE TABLE IF NOT EXISTS app_pic(key TEXT PRIMARY KEY, id INTEGER, ts INTEGER)')


HAYIT = [{'d': '03-09', 'y': 2027, 'n': 'Ramazon hayiti', 'bonus': 0, 'on': False, 't': ''}, {'d': '05-16', 'y': 2027, 'n': 'Qurbon hayiti', 'bonus': 0, 'on': False, 't': ''}]


def config(srv):
    c = dict(DEFAULT)
    saved_keys = ()
    try:
        saved = json.loads(srv.meta('app_cfg') or '{}')
        saved_keys = saved.keys()
        c.update(saved)
        if isinstance(saved.get('holidays'), list) and saved.get('holidaysV', 0) < 2:  # eski saqlangan ro'yxatga hayitlar qo'shiladi
            have = set(x.get('n') for x in c['holidays'])
            c['holidays'] = list(c['holidays']) + [dict(x) for x in HAYIT if x['n'] not in have]
    except Exception:
        pass
    if 'sepAreas' not in saved_keys:  # Buxoro zakazlari alohida (boshqa filial)
        c['sepAreas'] = [a for a in c['areas'] if 'buxoro' in a.lower() or 'бухар' in a.lower()]
    for x in c.get('holidays') or []:  # jins filtri: eski 8-mart faqat ayollarga
        if 'g' not in x:
            x['g'] = 'f' if x.get('d') == '03-08' else ''
    return c


def social(v, kind):
    """Instagram/Telegram manzilini tartibga keltiradi: @nom, nom, t.me/nom yoki to'liq havola qabul qilinadi."""
    v = clean(v, 120).strip()
    if not v:
        return ''
    host = {'i': ('instagram.com', 'www.instagram.com'), 't': ('t.me', 'telegram.me', 'telegram.dog')}[kind]
    m = re.match(r'^(?:https?://)?(?:(?:www\.)?([a-z0-9.]+)/)?@?([A-Za-z0-9_.+-]{3,64})/?(?:\?.*)?$', v)
    if not m:
        return ''
    h = (m.group(1) or '').lower()
    if h and h not in host and 'www.' + h not in host:
        return ''
    if not h and '/' in v.replace('://', ''):
        return ''
    return ('https://www.instagram.com/' if kind == 'i' else 'https://t.me/') + m.group(2)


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
            ig, tg, hr = social(b.get('i'), 'i'), social(b.get('t'), 't'), clean(b.get('h'), 30)
            if ph or ad or ig or tg or hr:
                c['branches'][a] = {'p': '+' + ph if ph else '', 'a': ad, 'i': ig, 't': tg, 'h': hr}
    da = clean(d.get('defArea'), 30)
    c['defArea'] = da if da in c['areas'] else ''
    # do'st taklif qilish
    c['refOn'] = bool(d.get('refOn', True))
    c['refBonus'] = money(d.get('refBonus'), 10000000)
    c['refMax'] = max(1, min(money(d.get('refMax')) or 20, 1000))
    # ko'rinish va matnlar
    c['appName'] = clean(d.get('appName'), 24) or DEFAULT['appName']
    c['slogan'] = clean(d.get('slogan'), 40)
    col = str(d.get('color') or '')
    c['color'] = col if re.match(r'^#[0-9a-fA-F]{6}$', col) else DEFAULT['color']
    c['slides'] = [{'tag': clean(s.get('tag'), 40), 'title': clean(s.get('title'), 80)} for s in (d.get('slides') or [])[:5]
                   if isinstance(s, dict) and clean(s.get('title'), 80)]
    c['about'] = clean(d.get('about'), 600)
    c['insta'], c['telegram'] = social(d.get('insta'), 'i'), social(d.get('telegram'), 't')
    wa = phone998(d.get('wa'))
    c['wa'] = '+' + wa if wa else ''
    c['notice'] = clean(d.get('notice'), 160)
    # buyurtma qoidalari
    c['orderOn'] = bool(d.get('orderOn', True))
    c['closedMsg'] = clean(d.get('closedMsg'), 160)
    c['slotsOn'] = bool(d.get('slotsOn', True))
    c['slots'] = [x for x in (clean(s, 20) for s in (d.get('slots') or [])[:8]) if x]
    c['geoOn'] = bool(d.get('geoOn', True))
    c['rateOn'] = bool(d.get('rateOn', True))
    c['remOn'] = bool(d.get('remOn', True))
    c['remDays'] = max(30, min(money(d.get('remDays'), 720) or 180, 720))
    c['remBonus'] = money(d.get('remBonus'), 10000000)
    c['remText'] = clean(d.get('remText'), 160)
    c['bdayOn'] = bool(d.get('bdayOn', True))
    c['bdayBonus'] = money(d.get('bdayBonus'), 10000000)
    c['lvOn'] = bool(d.get('lvOn', True))
    src = d.get('levels') if isinstance(d.get('levels'), list) else []
    c['levels'] = []
    prev = -1
    for i in range(10):
        x = src[i] if i < len(src) and isinstance(src[i], dict) else {}
        at = 0 if i == 0 else max(prev + 1, money(x.get('at', LV_AT[i]), 100000))
        prev = at
        c['levels'].append({'n': clean(x.get('n'), 20) or LV_NAMES[i], 'at': at, 'pct': money(x.get('pct'), 50)})
    c['sepAreas'] = [a for a in dict.fromkeys(clean(x, 30) for x in (d.get('sepAreas') or [])[:30]) if a in c['areas']]
    c['holidaysV'] = 2
    c['holidays'] = []
    for x in (d.get('holidays') or [])[:12]:
        md, hy = hdate(x.get('d')) if isinstance(x, dict) else ('', 0)
        if md:
            c['holidays'].append({'d': md, 'y': hy, 'n': clean(x.get('n'), 40), 'bonus': money(x.get('bonus'), 10000000), 'on': bool(x.get('on')), 't': clean(x.get('t'), 160), 'g': x.get('g') if x.get('g') in ('f', 'm') else ''})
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


CYR = {'sh': 'ш', 'ch': 'ч', 'yo': 'ё', 'yu': 'ю', 'ya': 'я', 'ye': 'е', "o'": 'ў', "g'": 'ғ', 'a': 'а', 'b': 'б', 'd': 'д', 'f': 'ф', 'g': 'г', 'h': 'ҳ',
       'i': 'и', 'j': 'ж', 'k': 'к', 'l': 'л', 'm': 'м', 'n': 'н', 'o': 'о', 'p': 'п', 'q': 'қ', 'r': 'р', 's': 'с', 't': 'т', 'u': 'у', 'v': 'в', 'x': 'х',
       'y': 'й', 'z': 'з', 'e': 'е', 'c': 'с', 'w': 'в', "'": 'ъ'}
CYR_RE = re.compile(r"Toza Gilam|Instagram|SMS|m²|sh|ch|yo'|yo|yu|ya|ye|o'|g'|[a-z']", re.I)


def cyr(t):
    """O'zbek lotinini kirillga o'tkazadi (ilovadagi o'tkazish bilan bir xil)."""
    t = (t or '').replace("SMS'", 'SMS')

    def one(m):
        w, low = m.group(0), m.group(0).lower()
        if re.match(r'^(Toza Gilam|Instagram|SMS|m²)$', w, re.I):
            return w
        i = m.start()
        prev = t[i - 1] if i else ''
        out = 'йў' if low == "yo'" else ('э' if low == 'e' and not re.match(r"[a-z'’]", prev, re.I) else CYR.get(low))
        if out is None:
            return w
        return out[0].upper() + out[1:] if w[0] != w[0].lower() else out
    return CYR_RE.sub(one, t)


def localize(items, lang):
    """Reklamani mijoz tiliga moslaydi: ruscha/inglizcha matn bo'lsa shuni, bo'lmasa o'zbekchani beradi."""
    out = []
    for n in items:
        m = dict(n)
        tr = m.pop('tr', None) or {}
        x = tr.get(lang) if lang in ('ru', 'en') and isinstance(tr, dict) else None
        if x:
            m['title'], m['text'] = x.get('t') or m['title'], x.get('x') or m['text']
        elif lang == 'uzc':
            m['title'], m['text'] = cyr(m['title']), cyr(m['text'])
        out.append(m)
    return out


def add_news(srv, title, text, ad=False, img=None, tr=None):
    """Ilovani o'rnatganlarga bildirishnoma (ilova fonda tekshirib oladi)."""
    title, text = clean(title, 60), clean(text, 500)
    if not title and not img:
        return
    old = news(srv)
    nid = max([int(time.time() * 1000)] + [n['id'] + 1 for n in old])
    item = {'id': nid, 'title': title, 'text': text}
    if tr:
        item['tr'] = tr
    if ad:
        item['ad'] = True
    if img:
        item['img'] = True
        srv.DB.execute('INSERT OR REPLACE INTO app_img(id,data) VALUES(?,?)', (nid, img))
    set_news(srv, ([item] + old)[:20])
    push_news(srv, item)


def set_news(srv, items):
    srv.set_meta('app_news', json.dumps(items, ensure_ascii=False))
    keep = [n['id'] for n in items if n.get('img')]
    srv.DB.execute('DELETE FROM app_img WHERE id NOT IN (%s) AND id NOT IN (SELECT id FROM app_pic)' % ','.join('?' * len(keep)), keep) if keep \
        else srv.DB.execute('DELETE FROM app_img WHERE id NOT IN (SELECT id FROM app_pic)')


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


def all_orders(srv, coll=None):
    if coll:
        return [json.loads(x) for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll=?", (coll,))]
    return [json.loads(x) for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders')")]


def find_doc(srv, key):
    """appKey bo'yicha zakaz hujjati: (yo'l, zakaz) yoki (None, None)."""
    if not key:
        return None, None
    for p, x in srv.DB.execute("SELECT path,data FROM docs WHERE coll IN ('orders','borders') AND data LIKE ?", ('%' + key + '%',)).fetchall():
        o = json.loads(x)
        if o.get('appKey') == key:
            return p, o
    return None, None


DCACHE = {'key': None, 'map': {}}


INC = {'epoch': None, 'v': 0, 'p': {}, 'bon': {}, 'cnt': {}}  # tezlik-v1


def _inc_drop(path):
    old = INC['p'].pop(path, None)
    if old:
        ph, hasb, dl = old
        if hasb and ph in INC['bon']:
            INC['bon'][ph].pop(path, None)
            if not INC['bon'][ph]:
                del INC['bon'][ph]
        if dl and ph in INC['cnt']:
            INC['cnt'][ph] -= 1
            if INC['cnt'][ph] <= 0:
                del INC['cnt'][ph]


def inc(srv):
    """Bonusli zakazlar va yetkazilganlar soni xotirada turadi; har safar faqat oxirgi marta ko'rilgandan keyin o'zgargan zakazlar o'qiladi."""
    with srv.LOCK:
        ep, ver = srv.meta('epoch'), int(srv.meta('ver', 0) or 0)
        if INC['epoch'] != ep or ver < INC['v']:
            INC.update(epoch=ep, v=0, p={}, bon={}, cnt={})
        if ver == INC['v']:
            return INC
        since = INC['v']
        if since:
            for (p,) in srv.DB.execute("SELECT path FROM tomb WHERE ver>? AND coll IN ('orders','borders')", (since,)).fetchall():
                _inc_drop(p)
        for p, x in srv.DB.execute("SELECT path,data FROM docs WHERE ver>? AND coll IN ('orders','borders')", (since,)):
            o = json.loads(x)
            _inc_drop(p)
            b, dl = bool(o.get('bonusSum')), o.get('status') == 'delivered'
            if not b and not dl:
                continue
            ph = okey(o)
            INC['p'][p] = (ph, b, dl and bool(ph))
            if b:
                INC['bon'].setdefault(ph, {})[p] = o
            if dl and ph:
                INC['cnt'][ph] = INC['cnt'].get(ph, 0) + 1
        INC['v'] = ver
        return INC


def delivered_counts(srv):
    """Telefon -> yetkazilgan zakazlar soni."""
    return inc(srv)['cnt']


def lv_idx(cfg, n):
    lv = cfg.get('levels') or []
    i = 0
    for k, x in enumerate(lv):
        if n >= x['at']:
            i = k
    return i


def lv_info(cfg, n):
    lv = cfg.get('levels') or []
    if not cfg.get('lvOn') or not lv:
        return {}
    i = lv_idx(cfg, n)
    r = {'i': i + 1, 'n': lv[i]['n'], 'c': n, 'pct': lv[i]['pct'], 'max': len(lv)}
    if i + 1 < len(lv):
        r['nx'] = {'n': lv[i + 1]['n'], 'left': lv[i + 1]['at'] - n, 'pct': lv[i + 1]['pct']}
    return r


def okey(o):
    return phone998(o.get('phoneKey') or o.get('phone'))


CACHE = {'key': None, 'map': {}}
SCACHE = {'key': None, 'map': {}}


def bonus_orders(srv, phone):
    """Shu nomerning bonusli zakazlari (xotiradan)."""
    return list(inc(srv)['bon'].get(phone, {}).values())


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
        for (raw,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE ?", ('%' + inv + '%',)).fetchall():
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


DEFAULT_SMS = "Toza Gilam ilovasiga kirish kodi: {kod}"
WEBDEV = 'webdeleteform'


def sms_cfg(srv):
    try:
        return json.loads(srv.meta('app_sms') or '{}')
    except Exception:
        return {}


def sms_on(srv):
    c = sms_cfg(srv)
    return bool(c.get('on') and c.get('email') and c.get('pass'))


def _post(path, fields, token=None):
    req = urllib.request.Request(SMS_BASE + path, urllib.parse.urlencode(fields).encode(), {'Authorization': 'Bearer ' + token} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {'error': str(e)[:80]}


def sms_send(srv, phone, text):
    """SMS yuboradi (Eskiz). Tarmoq so'rovi qulf ichida emas. Qaytaradi: (ok, xato matni)."""
    with srv.LOCK:
        c = sms_cfg(srv)
    tok, err = c.get('token'), ''
    for attempt in (0, 1):
        if not tok:
            code, j = _post('/api/auth/login', {'email': c.get('email', ''), 'password': c.get('pass', '')})
            tok = (j.get('data') or {}).get('token') if code == 200 and isinstance(j.get('data'), dict) else None
            if not tok:
                err = "Eskiz'ga kirib bo'lmadi (%s). Email va parolni tekshiring." % code
                break
            with srv.LOCK:
                n = sms_cfg(srv)
                n['token'] = tok
                srv.set_meta('app_sms', json.dumps(n))
        code, j = _post('/api/message/sms/send', {'mobile_phone': phone, 'message': text, 'from': c.get('from') or '4546'}, tok)
        if code == 401 and attempt == 0:
            tok = None
            continue
        err = '' if code == 200 else 'Eskiz xatosi (%s): %s' % (code, str(j.get('message') or j.get('error') or '')[:80])
        break
    with srv.LOCK:
        n = sms_cfg(srv)
        n['err'] = err
        n['sent' if not err else 'fail'] = n.get('sent' if not err else 'fail', 0) + 1
        srv.set_meta('app_sms', json.dumps(n))
    return (not err), err


def hsh(*a):
    return hashlib.sha256('|'.join(a).encode()).hexdigest()


def authed(srv, phone, dev, tok):
    """SMS tasdiqlash yoqilgan bo'lsa: shu telefon va nomer tasdiqlanganmi."""
    if not sms_on(srv):
        return True
    if not (isinstance(tok, str) and 16 <= len(tok) <= 64):
        return False
    r = srv.DB.execute('SELECT th FROM app_auth WHERE dev=? AND phone=?', (dev, phone)).fetchone()
    return bool(r) and hmac.compare_digest(r[0], hsh(tok))


def send_code(srv, h, phone, dev):
    if not limit('otp:' + h.ip(), 30, 3600) or not limit('otpg:' + phone, 1, 45) or not limit('otpp:' + phone, 5, 3600) or not limit('otp', 800, 86400):
        return reply(h, 429, {'error': 'limit'})
    with srv.LOCK:
        ensure(srv)
        if not sms_on(srv):
            return reply(h, 200, {'ok': True, 'off': True})
        sc = sms_cfg(srv)
        if sc.get('demo') and sc.get('demo') == phone and re.match(r'^\d{5}$', str(sc.get('demoCode') or '')):
            # Google Play tekshiruvchisi uchun sinov raqami: SMS yuborilmaydi, kod qat'iy
            srv.DB.execute('INSERT OR REPLACE INTO app_otp(phone,dev,h,ts,tries) VALUES(?,?,?,?,0)', (phone, dev, hsh(str(sc['demoCode']), phone, dev), int(time.time())))
            return reply(h, 200, {'ok': True, 'mode': 'code'})
        code = '%05d' % secrets.randbelow(100000)
        srv.DB.execute('INSERT OR REPLACE INTO app_otp(phone,dev,h,ts,tries) VALUES(?,?,?,?,0)', (phone, dev, hsh(code, phone, dev), int(time.time())))
        text = (sms_cfg(srv).get('text') or DEFAULT_SMS).replace('{kod}', code)
    ok, err = sms_send(srv, phone, text)
    if not ok:
        return reply(h, 502, {'error': 'sms'})
    return reply(h, 200, {'ok': True, 'mode': 'code'})


def check_code(srv, phone, dev, code):
    r = srv.DB.execute('SELECT h,ts,tries FROM app_otp WHERE phone=? AND dev=?', (phone, dev)).fetchone()
    if not r or time.time() - r[1] > 600 or r[2] >= 5:
        return False
    srv.DB.execute('UPDATE app_otp SET tries=tries+1 WHERE phone=? AND dev=?', (phone, dev))
    if hmac.compare_digest(r[0], hsh(str(code or ''), phone, dev)):
        srv.DB.execute('DELETE FROM app_otp WHERE phone=?', (phone,))
        return True
    return False


def otp(srv, h, d):
    phone, dev = phone998(d.get('phone')), clean_dev(d.get('device'))
    if not phone or len(dev) < 12:
        return reply(h, 400, {'error': 'fields'})
    return send_code(srv, h, phone, dev)


def verify(srv, h, d):
    phone, dev = phone998(d.get('phone')), clean_dev(d.get('device'))
    if not phone or len(dev) < 12:
        return reply(h, 400, {'error': 'fields'})
    if not limit('ver:' + h.ip(), 60, 3600):
        return reply(h, 429, {'error': 'limit'})
    with srv.LOCK:
        ensure(srv)
        if not sms_on(srv):
            return reply(h, 200, {'ok': True, 'off': True})
        if not check_code(srv, phone, dev, d.get('code')):
            return reply(h, 400, {'error': 'code'})
        tok = secrets.token_hex(16)
        srv.DB.execute('INSERT OR REPLACE INTO app_auth(dev,phone,th,ts) VALUES(?,?,?,?)', (dev, phone, hsh(tok), int(time.time())))
    return reply(h, 200, {'ok': True, 'tok': tok})


def purge(srv, phone):
    """Mijozning ilovadagi shaxsiy ma'lumotlari o'chiriladi. CRM'dagi zakazlar (biznes hisobi) qoladi."""
    for sql, a in (('DELETE FROM app_users WHERE phone=?', (phone,)), ('DELETE FROM app_bonus WHERE phone=?', (phone,)),
                   ('DELETE FROM app_ref WHERE phone=? OR inviter=?', (phone, phone)), ('DELETE FROM app_auth WHERE phone=?', (phone,)),
                   ('DELETE FROM app_otp WHERE phone=?', (phone,)), ('DELETE FROM app_rate WHERE phone=?', (phone,)),
                   ('DELETE FROM app_delreq WHERE phone=?', (phone,)),
                   ('DELETE FROM app_bday WHERE phone=?', (phone,)), ('DELETE FROM app_gender WHERE phone=?', (phone,)), ('DELETE FROM app_gift WHERE phone=?', (phone,)), ("UPDATE app_fcm SET phone='' WHERE phone=?", (phone,)), ("UPDATE app_dev SET phone='' WHERE phone=?", (phone,))):
        srv.DB.execute(sql, a)


def delete_me(srv, h, d):
    phone, dev = phone998(d.get('phone')), clean_dev(d.get('device'))
    if not phone or len(dev) < 12:
        return reply(h, 400, {'error': 'fields'})
    if not limit('del:' + h.ip(), 20, 3600):
        return reply(h, 429, {'error': 'limit'})
    with srv.LOCK:
        ensure(srv)
        if not srv.DB.execute('SELECT 1 FROM app_users WHERE dev=? AND phone=?', (dev, phone)).fetchone():
            return reply(h, 404, {'error': 'nomatch'})
        if not authed(srv, phone, dev, d.get('tok')):
            return reply(h, 401, {'error': 'auth'})
        purge(srv, phone)
    return reply(h, 200, {'ok': True})


def delreq(srv, h, d):
    """Sayt orqali hisobni o'chirish: SMS yoqilgan bo'lsa kod bilan darhol, yoqilmagan bo'lsa rahbarga so'rov."""
    phone = phone998(d.get('phone'))
    if not phone:
        return reply(h, 400, {'error': 'fields'})
    if not limit('dr:' + h.ip(), 20, 3600):
        return reply(h, 429, {'error': 'limit'})
    code = str(d.get('code') or '')
    with srv.LOCK:
        ensure(srv)
        on = sms_on(srv)
        if on and re.match(r'^\d{5}$', code):
            if not check_code(srv, phone, WEBDEV, code):
                return reply(h, 400, {'error': 'code'})
            purge(srv, phone)
            return reply(h, 200, {'ok': True, 'mode': 'done'})
        if not on:
            srv.DB.execute('INSERT OR REPLACE INTO app_delreq(phone,ts) VALUES(?,?)', (phone, int(time.time())))
            push_staff(srv, "Hisobni o'chirish so'rovi", '+' + phone)
            return reply(h, 200, {'ok': True, 'mode': 'request'})
    return send_code(srv, h, phone, WEBDEV)


def errlog(srv, h, d):
    """Ilovadagi xato (JS yoki Java qulashi): bir xil xatolar sanaladi, yangisi Telegramga xabar qiladi."""
    if not isinstance(d, dict) or not limit('er:' + h.ip(), 30, 3600) or not limit('er', 3000, 86400):
        return reply(h, 429, {'error': 'limit'})
    kind = 'java' if d.get('kind') == 'java' else 'js'
    msg = clean(str(d.get('msg') or '').replace('\n', ' | '), 300)
    if not msg:
        return reply(h, 400, {'error': 'fields'})
    stack = clean(str(d.get('stack') or '').replace('\n', ' | '), 1500)
    dev = clean(d.get('dev'), 120)
    ver = clean(d.get('ver'), 20)
    key = hashlib.sha256((kind + '|' + msg + '|' + stack[:200]).encode()).hexdigest()[:20]
    now = int(time.time())
    notify = False
    with srv.LOCK:
        ensure(srv)
        r = srv.DB.execute('SELECT tg FROM app_err WHERE h=?', (key,)).fetchone()
        if r:
            srv.DB.execute('UPDATE app_err SET n=n+1,last=?,dev=?,ver=? WHERE h=?', (now, dev, ver, key))
        else:
            srv.DB.execute('INSERT INTO app_err(h,kind,msg,stack,dev,ver,n,first,last,tg) VALUES(?,?,?,?,?,?,1,?,?,0)', (key, kind, msg, stack, dev, ver, now, now))
        if not r or now - (r[0] or 0) > 86400:  # yangi xato yoki bir kundan beri aytilmagan
            srv.DB.execute('UPDATE app_err SET tg=? WHERE h=?', (now, key))
            notify = limit('ertg', 20, 3600)  # Telegramni to'ldirib yubormaslik: soatiga 20 tagacha
        srv.DB.execute('DELETE FROM app_err WHERE last<?', (now - 60 * 86400,))
        srv.DB.execute('DELETE FROM app_err WHERE h NOT IN (SELECT h FROM app_err ORDER BY last DESC LIMIT 300)')
    if notify:
        def tell():
            try:
                if srv.BOT.token():
                    for a in srv.BOT.admins():
                        srv.BOT.say(a, ('Ilovada xato (%s): %s\n%s\nAdmin panel > Xatolar' % ('qulash' if kind == 'java' else 'sahifa', msg[:200], dev[:80])).strip())
            except Exception:
                pass
        threading.Thread(target=tell, daemon=True).start()
    return reply(h, 200, {'ok': True})


WINS = ['09:00–12:00', '12:00–16:00', '16:00–20:00']


def deliv(srv, h, d):
    """Tayyor gilam: mijoz yetkazish kuni va vaqtini tasdiqlaydi."""
    key = d.get('key')
    if not (isinstance(key, str) and re.match(r'^[A-Za-z0-9_-]{20,40}$', key)):
        return reply(h, 400, {'error': 'fields'})
    try:
        day, win = int(d.get('day')), int(d.get('win'))
    except Exception:
        return reply(h, 400, {'error': 'fields'})
    if day not in (0, 1) or win not in (0, 1, 2) or not limit('dv:' + h.ip(), 60, 3600):
        return reply(h, 400, {'error': 'fields'})
    with srv.LOCK:
        ensure(srv)
        path, o = find_doc(srv, key)
        if not o:
            return reply(h, 404, {'error': 'notfound'})
        if not authed(srv, okey(o), clean_dev(d.get('device')), d.get('tok')):
            return reply(h, 401, {'error': 'auth'})
        if o.get('status') != 'packed':
            return reply(h, 400, {'error': 'state'})
        tm = time.gmtime(time.time() + TZ + day * 86400)
        txt = ('Bugun' if day == 0 else 'Ertaga') + ' %02d.%02d, %s' % (tm.tm_mday, tm.tm_mon, WINS[win])
        o['deliv'] = {'t': txt, 'ts': int(time.time())}
        note = re.sub(r'\s*\[YETKAZISH:[^\]]*\]', '', o.get('note') or '')
        o['note'] = note + ' [YETKAZISH: %s, mijoz tasdiqladi]' % txt
        srv.put_doc(path, o)
    try:
        push_staff(srv, 'Yetkazish tasdiqlandi #%s' % (o.get('no') or ''), '%s: %s' % (clean(o.get('name'), 30), txt))
        if srv.BOT.token():
            for a in srv.BOT.admins():
                srv.BOT.say(a, 'Yetkazish tasdiqlandi #%s\n%s +%s\n%s\n%s' % (o.get('no') or '', o.get('name'), okey(o), o.get('address'), txt))
    except Exception:
        pass
    return reply(h, 200, {'ok': True, 'dv': txt})


def rate(srv, h, d):
    key = d.get('key')
    try:
        stars = int(d.get('stars'))
    except Exception:
        stars = 0
    if not (isinstance(key, str) and re.match(r'^[A-Za-z0-9_-]{20,40}$', key)) or not 1 <= stars <= 5:
        return reply(h, 400, {'error': 'fields'})
    if not limit('rt:' + h.ip(), 60, 3600):
        return reply(h, 429, {'error': 'limit'})
    with srv.LOCK:
        ensure(srv)
        for (raw,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE ?", ('%' + key + '%',)).fetchall():
            o = json.loads(raw)
            if o.get('appKey') == key:
                if o.get('status') != 'delivered':
                    return reply(h, 400, {'error': 'state'})
                srv.DB.execute('INSERT OR REPLACE INTO app_rate(key,phone,no,name,stars,text,ts) VALUES(?,?,?,?,?,?,?)',
                               (key, okey(o), o.get('no'), clean(o.get('name'), 60), stars, clean(d.get('text'), 300), int(time.time())))
                push_staff(srv, 'Yangi sharh: %d yulduz' % stars, '#%s %s %s' % (o.get('no') or '', clean(o.get('name'), 30), clean(d.get('text'), 80)))
                return reply(h, 200, {'ok': True})
    return reply(h, 404, {'error': 'notfound'})


PRIV = r"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%(n)s - maxfiylik siyosati</title>
<style>body{font:16px/1.55 system-ui,sans-serif;max-width:720px;margin:0 auto;padding:18px;color:#1d1a1a}h1{font-size:24px}h2{font-size:18px;margin-top:26px}a{color:#b8121a}.l{font-size:14px;color:#777}</style></head><body>
<p class="l"><a href="#uz">O'zbekcha</a> · <a href="#ru">Русский</a> · <a href="#en">English</a></p>
<h1 id="uz">%(n)s ilovasi: maxfiylik siyosati</h1>
<h2>Qanday ma'lumot yig'iladi</h2><p>Ism, telefon raqami, manzil, tanlangan shahar, telefon qurilmasining tasodifiy identifikatori va bildirishnoma (push) belgisi, buyurtmalar tarixi va (mijoz ruxsat bersa) buyurtma uchun joylashuv. Mijoz yozgan baho va izoh ham saqlanadi.</p>
<h2>Nima uchun ishlatiladi</h2><p>Gilamni olib ketish va yetkazib berish, buyurtma holatini ko'rsatish, bonus va chegirmalarni hisoblash, mijoz bilan bog'lanish, buyurtma holati va yangiliklar haqida bildirishnoma yuborish va (agar yoqilgan bo'lsa) SMS kod orqali raqamni tasdiqlash uchun. Ma'lumotlar reklama maqsadida uchinchi tomonga sotilmaydi.</p>
<h2>Kimga uzatiladi</h2><p>Faqat xizmat ko'rsatish uchun: %(n)s xodimlari (buyurtmani bajarish uchun) SMS yuboruvchi xizmat (faqat raqam va kod) va bildirishnomalarni yetkazuvchi Google Firebase Cloud Messaging xizmati (faqat qurilma belgisi va xabar matni). Ma'lumotlar bizning serverimizda saqlanadi va himoyalangan ulanish (HTTPS) orqali uzatiladi.</p>
<h2>Saqlash va o'chirish</h2><p>Ma'lumotlar siz ilovadan foydalanayotgan vaqt davomida saqlanadi. Hisobni ilovaning «Profil» bo'limida «Hisobni o'chirish» tugmasi orqali yoki <a href="/ilova-delete">shu sahifada</a> o'chirishingiz mumkin. Ism, raqam, manzil, bonus va baholar o'chiriladi. Bajarilgan buyurtmalarning buxgalteriya yozuvlari qonun talabi bo'yicha qoladi.</p>
<h2>Bog'lanish</h2><p>Savollar uchun: <a href="tel:%(p)s">%(p)s</a></p>
<h1 id="ru">Политика конфиденциальности</h1>
<p>Мы собираем имя, номер телефона, адрес, выбранный город, случайный идентификатор устройства и токен push-уведомлений, историю заказов и (с вашего разрешения) геопозицию для заказа, а также оценки и отзывы. Данные используются только для выполнения заказов, расчёта бонусов, связи с вами и подтверждения номера по SMS; они не продаются третьим лицам. Передаются только сотрудникам %(n)s, SMS-сервису и сервису Google Firebase Cloud Messaging (только токен устройства и текст уведомления). Уведомления можно отключить в настройках телефона. Удалить аккаунт можно в приложении (Профиль, «Удалить аккаунт») или <a href="/ilova-delete">на этой странице</a>: имя, номер, адрес, бонусы и оценки будут удалены; бухгалтерские записи о выполненных заказах сохраняются по закону. Контакт: %(p)s</p>
<h1 id="en">Privacy policy</h1>
<p>We collect your name, phone number, address, chosen city, a random device identifier and push-notification token, order history and (only with your permission) your location for an order, plus ratings and comments. Data is used only to carry out orders, calculate bonuses, contact you and verify your number by SMS; it is never sold to third parties. It is shared only with %(n)s staff, the SMS provider and Google Firebase Cloud Messaging (device token and notification text only), which delivers notifications; you can turn notifications off in your phone settings. You can delete your account in the app (Profile, “Delete account”) or on <a href="/ilova-delete">this page</a>: name, number, address, bonuses and ratings are erased; accounting records of completed orders are kept as required by law. Contact: %(p)s</p>
</body></html>"""
DELP = r"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%(n)s - hisobni o'chirish</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:520px;margin:0 auto;padding:18px;color:#1d1a1a}input,button{font:inherit;width:100%%;padding:12px;margin-top:10px;border-radius:12px;border:1px solid #ccc}button{background:#b8121a;color:#fff;border:0;font-weight:700}#m{margin-top:14px;font-weight:600}a{color:#b8121a}</style></head><body>
<h1>Hisobni o'chirish</h1><p>%(n)s ilovasidagi hisobingiz va shaxsiy ma'lumotlaringiz (ism, raqam, manzil, bonus, baholar) o'chiriladi. <a href="/ilova-privacy">Maxfiylik siyosati</a>.</p>
<input id="p" type="tel" inputmode="numeric" placeholder="Telefon raqamingiz: 90 123 45 67"><input id="c" inputmode="numeric" placeholder="SMS kod" hidden><button id="b">Davom etish</button><div id="m"></div>
<script>
const $=s=>document.querySelector(s);let step=0;
$('#b').onclick=async()=>{const phone=$('#p').value.replace(/\D/g,'');if(phone.length<9)return $('#m').textContent="Raqamni to'liq yozing";
 const body={phone};if(step===1)body.code=$('#c').value.trim();
 try{const r=await fetch('/api/public/delreq',{method:'POST',body:JSON.stringify(body)});const j=await r.json().catch(()=>({}));
  if(!r.ok)return $('#m').textContent=r.status===429?"Ko'p urinish bo'ldi, keyinroq urining":j.error==='code'?"Kod noto'g'ri yoki eskirgan":"Xato. Qayta urinib ko'ring";
  if(j.mode==='code'){step=1;$('#c').hidden=false;$('#m').textContent='SMS kod yuborildi. Uni yozing va yana bosing.'}
  else if(j.mode==='done'){$('#m').textContent="Hisobingiz o'chirildi.";$('#b').hidden=$('#c').hidden=$('#p').hidden=true}
  else{$('#m').textContent="So'rovingiz qabul qilindi. Hisob 3 kun ichida o'chiriladi.";$('#b').hidden=true}}
 catch(e){$('#m').textContent="Internet yo'q"}};
</script></body></html>"""


def pages(srv, h, path):
    with srv.LOCK:
        cfg = config(srv)
    v = {'n': cfg.get('appName') or 'Toza Gilam', 'p': cfg.get('phone') or ''}
    body = (PRIV if path == '/ilova-privacy' else DELP) % {k: re.sub(r'[<>&"]', '', x) for k, x in v.items()}
    return h.send(200, body.encode('utf-8'), 'text/html; charset=utf-8')


def handle(srv, h, path):
    watch_start(srv)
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
    f = {'/api/public/order': order, '/api/public/status': status, '/api/public/hello': hello, '/api/public/img': image,
         '/api/public/otp': otp, '/api/public/verify': verify, '/api/public/delete': delete_me, '/api/public/delreq': delreq, '/api/public/rate': rate, '/api/public/err': errlog, '/api/public/deliv': deliv}.get(path)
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
    bout = gout = ''
    lvout = {}
    with srv.LOCK:
        ensure(srv)
        cfg = config(srv)
        son = sms_on(srv)
        okauth = not (phone and len(dev) >= 12) or authed(srv, phone, dev, d.get('tok'))
        if phone and len(dev) >= 12 and okauth:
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
                bd = mdate(d.get('bday')) if d.get('bday') and not bg else ''
                r0 = srv.DB.execute('SELECT md, ts FROM app_bday WHERE phone=?', (phone,)).fetchone()
                if bd and not r0:
                    srv.DB.execute('INSERT OR IGNORE INTO app_bday(phone,md,ts) VALUES(?,?,?)', (phone, bd, int(time.time())))
                elif bd and r0 and r0[0] != bd and time.time() - r0[1] < 86400:  # xato yozgan bo'lsa, bir kun ichida tuzatish mumkin
                    srv.DB.execute('UPDATE app_bday SET md=? WHERE phone=?', (bd, phone))
                r0 = srv.DB.execute('SELECT md FROM app_bday WHERE phone=?', (phone,)).fetchone()
                bout = r0[0] if r0 else ''
                gn = str(d.get('gender') or '')[:1] if not bg else ''
                g0 = srv.DB.execute('SELECT g, ts FROM app_gender WHERE phone=?', (phone,)).fetchone()
                if gn in ('f', 'm'):
                    if not g0:
                        srv.DB.execute('INSERT OR IGNORE INTO app_gender(phone,g,ts) VALUES(?,?,?)', (phone, gn, int(time.time())))
                    elif g0[0] != gn and time.time() - g0[1] < 86400:  # xato tanlagan bo'lsa, bir kun ichida tuzatish
                        srv.DB.execute('UPDATE app_gender SET g=? WHERE phone=?', (gn, phone))
                g0 = srv.DB.execute('SELECT g FROM app_gender WHERE phone=?', (phone,)).fetchone()
                gout = g0[0] if g0 else ''
                lvout = lv_info(cfg, delivered_counts(srv).get(phone, 0))
                if srv.DB.execute('SELECT 1 FROM app_bonus WHERE phone=?', (phone,)).fetchone():
                    bal = balance(srv, phone, bonus_orders(srv, phone))
        if okauth and len(dev) >= 12:
            fcm_reg(srv, dev, phone, str(d.get('fcm') or '')[:400], clean(d.get('lang'), 4))
        latest = news(srv)
    pub = dict(cfg, defArea=def_area(cfg), smsOn=son, services=[s for s in cfg['services'] if s['on']], promos=[p for p in cfg['promos'] if p['on']])
    return reply(h, 200, {'ok': True, 'auth': okauth, 'config': pub, 'bonus': bal, 'news': localize(latest, clean(d.get('lang'), 4)), 'ref': refout, 'bday': bout, 'gender': gout, 'lv': lvout})


# ---------- FCM: zudlik bilan bildirishnoma (Firebase Cloud Messaging) ----------
FCM_BASE = os.environ.get('GILAM_FCM_BASE', 'https://fcm.googleapis.com')
FCM_TOK = {'t': '', 'exp': 0}
FCM_SEEN = {}
FCM_TXT = re.compile(r'^[A-Za-z0-9_:\-]{50,400}$')
STAT_TXT = {
    'new': ("Zakazingiz qabul qilindi", "Gilamlaringizni olib ketishga tayyorlanmoqda.", "Заказ принят", "Мы готовимся забрать ваши ковры.", "Order accepted", "We are getting ready to pick up your carpets."),
    'washing': ("Gilamlaringiz yuvilmoqda", "Yuvish jarayoni boshlandi.", "Ковры стираются", "Процесс стирки начался.", "Washing in progress", "Your carpets are being washed."),
    'washed': ("Gilamlaringiz yuvildi", "Quritish va o'rash qoldi.", "Ковры выстираны", "Осталось высушить и упаковать.", "Carpets washed", "Drying and packing are next."),
    'packed': ("Gilamlaringiz tayyor", "Yetkazish vaqtini ilovada tasdiqlang.", "Ковры готовы", "Подтвердите время доставки в приложении.", "Carpets are ready", "Please confirm the delivery time in the app."),
    'delivered': ("Zakaz yetkazildi", "Rahmat! Xizmatimizni baholang.", "Заказ доставлен", "Спасибо! Оцените наш сервис.", "Order delivered", "Thank you! Please rate our service."),
    'cancelled': ("Zakaz bekor qilindi", "Savollar bo'lsa, biz bilan bog'laning.", "Заказ отменён", "Если есть вопросы, свяжитесь с нами.", "Order cancelled", "Contact us if you have questions."),
}


def fcm_cfg(srv):
    try:
        return json.loads(srv.meta('app_fcm') or '{}')
    except Exception:
        return {}


def fcm_on(srv):
    c = fcm_cfg(srv)
    return bool(c.get('on') and c.get('sa'))


def fcm_save(srv, c):
    srv.set_meta('app_fcm', json.dumps(c))


def fcm_reg(srv, dev, phone, tok, lang):
    """Ilova bergan FCM belgisini saqlaydi (o'zgarmasa bazaga yozilmaydi)."""
    if not tok or not FCM_TXT.match(tok) or len(dev) < 12:
        return
    key = (tok, phone, lang)
    if FCM_SEEN.get(dev) == key:
        return
    if len(FCM_SEEN) > 50000:
        FCM_SEEN.clear()
    FCM_SEEN[dev] = key
    srv.DB.execute('DELETE FROM app_fcm WHERE tok=? AND dev<>?', (tok, dev))
    srv.DB.execute('INSERT OR REPLACE INTO app_fcm(dev,phone,tok,lang,ts) VALUES(?,?,?,?,?)', (dev, phone, tok, lang or 'uz', int(time.time())))


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def _fcm_access(sa):
    """Google OAuth: xizmat hisobi kaliti bilan imzolangan JWT -> access token (openssl orqali)."""
    now = time.time()
    if FCM_TOK['t'] and FCM_TOK['exp'] - 120 > now and FCM_TOK.get('id') == sa.get('client_email'):
        return FCM_TOK['t'], ''
    uri = os.environ.get('GILAM_FCM_TOKEN_URL') or sa.get('token_uri') or 'https://oauth2.googleapis.com/token'
    head = b64u(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
    claim = b64u(json.dumps({'iss': sa['client_email'], 'scope': 'https://www.googleapis.com/auth/firebase.messaging', 'aud': uri,
                             'iat': int(now), 'exp': int(now) + 3300}).encode())
    import subprocess, tempfile
    fd, path = tempfile.mkstemp(prefix='fk')
    try:
        os.chmod(path, 0o600)
        with os.fdopen(fd, 'w') as f:
            k = sa['private_key'].replace('\\n', '\n').replace('\r', '').strip()
            m = re.match(r'^-----BEGIN ([A-Z ]+)-----(.*?)-----END ([A-Z ]+)-----$', k, re.S)
            if m:  # qatorlar buzilgan bo'lsa ham to'g'ri PEM qilib tiklaydi
                b = re.sub(r'\s+', '', m.group(2))
                k = '-----BEGIN %s-----\n%s\n-----END %s-----' % (m.group(1), '\n'.join(b[i:i + 64] for i in range(0, len(b), 64)), m.group(3))
            f.write(k + '\n')
        p = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', path], input=(head + '.' + claim).encode(), capture_output=True, timeout=15)
    except Exception as e:
        return '', 'Kalitni o\'qib bo\'lmadi: %s' % str(e)[:60]
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass
    if p.returncode != 0 or not p.stdout:
        kb = re.sub(r'-----[A-Z ]+-----|\s', '', sa['private_key'].replace('\\n', ''))
        bad = len(re.findall(r'[^A-Za-z0-9+/=]', kb))
        return '', "Maxfiy kalit buzilgan: uzunligi %d (to'g'risi ~1624), noto'g'ri belgi %d. JSON faylni qaytadan to'liq nusxalang." % (len(kb), bad)
    jwt = head + '.' + claim + '.' + b64u(p.stdout)
    req = urllib.request.Request(uri, urllib.parse.urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': jwt}).encode())
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            j = json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read() or b'{}')
        except Exception:
            j = {}
        return '', 'Google kirishni rad etdi (%s): %s' % (e.code, str(j.get('error_description') or j.get('error') or '')[:80])
    except Exception as e:
        return '', 'Google bilan aloqa yo\'q: %s' % str(e)[:60]
    if not j.get('access_token'):
        return '', 'Google token bermadi.'
    FCM_TOK.update(t=j['access_token'], exp=now + int(j.get('expires_in') or 3600), id=sa.get('client_email'))
    return FCM_TOK['t'], ''


FCM_LK = threading.Lock()  # xabar-v1
FCM_TL = threading.local()


def fcm_access(sa):
    with FCM_LK:  # bir vaqtda faqat bitta oqim Google'dan ruxsat so'raydi
        return _fcm_access(sa)


def _fcm_post(path, body, hd):
    """Ochiq ulanishdan qayta foydalanadi (har xabarga yangi ulanish ochilmaydi). Qaytaradi: (kod, matn)."""
    import http.client
    u = urllib.parse.urlsplit(FCM_BASE)
    for n in (0, 1):
        c, old = getattr(FCM_TL, 'c', None), True
        if c is None:
            c, old = (http.client.HTTPSConnection if u.scheme == 'https' else http.client.HTTPConnection)(u.netloc, timeout=15), False
        try:
            FCM_TL.c = c
            c.request('POST', path, body, hd)
            r = c.getresponse()
            raw = r.read().decode('utf-8', 'replace')
            if r.will_close:
                c.close()
                FCM_TL.c = None
            return r.status, raw
        except Exception:
            try:
                c.close()
            finally:
                FCM_TL.c = None
            if not old or n:
                raise


def fcm_one(sa, tok, data):
    """Bitta qurilmaga. Qaytaradi: 'ok' | 'gone' (belgi eskirgan) | xato matni."""
    at, err = fcm_access(sa)
    if not at:
        return err or 'oauth'
    body = {'message': {'token': tok, 'data': {k: str(v) for k, v in data.items()}, 'android': {'priority': 'HIGH', 'ttl': '86400s'}, 'webpush': {'headers': {'Urgency': 'high', 'TTL': '86400'}}}}
    try:
        code, raw = _fcm_post('/v1/projects/%s/messages:send' % sa['project_id'], json.dumps(body).encode(),
                              {'Authorization': 'Bearer ' + at, 'Content-Type': 'application/json; charset=UTF-8'})
    except Exception as e:
        return 'Tarmoq: %s' % str(e)[:60]
    if code == 200:
        return 'ok'
    if code == 404 or 'UNREGISTERED' in raw:
        return 'gone'
    if code == 401:
        FCM_TOK['exp'] = 0
    return 'FCM xatosi (%s) %s' % (code, raw[:100])


def fcm_send(srv, targets, make):
    """targets: [(tok, lang)]; make(lang) -> data dict. Alohida oqimda, qulfsiz (sekin tarmoq so'rovlari)."""
    def run():
        with srv.LOCK:
            c = fcm_cfg(srv)
            sa = c.get('sa') if c.get('on') else None
        if not sa or not targets:
            return
        from concurrent.futures import ThreadPoolExecutor
        cache = {}
        for _, lg in targets:
            if lg not in cache:
                cache[lg] = make(lg)

        row = [0]  # ketma-ket xatolar: Google butunlay ishlamasa, behuda urinilmaydi

        def one(t):
            r = 'Google javob bermayapti'
            for w in (0, 1, 3, 8):
                if row[0] > 200:
                    break
                if w:
                    time.sleep(w)
                r = fcm_one(sa, t[0], cache[t[1]])
                if r in ('ok', 'gone'):
                    row[0] = 0
                    break
                if r.startswith(('FCM xatosi (400)', 'FCM xatosi (403)')):
                    break
                row[0] += 1
            return t[0], r
        ok = bad = 0
        gone = []
        last = ''
        with ThreadPoolExecutor(min(24, len(targets))) as ex:
            for tok, r in ex.map(one, targets):
                if r == 'ok':
                    ok += 1
                elif r == 'gone':
                    gone.append(tok)
                else:
                    bad += 1
                    last = r
        with srv.LOCK:
            for tok in gone:
                srv.DB.execute('DELETE FROM app_fcm WHERE tok=?', (tok,))
                srv.DB.execute('DELETE FROM app_fcmw WHERE tok=?', (tok,))
            c = fcm_cfg(srv)
            c['sent'], c['fail'], c['err'] = c.get('sent', 0) + ok, c.get('fail', 0) + bad, last if bad else c.get('err', '') if ok == 0 else ''
            fcm_save(srv, c)
    threading.Thread(target=run, daemon=True).start()


def fcm_targets(srv, phone=None):
    if phone:
        rows = srv.DB.execute('SELECT tok,lang FROM app_fcm WHERE phone=?', (phone,)).fetchall()
    else:
        rows = srv.DB.execute('SELECT tok,lang FROM app_fcm').fetchall()
    return [(t, lg or 'uz') for t, lg in rows]


def push_news(srv, item):
    if not fcm_on(srv):
        return
    items = {}

    def make(lg):
        if lg not in items:
            n = localize([item], lg)[0]
            items[lg] = {'title': n.get('title', ''), 'text': n.get('text', ''), 'nid': n['id'], 'img': '1' if n.get('img') else ''}
        return items[lg]
    fcm_send(srv, fcm_targets(srv), make)


def lang_txt(t, lg):
    return t[2] if lg == 'ru' else t[4] if lg == 'en' else (cyr(t[0]) if lg == 'uzc' else t[0])


def bonus_txt(lg, bal):
    s = '{:,}'.format(bal).replace(',', ' ')
    t = {'uz': ("Sizga bonus qo'shildi!", 'Bonusingiz: %s so\'m' % s), 'ru': ('Вам начислен бонус!', 'Ваш бонус: %s сум' % s),
         'en': ('You got a bonus!', 'Your bonus: %s UZS' % s)}
    if lg == 'uzc':
        return {'title': cyr(t['uz'][0]), 'text': 'Бонусингиз: %s сўм' % s, 'bonus': bal}
    a = t.get(lg) or t['uz']
    return {'title': a[0], 'text': a[1], 'bonus': bal}


def push_bonus_many(srv, bals):
    """Ko'p mijozga o'z bonusi haqida: hammasi bitta yuborishda."""
    if not fcm_on(srv):
        return
    rows = srv.DB.execute('SELECT tok,lang,phone FROM app_fcm').fetchall()
    fcm_send(srv, [(t, (lg or 'uz', bals[p])) for t, lg, p in rows if bals.get(p, 0) > 0], lambda k: bonus_txt(*k))


def push_bonus(srv, phone, bal):
    if not fcm_on(srv) or bal <= 0:
        return
    s = '{:,}'.format(bal).replace(',', ' ')

    def make(lg):
        t = {'uz': ("Sizga bonus qo'shildi!", 'Bonusingiz: %s so\'m' % s), 'ru': ('Вам начислен бонус!', 'Ваш бонус: %s сум' % s),
             'en': ('You got a bonus!', 'Your bonus: %s UZS' % s)}
        if lg == 'uzc':
            return {'title': cyr(t['uz'][0]), 'text': 'Бонусингиз: %s сўм' % s, 'bonus': bal}
        a = t.get(lg) or t['uz']
        return {'title': a[0], 'text': a[1], 'bonus': bal}
    fcm_send(srv, fcm_targets(srv, phone), make)


def push_status(srv, phone, st, no, pid=None):
    if not fcm_on(srv) or st not in STAT_TXT:
        return
    T = STAT_TXT[st]

    def make(lg):
        title = T[2] if lg == 'ru' else T[4] if lg == 'en' else (cyr(T[0]) if lg == 'uzc' else T[0])
        text = T[3] if lg == 'ru' else T[5] if lg == 'en' else (cyr(T[1]) if lg == 'uzc' else T[1])
        r = {'title': title + (' #%s' % no if no else ''), 'text': text, 'open': 'orders'}
        if pid:
            r['pid'] = pid  # tayyor gilam rasmi (ilova /api/public/img orqali oladi)
        return r
    fcm_send(srv, fcm_targets(srv, phone), make)


def push_t(srv, phone, T, extra=None):
    """T = (uz sarlavha, uz matn, ru sarlavha, ru matn, en sarlavha, en matn). phone bo'sh bo'lsa, hammaga."""
    if not fcm_on(srv):
        return

    def make(lg):
        r = {'title': T[2] if lg == 'ru' else T[4] if lg == 'en' else (cyr(T[0]) if lg == 'uzc' else T[0]),
             'text': T[3] if lg == 'ru' else T[5] if lg == 'en' else (cyr(T[1]) if lg == 'uzc' else T[1])}
        r.update(extra or {})
        return r
    fcm_send(srv, fcm_targets(srv, phone or None), make)


def push_t_to(srv, phones, T):
    """Ko'p mijozga bir xil matn (bayram): bitta yuborish."""
    if not fcm_on(srv) or not phones:
        return
    targets, ph = [], list(phones)
    for i in range(0, len(ph), 500):
        part = ph[i:i + 500]
        targets += [(tk, lg or 'uz') for tk, lg in srv.DB.execute('SELECT tok,lang FROM app_fcm WHERE phone IN (%s)' % ','.join('?' * len(part)), part).fetchall()]

    def make(lg):
        return {'title': T[2] if lg == 'ru' else T[4] if lg == 'en' else (cyr(T[0]) if lg == 'uzc' else T[0]),
                'text': T[3] if lg == 'ru' else T[5] if lg == 'en' else (cyr(T[1]) if lg == 'uzc' else T[1])}
    if targets:
        fcm_send(srv, targets, make)


def push_staff(srv, title, text):
    """Rahbar (va CRM'ga kirgan xodim) brauzeri/telefoniga: yangi zakaz, sharh, o'chirish so'rovi."""
    try:
        if not fcm_on(srv):
            return
        rows = srv.DB.execute('SELECT tok FROM app_fcmw').fetchall()
        if rows:
            fcm_send(srv, [(r[0], 'uz') for r in rows], lambda lg: {'title': title, 'text': text})
    except Exception as e:
        sys.stderr.write('push_staff: %r\n' % (e,))


def web_cfg(srv):
    try:
        return json.loads(srv.meta('app_fcmweb') or '{}')
    except Exception:
        return {}


def web_set(srv, d):
    raw = str(d.get('cfg') or '')
    ali = {'xabarlarsenderid': 'messagingSenderId', 'ilovaidentifikatori': 'appId', 'ilovaid': 'appId', 'apikaliti': 'apiKey', 'loyihaid': 'projectId'}
    got = {}
    for k, v in re.findall(r'["\']?([A-Za-z][A-Za-z ]{1,30})["\']?\s*:\s*["\']([^"\']*)["\']', raw):
        k = k.strip()
        got[ali.get(k.replace(' ', '').lower(), k)] = v
    keys = ('apiKey', 'authDomain', 'projectId', 'storageBucket', 'messagingSenderId', 'appId')
    cfg = {k: got[k][:120] for k in keys if k in got}
    vapid = str(d.get('vapid') or '').strip()
    if not all(k in cfg for k in ('apiKey', 'projectId', 'messagingSenderId', 'appId')) or (vapid and not re.match(r'^[A-Za-z0-9_\-]{60,120}$', vapid)):
        return False
    srv.set_meta('app_fcmweb', json.dumps({'cfg': cfg, 'vapid': vapid}))
    return True


SW_JS = r"""importScripts('https://www.gstatic.com/firebasejs/10.12.2/firebase-app-compat.js','https://www.gstatic.com/firebasejs/10.12.2/firebase-messaging-compat.js');
var q=new URL(self.location.href).searchParams,c={};try{c=JSON.parse(q.get('c')||'{}')}catch(e){}
firebase.initializeApp(c);
firebase.messaging().onBackgroundMessage(function(p){var d=p.data||{};return self.registration.showNotification(d.title||'Toza Gilam',{body:d.text||'',tag:d.tag||'tg',renotify:true})});
self.addEventListener('notificationclick',function(e){e.notification.close();e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(function(l){for(var i=0;i<l.length;i++){if(l[i].url.indexOf('/ilova-admin')>0&&l[i].focus)return l[i].focus()}return clients.openWindow('/ilova-admin')}))});
"""


WATCH = {'on': False, 'key': None}


def app_changed(srv, known):
    """Ilova zakazlari: (appKey, holat, zakaz). Holati o'zgarmaganlarni to'liq o'qimaydi (baza katta bo'lganda tez)."""
    ep, cur = srv.meta('epoch'), int(srv.meta('ver', 0) or 0)
    since = WATCH.get('v', 0) if WATCH.get('e') == ep and known else 0  # faqat oxirgi marta ko'rilgandan keyin o'zgargan yozuvlar
    try:
        rows = srv.DB.execute("SELECT json_extract(data,'$.appKey'), json_extract(data,'$.status'), json_extract(data,'$.pickup'), path FROM docs WHERE ver>? AND coll IN ('orders','borders') AND json_extract(data,'$.appKey') IS NOT NULL", (since,)).fetchall()
        WATCH['e'], WATCH['v'] = ep, cur
    except Exception:
        rows = None
    out = []
    if rows is None:
        for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE '%\"appKey\"%'").fetchall():
            o = json.loads(x)
            if o.get('appKey'):
                st = o.get('status') or ''
                out.append((o['appKey'], 'wait' if o.get('pickup') is True and st == 'new' else st, o))
        return out
    for k, s0, pk, path in rows:
        st = s0 or ''
        if pk == 1 and st == 'new':
            st = 'wait'
        if known.get(k) == st:
            continue
        r = srv.DB.execute('SELECT data FROM docs WHERE path=?', (path,)).fetchone()
        if r:
            out.append((k, st, json.loads(r[0])))
    return out


def watch(srv):
    """CRM'da zakaz holati o'zgarsa (yuvilmoqda, tayyor, yetkazildi...), ilovasi bor mijozga zudlik bilan xabar."""
    while True:
        time.sleep(4)
        try:
            with srv.LOCK:
                ensure(srv)
                if not fcm_on(srv):
                    WATCH['key'] = None
                    continue
                key = (srv.meta('epoch'), srv.meta('ver', 0))
                if key == WATCH['key']:
                    continue
                WATCH['key'] = key
                known = dict(srv.DB.execute('SELECT key, st FROM app_pst').fetchall())
                first = not known
                cfg = config(srv)
                todo = []
                for k, st, o in app_changed(srv, known):
                    if known.get(k) == st:
                        continue
                    srv.DB.execute('INSERT OR REPLACE INTO app_pst(key,st) VALUES(?,?)', (k, st))
                    if first or k not in known and st in ('wait', 'new'):
                        continue
                    ph = okey(o)
                    if st != 'wait' and ph:
                        todo.append((ph, st, o.get('no'), o))
                for ph, st, no, o in todo:
                    push_status(srv, ph, st, no, pic_id(srv, o.get('appKey')) if st in ('washed', 'packed') else None)
                    if st == 'delivered' and cfg.get('lvOn'):
                        try:
                            n = delivered_counts(srv).get(ph, 0)
                            if n > 0 and lv_idx(cfg, n) > lv_idx(cfg, n - 1) and gift_once(srv, ph, 'lv%d' % lv_idx(cfg, n), 0, int(time.time())):
                                nm = cfg['levels'][lv_idx(cfg, n)]['n']
                                push_t(srv, ph, ('Yangi daraja: %s!' % nm, 'Tabriklaymiz, siz endi «%s» darajasidasiz.' % nm, 'Новый уровень: %s!' % nm, 'Поздравляем, ваш уровень теперь «%s».' % nm,
                                                 'New level: %s!' % nm, 'Congratulations, you are now at level «%s».' % nm), {'open': 'home'})
                        except Exception as e:
                            sys.stderr.write('lv push: %r\n' % (e,))
                    if st == 'delivered':
                        rw = srv.DB.execute('SELECT inviter FROM app_ref WHERE phone=? AND paid=0', (ph,)).fetchone()
                        if rw and rw[0]:
                            inv = rw[0]
                            before = balance(srv, inv, bonus_orders(srv, inv))
                            REF_T.pop(inv, None)
                            ref_settle(srv, inv, cfg)
                            after = balance(srv, inv, bonus_orders(srv, inv))
                            if after > before:
                                push_bonus(srv, inv, after)
        except Exception as e:
            sys.stderr.write('fcm watch: %r\n' % (e,))


def fwd_cfg(srv):
    """Buxoro kabi alohida filial zakazlarini boshqa CRM (Fayz) ga yuborish sozlamasi: meta app_fwd = {"u": manzil, "k": kalit}."""
    try:
        c = json.loads(srv.meta('app_fwd') or '{}')
    except Exception:
        c = {}
    return c if isinstance(c, dict) and c.get('u') and c.get('k') else {}


def fwd_call(c, path, body):
    req = urllib.request.Request(c['u'].rstrip('/') + path, json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 {'X-Ext-Key': c['k'], 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b'{}')


def fwd_try(srv, path):
    """Bitta zakazni Fayz CRM ga yuboradi (kalit bo'yicha takrorlanmaydi). Muvaffaqiyatsiz bo'lsa, fwd_loop qayta uradi."""
    with srv.LOCK:
        c = fwd_cfg(srv)
        r = srv.DB.execute('SELECT data FROM docs WHERE path=?', (path,)).fetchone()
        o = json.loads(r[0]) if r else None
    if not c or not o or o.get('fok') or not o.get('fwd'):
        return
    body = {k: o.get(k) for k in ('appKey', 'name', 'phone', 'address', 'note', 'createdAt', 'area', 'slot', 'geo', 'disc')}
    try:
        res = fwd_call(c, '/api/ext/order', body)
    except Exception as e:
        sys.stderr.write('fwd: %r\n' % (e,))
        return
    if not res.get('ok'):
        return
    with srv.LOCK:
        r = srv.DB.execute('SELECT data FROM docs WHERE path=?', (path,)).fetchone()
        if r:
            o = json.loads(r[0])
            o['fok'], o['no'] = 1, res.get('no') or o.get('no')
            srv.put_doc(path, o)


FWD_KEYS = ('status', 'pickup', 'items', 'total', 'paid', 'no', 'pays', 'col')


def fwd_loop(srv):
    """Fayz CRM dagi holatni ilovadagi nusxaga ko'chiradi (status, summa, to'lov): shunda bildirishnoma, daraja va bonuslar ishlayveradi."""
    while True:
        time.sleep(6)
        try:
            with srv.LOCK:
                c = fwd_cfg(srv)
                docs = [(p, json.loads(x)) for p, x in srv.DB.execute("SELECT path,data FROM docs WHERE coll='borders' AND data LIKE '%\"fwd\"%'").fetchall()] if c else []
            if not docs:
                continue
            for p, o in docs:
                if not o.get('fok') and o.get('status') == 'new':
                    fwd_try(srv, p)
            live = [(p, o) for p, o in docs if o.get('fok') and o.get('appKey') and o.get('status') not in ('delivered', 'cancelled')]
            for i in range(0, len(live), 40):
                part = live[i:i + 40]
                res = fwd_call(c, '/api/ext/status', {'keys': [o['appKey'] for p, o in part]})
                if not res.get('ok'):
                    continue
                m = res.get('orders') or {}
                with srv.LOCK:
                    for p, o in part:
                        r = srv.DB.execute('SELECT data FROM docs WHERE path=?', (p,)).fetchone()
                        if not r:
                            continue
                        cur = json.loads(r[0])
                        n = m.get(cur.get('appKey'))
                        new = dict(cur)
                        if n is None:
                            new['status'] = 'cancelled'
                        else:
                            for k in FWD_KEYS:
                                if k in n:
                                    new[k] = n[k]
                        if new != cur:
                            srv.put_doc(p, new)
        except Exception as e:
            sys.stderr.write('fwd loop: %r\n' % (e,))


def pic_id(srv, key):
    r = srv.DB.execute('SELECT id FROM app_pic WHERE key=?', (key,)).fetchone() if key else None
    return r[0] if r else None


def pic_del(srv, key):
    old = pic_id(srv, key)
    if old:
        srv.DB.execute('DELETE FROM app_img WHERE id=?', (old,))
    srv.DB.execute('DELETE FROM app_pic WHERE key=?', (key,))


def pic_save(srv, key, data):
    """Zakazga tayyor gilam rasmi. Raqam tasodifiy (taxmin qilib bo'lmasin) va yangiliklar belgisiga tegmaydi."""
    pic_del(srv, key)
    pid = 0
    for _ in range(20):
        pid = 10 ** 13 + secrets.randbelow(9 * 10 ** 14)
        if not srv.DB.execute('SELECT 1 FROM app_img WHERE id=?', (pid,)).fetchone():
            break
    srv.DB.execute('INSERT INTO app_img(id,data) VALUES(?,?)', (pid, data))
    srv.DB.execute('INSERT OR REPLACE INTO app_pic(key,id,ts) VALUES(?,?,?)', (key, pid, int(time.time())))
    return pid


def find_order(srv, key):
    if not key:
        return None
    for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE ?", ('%' + key + '%',)).fetchall():
        o = json.loads(x)
        if o.get('appKey') == key:
            return o
    return None


def som(n):
    return '{:,}'.format(int(n)).replace(',', ' ')


def add_bonus(srv, phone, add):
    """Bonusga qo'shadi (ishlatilgani hisobga olinadi). Yangi qoldiqni qaytaradi."""
    rows = bonus_orders(srv, phone)
    have = balance(srv, phone, rows)
    srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (phone, have + add + used_bonus(rows, phone), int(time.time())))
    return have + add


def gift_once(srv, phone, kind, yr, now):
    return srv.DB.execute('INSERT OR IGNORE INTO app_gift(phone,kind,yr,ts) VALUES(?,?,?,?)', (phone, kind, yr, now)).rowcount > 0


def perks(srv, now=None):
    """Kuniga bir marta: tug'ilgan kun bonusi, bayram bonusi, uzoq vaqt kelmagan mijozga eslatma. Qulf ichida chaqiriladi."""
    now = int(now or time.time())
    cfg = config(srv)
    tm = time.gmtime(now + TZ)
    md, yr = '%02d-%02d' % (tm.tm_mon, tm.tm_mday), tm.tm_year
    out = {'bday': 0, 'hol': 0, 'rem': 0}
    # 1) tug'ilgan kun (29-fevral: kabisa bo'lmagan yilda 28-fevralda)
    if cfg.get('bdayOn'):
        leap = yr % 4 == 0 and (yr % 100 != 0 or yr % 400 == 0)
        days = (md, '02-29') if md == '02-28' and not leap else (md,)
        bon = cfg.get('bdayBonus') or 0
        for ph, ts in srv.DB.execute('SELECT phone, ts FROM app_bday WHERE md IN (%s)' % ','.join('?' * len(days)), days).fetchall():
            if now - ts < 30 * 86400 or not srv.DB.execute('SELECT 1 FROM app_users WHERE phone=?', (ph,)).fetchone():
                continue  # tug'ilgan kunni bugun yozib, bugunoq bonus olib bo'lmaydi
            if not gift_once(srv, ph, 'bd', yr, now):
                continue
            nb = add_bonus(srv, ph, bon) if bon else 0
            s = som(bon)
            push_t(srv, ph, ("Tug'ilgan kuningiz bilan!", ("Sizga %s so'm bonus sovg'a qildik. Toza Gilam jamoasi tabriklaydi!" % s) if bon else "Toza Gilam jamoasi sizni chin dildan tabriklaydi!",
                             'С днём рождения!', ('Дарим вам бонус %s сум. Команда Toza Gilam поздравляет!' % s) if bon else 'Команда Toza Gilam сердечно поздравляет вас!',
                             'Happy birthday!', ('A bonus of %s UZS is our gift to you. Toza Gilam team congratulates you!' % s) if bon else 'The Toza Gilam team wishes you a happy birthday!'),
                   {'bonus': nb} if nb else None)
            out['bday'] += 1
    # 2) bayram (hamma ilova mijoziga, bir marta)
    for hd in cfg.get('holidays') or []:
        if not hd.get('on') or hd.get('d') != md or hd.get('y') not in (0, None, yr) or not gift_once(srv, '*', 'H' + md, yr, now):
            continue
        bon = hd.get('bonus') or 0
        phones = [p for (p,) in srv.DB.execute("SELECT DISTINCT phone FROM app_users WHERE phone<>''").fetchall()]
        if hd.get('g') in ('f', 'm'):
            gs = dict(srv.DB.execute('SELECT phone,g FROM app_gender').fetchall())
            phones = [p for p in phones if gs.get(p) == hd['g']]
        if bon:
            srv.DB.execute('BEGIN')
            try:
                for ph in phones:
                    add_bonus(srv, ph, bon)
            finally:
                srv.DB.execute('COMMIT')
        s, nm = som(bon), hd.get('n') or 'Bayram'
        base = hd.get('t') or ("Toza Gilam jamoasi sizni tabriklaydi!" if not bon else "Bayram sovg'asi: %s so'm bonus qo'shildi." % s)
        push_t_to(srv, phones, ('%s muborak!' % nm, base, 'С праздником!', ('Команда Toza Gilam поздравляет вас!' if not bon else 'Праздничный подарок: бонус %s сум.' % s),
                                'Happy holiday!', ('The Toza Gilam team congratulates you!' if not bon else 'A holiday gift: bonus of %s UZS.' % s)))
        out['hol'] += 1
    # 3) uzoq vaqt kelmagan mijozga eslatma
    if cfg.get('remOn') and fcm_on(srv):
        out['rem'] = remind(srv, cfg, now)
    return out


def remind(srv, cfg, now):
    days = cfg.get('remDays') or 180
    cut = (now - days * 86400) * 1000
    last_del, last_any = {}, {}
    for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders')").fetchall():
        o = json.loads(x)
        ph, ts, st = okey(o), o.get('createdAt') or 0, o.get('status')
        if not ph or st == 'cancelled':
            continue
        last_any[ph] = max(last_any.get(ph, 0), ts)
        if st == 'delivered':
            last_del[ph] = max(last_del.get(ph, 0), ts)
    have = set(p for (p,) in srv.DB.execute("SELECT DISTINCT phone FROM app_fcm WHERE phone<>''").fetchall())
    cand = sorted((last_del[p], p) for p in last_del if p in have and last_any.get(p, 0) < cut)
    sent = 0
    bon = cfg.get('remBonus') or 0
    for ts, ph in cand[:300]:
        r = srv.DB.execute("SELECT ts FROM app_gift WHERE phone=? AND kind='rem' AND yr=0", (ph,)).fetchone()
        if r and now - r[0] < days * 86400:
            continue
        srv.DB.execute("INSERT OR REPLACE INTO app_gift(phone,kind,yr,ts) VALUES(?,?,?,?)", (ph, 'rem', 0, now))
        mo = max(1, (now - ts // 1000) // (30 * 86400))
        nb = add_bonus(srv, ph, bon) if bon else 0
        s = som(bon)
        uz = cfg.get('remText') or ("Oxirgi yuvishdan %d oy o'tdi. Toza Gilam xizmatingizda!" % mo)
        push_t(srv, ph, ('Gilamingizni yuvish vaqti keldi', uz + ((" Sizga %s so'm bonus qo'shildi." % s) if bon else ''),
                         'Пора постирать ковёр', 'С последней стирки прошло %d мес. Toza Gilam к вашим услугам!' % mo + ((' Вам начислен бонус %s сум.' % s) if bon else ''),
                         'Time to wash your carpet', 'It has been %d months since your last wash. Toza Gilam is at your service!' % mo + ((' A bonus of %s UZS was added.' % s) if bon else '')),
               dict({'open': 'services'}, **({'bonus': nb} if nb else {})))
        sent += 1
    return sent


def perk_loop(srv):
    """Kuniga bir marta, Toshkent vaqti bilan 10:00-20:00 oralig'ida (kechasi xabar bormasin)."""
    while True:
        time.sleep(600)
        try:
            tm = time.gmtime(time.time() + TZ)
            day = time.strftime('%Y-%m-%d', tm)
            if not 10 <= tm.tm_hour < 20:
                continue
            with srv.LOCK:
                ensure(srv)
                if srv.meta('app_perk', '') == day:
                    continue
                srv.set_meta('app_perk', day)
                r = perks(srv)
                srv.set_meta('app_perk_n', json.dumps(r))
                for (k, i) in srv.DB.execute('SELECT key, id FROM app_pic WHERE ts<?', (int(time.time()) - 90 * 86400,)).fetchall():
                    pic_del(srv, k)
        except Exception as e:
            sys.stderr.write('perk_loop: %r\n' % (e,))


def bk_loop(srv):
    """Har kuni 03:00 dan keyin bazaning mahalliy nusxasi (oxirgi 7 tasi saqlanadi). Ilova jadvallari ham shu bazada."""
    while True:
        time.sleep(600)
        try:
            tm = time.gmtime(time.time() + 5 * 3600)
            day = time.strftime('%Y-%m-%d', tm)
            with srv.LOCK:
                if tm.tm_hour < 3 or srv.meta('app_bk', '') == day:
                    continue
                srv.set_meta('app_bk', day)
                srv.make_backup('auto')
                olds = sorted(f for f in os.listdir(srv.BDIR) if f.startswith('auto-') and f.endswith('.db'))
                for f in olds[:-7]:
                    os.remove(os.path.join(srv.BDIR, f))
        except Exception as e:
            sys.stderr.write('bk_loop: %r\n' % (e,))


def backup_info(srv):
    try:
        files = [f for f in os.listdir(srv.BDIR) if f.endswith('.db')]
    except Exception:
        files = []
    try:
        adm = len(srv.BOT.admins())
    except Exception:
        adm = 0
    return {'tg': srv.meta('tg_bk', ''), 'auto': srv.meta('app_bk', ''), 'files': len(files), 'admins': adm}


def backup_now(srv, mode):
    if mode == 'tg':
        adm = srv.BOT.admins()
        if not adm:
            return False
        srv.BOT.send_backup(adm)
        return True
    srv.make_backup('crm')
    return True


ST_UZ = {'new': 'Yangi', 'washing': 'Yuvilmoqda', 'washed': 'Yuvildi', 'packed': 'Tayyor', 'delivered': 'Yetkazildi', 'cancelled': 'Bekor'}


def gs_sheets(srv):
    """Google Sheets'ga (CRM'ning mavjud yuborishi bilan birga) ilova varaqlari."""
    ensure(srv)
    tz = lambda ts: time.strftime('%Y-%m-%d %H:%M', time.gmtime((int(ts) / 1000 if int(ts) > 10 ** 11 else int(ts)) + 5 * 3600)) if ts else ''
    us, bal = [], {}
    inv = dict((a, b) for a, b in srv.DB.execute('SELECT phone, inviter FROM app_ref').fetchall())
    gm = dict(srv.DB.execute('SELECT phone,g FROM app_gender').fetchall())
    cfg = config(srv)
    dc = delivered_counts(srv)
    for ph, nm, ar, lg, ver, fi, la, op in srv.DB.execute(
            "SELECT phone, MAX(name), MAX(area), MAX(lang), MAX(ver), MIN(first), MAX(last), SUM(opens) FROM app_users WHERE phone<>'' GROUP BY phone ORDER BY MAX(last) DESC LIMIT 5000").fetchall():
        try:
            b = balance(srv, ph, bonus_orders(srv, ph))
        except Exception:
            b = 0
        n = srv.DB.execute('SELECT COUNT(*) FROM app_fcm WHERE phone=?', (ph,)).fetchone()[0]
        us.append(['+' + ph, nm or '', ar or '', lg or '', ver or '', tz(fi), tz(la), op or 0, b, ('+' + inv[ph]) if inv.get(ph) else '', 'ha' if n else '', {'f': 'Ayol', 'm': 'Erkak'}.get(gm.get(ph), ''), (cfg['levels'][lv_idx(cfg, dc.get(ph, 0))]['n'] if cfg.get('lvOn') else '')])
    rt = [[tz(ts), no or '', nm or '', '+' + ph if ph else '', st, tx or ''] for ph, no, nm, st, tx, ts in srv.DB.execute('SELECT phone,no,name,stars,text,ts FROM app_rate ORDER BY ts DESC LIMIT 5000').fetchall()]
    rf = [['+' + ph, '+' + iv, tz(ts), 'ha' if paid else "yo'q"] for ph, iv, ts, paid in srv.DB.execute('SELECT phone,inviter,ts,paid FROM app_ref ORDER BY ts DESC LIMIT 5000').fetchall()]
    bx = []
    for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll='borders'").fetchall():
        o = json.loads(x)
        bx.append([tz(o.get('createdAt')), o.get('no') or '', o.get('area') or '', o.get('name') or '', '+' + okey(o), o.get('address') or '', ST_UZ.get(o.get('status'), o.get('status') or ''),
                   sum((i.get('sum') or 0) for i in o.get('items') or []), 'ha' if o.get('paid') else "yo'q", (o.get('deliv') or {}).get('t', ''), (o.get('note') or '')[:200]])
    bx.sort(reverse=True)
    return {
        'Filial zakazlari': {'head': ['Sana', '№', 'Filial', 'Mijoz', 'Telefon', 'Manzil', 'Holat', 'Narx', "To'langan", 'Yetkazish', 'Izoh'], 'rows': bx, 'text': [0, 4], 'money': [7]},
        'Ilova mijozlar': {'head': ['Telefon', 'Ism', 'Shahar', 'Til', 'Versiya', 'Birinchi kirgan', 'Oxirgi kirgan', 'Kirishlar', "Bonus qoldig'i", 'Taklif qilgan', 'Push', 'Jins', 'Daraja'], 'rows': us, 'text': [0, 5, 6, 9], 'money': [8]},
        'Ilova baholar': {'head': ['Sana', 'Zakaz №', 'Mijoz', 'Telefon', 'Yulduz', 'Izoh'], 'rows': rt, 'text': [0, 3]},
        'Ilova takliflar': {'head': ['Taklif qilingan', 'Taklif qilgan', 'Sana', "Bonus berildi"], 'rows': rf, 'text': [0, 1, 2]},
    }


def watch_start(srv):
    if not WATCH['on']:
        WATCH['on'] = True
        threading.Thread(target=watch, args=(srv,), daemon=True).start()
        threading.Thread(target=bk_loop, args=(srv,), daemon=True).start()
        threading.Thread(target=perk_loop, args=(srv,), daemon=True).start()
        threading.Thread(target=fwd_loop, args=(srv,), daemon=True).start()


def fcm_check(srv, phone):
    """Xizmat hisobi bilan Google'ga kirib ko'radi; telefon berilsa, sinov xabarini yuboradi."""
    with srv.LOCK:
        c = fcm_cfg(srv)
        sa = c.get('sa')
        targets = fcm_targets(srv, phone) if phone else []
    if not sa:
        return
    FCM_TOK['exp'] = 0
    at, err = fcm_access(sa)
    with srv.LOCK:
        c = fcm_cfg(srv)
        c['tested'], c['err'] = bool(at), err
        if not at:
            c['on'] = False
        fcm_save(srv, c)
    if at and targets:
        was = c.get('on')
        res = [fcm_one(sa, t, {'title': 'Toza Gilam', 'text': lang_txt(("Sinov xabari: bildirishnoma ishlayapti", '', "Тест: уведомления работают", '', "Test: notifications work"), l)}) for t, l in targets[:5]]
        with srv.LOCK:
            c = fcm_cfg(srv)
            bad = [r for r in res if r not in ('ok', 'gone')]
            c['err'] = bad[0] if bad else ''
            c['test'] = {'sent': sum(1 for r in res if r == 'ok'), 'n': len(res)}
            fcm_save(srv, c)
    elif at and phone:
        with srv.LOCK:
            c = fcm_cfg(srv)
            c['test'] = {'sent': 0, 'n': 0}
            fcm_save(srv, c)


def fcm_set(srv, d):
    """Xizmat hisobi JSON'ini saqlaydi (faqat serverda; ilovaga yoki panelga qaytarilmaydi)."""
    c = fcm_cfg(srv)
    raw = str(d.get('json') or '').strip()
    if raw:
        try:
            j = json.loads(raw)
            sa = {k: str(j[k]) for k in ('project_id', 'client_email', 'private_key')}
            sa['token_uri'] = str(j.get('token_uri') or 'https://oauth2.googleapis.com/token')
            assert 'BEGIN' in sa['private_key'] and sa['client_email'].endswith('.com') and re.match(r'^[a-z0-9\-]{4,40}$', sa['project_id'])
            assert sa['token_uri'].startswith('https://')
        except Exception:
            return False
        c = {'sa': sa, 'tested': False, 'on': False, 'sent': 0, 'fail': 0, 'err': ''}
    c['on'] = bool(d.get('on')) and bool(c.get('tested')) and bool(c.get('sa'))
    fcm_save(srv, c)
    return True


def order_scan(srv, digits, sep):
    """Yangi zakaz uchun kerak: (kutayotgan zakaz bormi, oxirgi raqam, raqam band-yo'qligini tekshiruvchi, bonusli zakazlar).
    Butun baza o'qilmaydi (indekslar orqali): baza kattalashganda zakaz berish sekinlashmasligi uchun."""
    try:
        dup = False
        for pk, ph in srv.DB.execute("SELECT json_extract(data,'$.phoneKey'), json_extract(data,'$.phone') FROM docs WHERE json_extract(data,'$.status')='new' AND json_extract(data,'$.pickup')=1 AND coll IN ('orders','borders')").fetchall():
            if phone998(pk or ph) == digits:
                dup = True
                break
        sq = "COALESCE(json_extract(data,'$.sep'),0)" + ('=1' if sep else '<>1')
        r = srv.DB.execute("SELECT json_extract(data,'$.no') FROM docs WHERE coll IN ('orders','borders') AND " + sq + " ORDER BY json_extract(data,'$.createdAt') DESC LIMIT 1").fetchone()
        last = int(r[0]) if r and str(r[0]).isdigit() else 0

        class Used(object):
            def __contains__(self, n):
                return srv.DB.execute("SELECT 1 FROM docs WHERE json_extract(data,'$.no') IN (?,?) AND coll IN ('orders','borders') AND " + sq + " LIMIT 1", (n, str(n))).fetchone() is not None
        brows = bonus_orders(srv, digits)
        return dup, last, Used(), brows
    except Exception as e:
        sys.stderr.write('order_scan sekin yo\'l: %r\n' % (e,))
    num = lambda o: int(o['no']) if str(o.get('no', '')).isdigit() else 0
    allr = all_orders(srv)
    dup = any(o.get('pickup') is True and o.get('status') == 'new' and okey(o) == digits for o in allr)
    nrows = [o for o in allr if (o.get('sep') is True) == sep] if sep else [o for o in allr if o.get('sep') is not True]
    last = num(max(nrows, key=lambda o: o.get('createdAt') or 0)) if nrows else 0
    return dup, last, {num(o) for o in nrows}, allr


def cancelled_bonus_fix(srv, digits):
    """Bekor qilingan zakazdagi bonus yangisiga o'tadi: eskisi tiklansa ikki marta ayrilmaydi."""
    if not any(o.get('status') == 'cancelled' for o in bonus_orders(srv, digits)):
        return
    try:
        rows = srv.DB.execute("SELECT path,data FROM docs WHERE coll IN ('orders','borders') AND json_extract(data,'$.status')='cancelled' AND json_extract(data,'$.bonusSum')>0").fetchall()
    except Exception:
        rows = srv.DB.execute("SELECT path,data FROM docs WHERE coll IN ('orders','borders')").fetchall()
    for path, raw in rows:
        x = json.loads(raw)
        if x.get('status') == 'cancelled' and x.get('bonusSum') and okey(x) == digits:
            x['bonusSum'] = 0
            srv.put_doc(path, x)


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
        if not cfg['orderOn']:
            return reply(h, 403, {'error': 'closed', 'msg': cfg['closedMsg']})
        if not authed(srv, digits, clean_dev(d.get('device')), d.get('tok')):
            return reply(h, 401, {'error': 'auth'})
        area = clean(d.get('area'), 30)
        sep = bool(area) and area in (cfg.get('sepAreas') or [])
        dup, last_no, used, rows = order_scan(srv, digits, sep)
        if dup:
            return reply(h, 200, {'ok': True, 'dup': True})
        fwd = sep and bool(fwd_cfg(srv))  # filial boshqa CRM ga yo'naltiriladi (Fayz)
        coll = 'borders' if sep else 'orders'
        if not limit('tel:' + digits, 4, 86400) or not limit('ip:' + h.ip(), 60, 3600) or not limit('all', 3000, 86400):
            return reply(h, 429, {'error': 'limit'})
        no = last_no + 1
        while no in used:
            no += 1
        grant(srv, digits, cfg, clean_dev(d.get('device')))
        cancelled_bonus_fix(srv, digits)
        bon = 0 if fwd else balance(srv, digits, rows)
        pct = max([p['pct'] for p in cfg['promos'] if p['on']] + [lv_info(cfg, delivered_counts(srv).get(digits, 0)).get('pct', 0)] or [0])
        note = 'Mobil ilova orqali'
        for part in (clean(d.get('items'), 900), clean(d.get('note'), 200)):
            if part:
                note += '. ' + part
        extra = {}
        slot = clean(d.get('slot'), 40)
        if slot:
            note += ". Olib ketish: " + slot
            extra['slot'] = slot
        try:
            geo = d.get('geo')
            la, lo = round(float(geo[0]), 5), round(float(geo[1]), 5)
            if -90 <= la <= 90 and -180 <= lo <= 180 and cfg['geoOn']:
                note += ". Joylashuv: https://maps.google.com/?q=%s,%s" % (la, lo)
                extra['geo'] = [la, lo]
                extra['locs'] = [{'t': now, 'by': 'Mijoz (ilova)', 'v': '%s, %s' % (la, lo)}]  # CRM kartasi, marshrut va xarita shuni ishlatadi
        except Exception:
            pass
        if bon:
            low = max(cfg['bonusMin'], bon)
            extra.update(bonusSum=bon, bonusMin=low)
            note += ". BONUS: %s so'm (%s so'mdan yuqori zakazga)" % (format(bon, ',').replace(',', ' '), format(low, ',').replace(',', ' '))
        if pct:
            extra.update(disc=pct, discM=1)
        if d.get('fast'):
            extra['fast'] = True
            note += '. SROCHNI (2 kunda tayyor)'
        extra['pk'] = bool(d.get('pk', 1))
        key = secrets.token_urlsafe(18)
        o = dict({'no': no, 'name': name, 'phone': '+' + digits, 'phoneKey': digits, 'address': addr, 'note': note, 'items': [], 'total': 0,
                  'status': 'new', 'paid': False, 'pickup': True, 'createdAt': now, 'by': 'app', 'byName': 'Mobil ilova',
                  'log': [{'t': now, 'by': 'Mobil ilova', 'st': 'new'}], 'appKey': key}, **extra)
        if sep:
            o['sep'] = True
            o['area'] = area
        if fwd:
            o['fwd'] = 1
            for k in ('slot', 'geo'):
                if extra.get(k):
                    o[k] = extra[k]
        opath = coll + '/app' + secrets.token_hex(8)
        srv.put_doc(opath, o)
        if not sep and srv.get_doc('clients/' + digits) is None:
            srv.put_doc('clients/' + digits, {'name': name, 'phone': '+' + digits, 'address': addr, 'updatedAt': now})
    if sep:  # alohida filial: CRM'ga tushmaydi, faqat rahbarga xabar (admin panelda ko'rinadi)
        try:
            push_staff(srv, '%s: yangi zakaz #%s' % (area, o.get('no') or ''), '%s, %s' % (clean(o.get('name'), 40), clean(o.get('address'), 60)))
            if srv.BOT.token():
                for a in srv.BOT.admins():
                    srv.BOT.say(a, '%s: yangi zakaz #%s\n%s\n+%s\n%s\nAdmin panel > Filial zakazlari' % (area, o.get('no') or '', o.get('name'), digits, o.get('address')))
        except Exception as e:
            sys.stderr.write('app_order sep: %r\n' % (e,))
        if fwd:
            threading.Thread(target=fwd_try, args=(srv, opath), daemon=True).start()
        return reply(h, 200, {'ok': True, 'no': no, 'key': key})
    try:
        srv.BOT.staff_event(None, o)
        push_staff(srv, 'Yangi zakaz #%s' % (o.get('no') or ''), '%s, %s' % (clean(o.get('name'), 40), clean(o.get('address'), 60)))
    except Exception as e:
        sys.stderr.write('app_order bot: %r\n' % (e,))
    try:
        with srv.LOCK:
            srv.push_event(None, o, None)
    except Exception as e:
        sys.stderr.write('app_order push: %r\n' % (e,))
    return reply(h, 200, {'ok': True, 'no': no, 'key': key})


def fresh_couriers(srv):
    """Oxirgi 3 daqiqada joylashuv yuborgan dostavchilar (CRM kuryer ilovasi app_track jadvaliga yozadi)."""
    try:
        now = int(time.time())
        out = {}
        for uid, name, t, la, lo in srv.DB.execute('SELECT uid,name,t,lat,lng FROM app_track WHERE t>=? ORDER BY t', (now - 180,)).fetchall():
            out[uid] = (name, t, la, lo)
        return out
    except Exception:
        return {}


def courier_for(ent, fresh):
    """Mijozga faqat shu zakazga biriktirilgan (yoki yetkazishga tayyor zakazda yagona faol) dostavchining joyi ko'rsatiladi."""
    st, who = ent.get('st'), ent.get('_as') or ''
    if st not in ('wait', 'packed'):
        return None
    if who:
        c = fresh.get(who)
    elif st == 'packed' and len(fresh) == 1:
        c = list(fresh.values())[0]
    else:
        c = None
    if not c:
        return None
    r = {'la': round(c[2], 5), 'ln': round(c[3], 5), 't': c[1], 'n': (str(c[0] or '').split() or [''])[0][:20]}
    g = ent.get('_g')
    try:
        la, lo = float(g[0]), float(g[1])
        dy, dx = math.radians(la - c[2]), math.radians(lo - c[3])
        a = math.sin(dy / 2) ** 2 + math.cos(math.radians(c[2])) * math.cos(math.radians(la)) * math.sin(dx / 2) ** 2
        km = 6371 * 2 * math.asin(math.sqrt(a)) * 1.3  # yo'l egri-bugri: to'g'ri chiziqdan ~30% uzun
        r.update(g=[round(la, 5), round(lo, 5)], km=round(km, 1), eta=max(1, round(km / 25 * 60)))
    except Exception:
        pass
    return r


def status(srv, h, d):
    if not limit('st:' + h.ip(), 1500, 600):
        return reply(h, 429, {'error': 'limit'})
    ks = d.get('keys')
    keys = {k for k in (ks if isinstance(ks, list) else [])[:30] if isinstance(k, str) and len(k) >= 20}
    out = {}
    if keys:
        with srv.LOCK:  # holatlar xaritasi baza o'zgarmaguncha keshda (har so'rovda hamma zakaz o'qilmaydi)
            ensure(srv)
            key = (srv.meta('epoch'), srv.meta('ver', 0))
            smap = {}
            try:  # so'ralgan zakazlargina indeks orqali olinadi
                ks_ = list(keys)
                for ak, st, pk, no, tot, dv, asg, geo in srv.DB.execute("SELECT json_extract(data,'$.appKey'), json_extract(data,'$.status'), json_extract(data,'$.pickup'), json_extract(data,'$.no'), json_extract(data,'$.total'), json_extract(data,'$.deliv.t'), json_extract(data,'$.assignedTo'), json_extract(data,'$.geo') FROM docs WHERE json_extract(data,'$.appKey') IN (%s) AND coll IN ('orders','borders')" % ','.join('?' * len(ks_)), ks_).fetchall():
                    try:
                        g = json.loads(geo) if isinstance(geo, str) else None
                    except Exception:
                        g = None
                    smap[ak] = {'st': 'wait' if pk == 1 and st == 'new' else st, 'no': no, 'total': tot or 0, 'dv': dv or '', '_as': asg or '', '_g': g}
            except Exception:
                if SCACHE['key'] != key:
                    m = {}
                    for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE '%\"appKey\"%'"):
                        o = json.loads(x)
                        if o.get('appKey'):
                            st = o.get('status')
                            m[o['appKey']] = {'st': 'wait' if o.get('pickup') is True and st == 'new' else st, 'no': o.get('no'), 'total': o.get('total') or 0, 'dv': (o.get('deliv') or {}).get('t', ''), '_as': o.get('assignedTo') or '', '_g': o.get('geo')}
                    SCACHE['key'], SCACHE['map'] = key, m
                smap = SCACHE['map']
            pics = dict(srv.DB.execute('SELECT key,id FROM app_pic WHERE key IN (%s)' % ','.join('?' * len(keys)), list(keys)).fetchall())
        fresh = fresh_couriers(srv)
        for k in keys:
            if k in smap:
                ent = smap[k]
                out[k] = dict({a: b for a, b in ent.items() if not a.startswith('_')}, pic=pics.get(k, 0))
                cr = courier_for(ent, fresh)
                if cr:
                    out[k]['cr'] = cr
        for k in keys - set(out):  # CRM'dan o'chirilgan zakaz ilovada "Kutilmoqda" bo'lib qolmasin
            out[k] = {'st': 'cancelled', 'no': None, 'total': 0, 'dv': ''}
    return reply(h, 200, {'ok': True, 'orders': out})


def admin(srv, h, path):
    try:
        d = h.body()  # X-CRM sarlavhasi shart (boshqa saytdan so'rov yuborib bo'lmaydi)
    except Exception:
        h.close_connection = True
        return h.send(400, {'error': 'bad'})
    pending = None
    try:
        with srv.LOCK:
            me, s = h.auth()
            if not me:
                return h.send(401, {'error': 'login'})
            lite = s.get('role') != 'admin'  # xodim: faqat tayyor gilam rasmi
            if lite and path not in ('/api/appadmin/sdata', '/api/appadmin/spic'):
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
                    tr = {}
                    for lg in ('ru', 'en'):
                        t2, x2 = clean(d.get(lg + 't'), 60), clean(d.get(lg + 'x'), 500)
                        if t2 or x2:
                            tr[lg] = {'t': t2, 'x': x2}
                    if d.get('app') is False and not d.get('tg'):
                        return h.send(400, {'error': 'bad'})
                    if d.get('app') is not False:
                        add_news(srv, title, text, True, img, tr)
                    if d.get('tg') and srv.BOT.token():
                        chats, admins = srv.BOT.recipients(''), srv.BOT.admins()
                        if chats:
                            body = '\n\n'.join(x for x in (title, text) if x)
                            threading.Thread(target=tg_send, args=(srv, chats, admins, body, img), daemon=True).start()
            elif path == '/api/appadmin/bonus':
                now = int(time.time())
                if d.get('all'):
                    bals = {}
                    srv.DB.execute('BEGIN')
                    add = money(d.get('sum'), 10000000)
                    try:
                        for (p,) in srv.DB.execute('SELECT DISTINCT phone FROM app_users').fetchall():
                            rows = bonus_orders(srv, p)
                            have = balance(srv, p, rows)
                            srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, have + add + used_bonus(rows, p), now))
                            bals[p] = have + add
                    except Exception:
                        srv.DB.execute('ROLLBACK')
                        raise
                    srv.DB.execute('COMMIT')
                    if add > 0:
                        push_bonus_many(srv, bals)
                else:
                    p = phone998(d.get('phone'))
                    if not p:
                        return h.send(400, {'error': 'phone'})
                    rows = bonus_orders(srv, p)
                    have = balance(srv, p, rows)
                    srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, money(d.get('sum'), 10000000) + used_bonus(rows, p), now))
                    if money(d.get('sum'), 10000000) > have:
                        push_bonus(srv, p, money(d.get('sum'), 10000000))
            elif path == '/api/appadmin/sms':
                n = sms_cfg(srv)
                email, pw = clean(d.get('email'), 80), str(d.get('pass') or '')[:80]
                changed = email != n.get('email', '') or bool(pw)
                n.update(email=email, **{'from': clean(d.get('from'), 20)})
                if pw:
                    n['pass'] = pw
                t = clean(d.get('text'), 160)
                n['text'] = t if '{kod}' in t else DEFAULT_SMS
                if changed:
                    n.pop('token', None)
                    n['tested'] = False
                dp, dc = phone998(d.get('demo')), re.sub(r'\D', '', str(d.get('demoCode') or ''))
                n['demo'], n['demoCode'] = (dp, dc) if dp and len(dc) == 5 else ('', '')
                n['on'] = bool(d.get('on')) and bool(n.get('tested'))  # sinovsiz yoqib bo'lmaydi: mijozlar qulflanib qolmasin
                srv.set_meta('app_sms', json.dumps(n))
            elif path == '/api/appadmin/smstest':
                pending = phone998(d.get('phone'))
                if not pending:
                    return h.send(400, {'error': 'phone'})
            elif path == '/api/appadmin/fcm':
                if not fcm_set(srv, d):
                    return h.send(400, {'error': 'json'})
            elif path == '/api/appadmin/backup':
                if not backup_now(srv, 'tg' if d.get('mode') == 'tg' else 'local'):
                    return h.send(400, {'error': 'noadmin'})
            elif path == '/api/appadmin/fcmweb':
                if not web_set(srv, d):
                    return h.send(400, {'error': 'web'})
            elif path == '/api/appadmin/webtoken':
                tk = str(d.get('tok') or '')
                if not FCM_TXT.match(tk):
                    return h.send(400, {'error': 'tok'})
                srv.DB.execute('INSERT OR REPLACE INTO app_fcmw(tok,who,ts) VALUES(?,?,?)', (tk, str((me or {}).get('login') or '')[:40] if isinstance(me, dict) else '', int(time.time())))
            elif path == '/api/appadmin/fcmtest':
                pending = ('fcm', phone998(d.get('phone')))
            elif path == '/api/appadmin/bx':
                key = clean(d.get('key'), 80)
                bp, bo = find_doc(srv, key)
                if not bo or bp.split('/')[0] != 'borders':
                    return h.send(404, {'error': 'order'})
                if d.get('del'):
                    pic_del(srv, key)
                    srv.del_doc(bp)
                else:
                    now = int(time.time() * 1000)
                    if d.get('st') in ('new', 'washing', 'washed', 'packed', 'delivered', 'cancelled') and d.get('st') != bo.get('status'):
                        bo['status'] = d['st']
                        bo['log'] = (bo.get('log') or []) + [{'t': now, 'by': 'Admin panel', 'st': d['st']}]
                        bo['pickup'] = False if d['st'] != 'new' else bo.get('pickup')
                    if 'total' in d:
                        sm = money(d.get('total'), 100000000)
                        bo['items'] = [{'name': 'Filial zakazi', 'sum': sm, 'qty': 1}] if sm else []
                        bo['total'] = int(round(sm * (1 - (bo.get('disc') or 0) / 100.0)))
                    if 'paid' in d:
                        bo['paid'] = bool(d.get('paid'))
                    srv.put_doc(bp, bo)
            elif path == '/api/appadmin/errclr':
                srv.DB.execute('DELETE FROM app_err')
            elif path == '/api/appadmin/perks':
                r = perks(srv)
                srv.set_meta('app_perk', time.strftime('%Y-%m-%d', time.gmtime(time.time() + TZ)))
                srv.set_meta('app_perk_n', json.dumps(r))
            elif path in ('/api/appadmin/pic', '/api/appadmin/spic'):
                key = clean(d.get('key'), 80)
                o = find_order(srv, key)
                if not o:
                    return h.send(404, {'error': 'order'})
                if d.get('del'):
                    pic_del(srv, key)
                else:
                    img = jpeg(d.get('img'))
                    if not img:
                        return h.send(400, {'error': 'bad'})
                    pid = pic_save(srv, key, img)
                    if o.get('status') in ('washed', 'packed') and okey(o):
                        push_status(srv, okey(o), o['status'], o.get('no'), pid)
            elif path == '/api/appadmin/user':
                p = phone998(d.get('phone'))
                if p and d.get('del'):
                    purge(srv, p)
            elif path not in ('/api/appadmin/data', '/api/appadmin/sdata'):
                return h.send(404, {'error': 'notfound'})
            if not pending:
                return h.send(200, {'ok': True, 'ords': ords_list(srv)} if lite else data(srv))
        if isinstance(pending, tuple):
            fcm_check(srv, pending[1])
            with srv.LOCK:
                return h.send(200, data(srv))
        # sinov SMS: tarmoq so'rovi qulf ichida emas
        ok, err = sms_send(srv, pending, (sms_cfg(srv).get('text') or DEFAULT_SMS).replace('{kod}', '12345'))
        with srv.LOCK:
            n = sms_cfg(srv)
            n['tested'] = bool(ok and n.get('email') and n.get('pass'))
            srv.set_meta('app_sms', json.dumps(n))
            return h.send(200, data(srv))
    except Exception as e:
        sys.stderr.write('app_admin: %r\n' % (e,))
        return h.send(500, {'error': 'server'})


def ords_list(srv):
    """Ilovadan kelgan oxirgi zakazlar (tayyor gilam rasmi uchun)."""
    ords = []
    try:  # faqat oxirgi 60 tasi o'qiladi
        for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND json_extract(data,'$.appKey') IS NOT NULL ORDER BY json_extract(data,'$.createdAt') DESC LIMIT 60").fetchall():
            ords.append(json.loads(x))
    except Exception:
        for (x,) in srv.DB.execute("SELECT data FROM docs WHERE coll IN ('orders','borders') AND data LIKE '%\"appKey\"%'").fetchall():
            o = json.loads(x)
            if o.get('appKey'):
                ords.append(o)
    ords.sort(key=lambda o: o.get('createdAt') or 0, reverse=True)
    pics = set(k for (k,) in srv.DB.execute('SELECT key FROM app_pic').fetchall())
    return [{'key': o['appKey'], 'no': o.get('no'), 'name': o.get('name') or '', 'phone': okey(o), 'st': o.get('status') or '', 'pic': o['appKey'] in pics, 'ts': o.get('createdAt') or 0} for o in ords[:60]]


def data(srv):
    cnt = {}
    try:
        for pk, ph in srv.DB.execute("SELECT json_extract(data,'$.phoneKey'), json_extract(data,'$.phone') FROM docs WHERE coll IN ('orders','borders') AND json_extract(data,'$.by')='app'").fetchall():
            k = phone998(pk or ph)
            cnt[k] = cnt.get(k, 0) + 1
    except Exception:
        cnt = {}
        for o in all_orders(srv):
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
    gmap = dict(srv.DB.execute('SELECT phone,g FROM app_gender').fetchall())
    gen = {'f': 0, 'm': 0, 'n': 0, 'by': {}}
    for u in lst:
        g = gmap.get(u['phone'], '')
        u['g'] = g
        k = g if g in ('f', 'm') else 'n'
        gen[k] += 1
        a = gen['by'].setdefault(u['area'] or '-', {'f': 0, 'm': 0, 'n': 0})
        a[k] += 1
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
    sm = sms_cfg(srv)
    rt = srv.DB.execute('SELECT COUNT(*), COALESCE(AVG(stars),0) FROM app_rate').fetchone()
    ords = ords_list(srv)
    try:
        pn = json.loads(srv.meta('app_perk_n', '{}') or '{}')
    except Exception:
        pn = {}
    gift = {'bday': srv.DB.execute('SELECT COUNT(*) FROM app_bday').fetchone()[0], 'last': srv.meta('app_perk', ''), 'n': pn}
    lvc = {}
    cfg0 = config(srv)
    for ph, n in delivered_counts(srv).items():
        i = lv_idx(cfg0, n)
        lvc[i] = lvc.get(i, 0) + 1
    bord = []
    for x in srv.DB.execute("SELECT data FROM docs WHERE coll='borders'").fetchall():
        o = json.loads(x[0])
        bord.append({'key': o.get('appKey'), 'no': o.get('no'), 'name': o.get('name'), 'phone': okey(o), 'addr': o.get('address'), 'note': o.get('note'), 'st': o.get('status'),
                     'sum': sum((i.get('sum') or 0) for i in o.get('items') or []), 'paid': bool(o.get('paid')), 'disc': o.get('disc') or 0, 'bonus': o.get('bonusSum') or 0,
                     'ts': o.get('createdAt') or 0, 'area': o.get('area') or '', 'dv': (o.get('deliv') or {}).get('t', ''), 'pic': bool(pic_id(srv, o.get('appKey')))})
    bord.sort(key=lambda o: o['ts'], reverse=True)
    errs = [{'kind': k, 'msg': m, 'stack': s, 'dev': dv, 'ver': v, 'n': n, 'first': f, 'last': l} for k, m, s, dv, v, n, f, l in srv.DB.execute('SELECT kind,msg,stack,dev,ver,n,first,last FROM app_err ORDER BY last DESC LIMIT 100').fetchall()]
    return {'ok': True, 'ords': ords, 'gift': gift, 'gender': gen, 'errs': errs, 'bord': bord[:200], 'lvc': lvc, 'cfg': config(srv), 'stats': stats, 'users': lst[:500], 'news': items, 'tg': tg,
            'sms': {'demo': ('+' + sm['demo']) if sm.get('demo') else '', 'demoCode': sm.get('demoCode', ''), 'on': bool(sm.get('on')), 'email': sm.get('email', ''), 'from': sm.get('from', ''), 'text': sm.get('text') or DEFAULT_SMS,
                    'hasPass': bool(sm.get('pass')), 'tested': bool(sm.get('tested')), 'sent': sm.get('sent', 0), 'fail': sm.get('fail', 0), 'err': sm.get('err', '')},
            'delreqs': [{'phone': p, 'ts': ts} for p, ts in srv.DB.execute('SELECT phone,ts FROM app_delreq ORDER BY ts DESC LIMIT 100').fetchall()],
            'rates': [{'no': no, 'name': nm, 'stars': st, 'text': tx, 'ts': ts, 'phone': ph} for ph, no, nm, st, tx, ts in srv.DB.execute('SELECT phone,no,name,stars,text,ts FROM app_rate ORDER BY ts DESC LIMIT 100').fetchall()],
            'backup': backup_info(srv),
            'fcm': {'on': fcm_on(srv), 'has': bool(fcm_cfg(srv).get('sa')), 'tested': bool(fcm_cfg(srv).get('tested')), 'project': (fcm_cfg(srv).get('sa') or {}).get('project_id', ''),
                    'sent': fcm_cfg(srv).get('sent', 0), 'fail': fcm_cfg(srv).get('fail', 0), 'err': fcm_cfg(srv).get('err', ''), 'test': fcm_cfg(srv).get('test'),
                    'devices': srv.DB.execute('SELECT COUNT(*) FROM app_fcm').fetchone()[0],
                    'web': {'cfg': web_cfg(srv).get('cfg'), 'vapid': web_cfg(srv).get('vapid'), 'n': srv.DB.execute('SELECT COUNT(*) FROM app_fcmw').fetchone()[0]}},
            'rateN': rt[0], 'rateAvg': round(rt[1], 2)}


STAFF = r"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tayyor gilam rasmi</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f3f3;color:#1d1a1a;font:15px/1.4 system-ui,sans-serif}
header{background:#b8121a;color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center}header a{color:#fff;text-decoration:none;font-weight:600}
main{padding:12px 16px 40px;max-width:640px;margin:auto}.card{background:#fff;border:1px solid #e4dede;border-radius:14px;padding:14px;margin-bottom:10px}
label{display:block;font-size:12px;color:#777;margin:8px 0 3px}input{width:100%;padding:10px;border:1px solid #d8d0d0;border-radius:10px;font:15px system-ui}
.btn{display:block;text-align:center;border:0;border-radius:12px;background:#b8121a;color:#fff;font:700 15px system-ui;padding:12px 16px;width:100%;margin-top:8px}.btn.alt{background:#fff;color:#b8121a;border:1.5px solid #b8121a}
.row{display:flex;justify-content:space-between;gap:8px;align-items:center}.mut{color:#777;font-size:12px}[hidden]{display:none!important}
#msg{position:fixed;left:50%;bottom:30px;transform:translateX(-50%);background:#1d1a1a;color:#fff;border-radius:20px;padding:10px 18px;width:max-content;max-width:90vw}
</style></head><body>
<header><b>Tayyor gilam rasmi</b><a href="/">← CRM</a></header>
<div id="login" hidden><main><div class="card"><b>CRM login va parolingiz bilan kiring</b><label>Login</label><input id="l" autocapitalize="none"><label>Parol</label><input id="p" type="password"><button class="btn" id="go">Kirish</button></div></main></div>
<main id="app" hidden></main><div id="msg" hidden></div>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ST={new:'Yangi',washing:'Yuvilmoqda',washed:'Yuvildi',packed:'Tayyor',delivered:'Yetkazildi',cancelled:'Bekor'};let D={ords:[]};
function msg(t){const m=$('#msg');m.textContent=t;m.hidden=false;clearTimeout(m.t);m.t=setTimeout(()=>m.hidden=true,2500)}
async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'X-CRM':'1','Content-Type':'application/json'},body:JSON.stringify(body||{})});
  const j=await r.json().catch(()=>({}));if(!r.ok){const e=new Error(j.error||r.status);e.code=r.status;throw e}return j}
function draw(){const l=D.ords.filter(o=>o.st!=='delivered'&&o.st!=='cancelled'||o.pic);
  $('#app').innerHTML='<div class="card"><b>Zakazga rasm tanlang</b><p class="mut">Zakaz «yuvildi» yoki «tayyor» bo\'lganda mijozning telefoniga rasmli xabar boradi. Zakaz hozir shu holatda bo\'lsa, rasm yuklanishi bilan darrov boradi.</p></div>'+
  (l.map(o=>`<div class="card"><div class="row"><b>№${esc(o.no)} · ${esc(o.name)}</b><span class="mut">${esc(ST[o.st]||o.st)}</span></div><label class="btn alt"><input type="file" accept="image/*" data-pk="${esc(o.key)}" hidden>${o.pic?'📷 Rasm bor · almashtirish':'📷 Rasm tanlash'}</label></div>`).join('')||'<div class="card mut">Hozircha faol zakaz yo\'q.</div>')}
async function load(){try{D=await api('/api/appadmin/sdata');$('#login').hidden=true;$('#app').hidden=false;draw()}catch(e){if(e.code===401||e.code===403){$('#app').hidden=true;$('#login').hidden=false}else msg('Xato. Internetni tekshiring.')}}
document.addEventListener('click',async e=>{if(e.target.id==='go'){try{await api('/api/login',{login:$('#l').value,pass:$('#p').value});load()}catch(x){msg('Login yoki parol xato')}}});
document.addEventListener('change',e=>{const k=e.target.dataset&&e.target.dataset.pk;if(!k||!e.target.files[0])return;
  const im=new Image(),url=URL.createObjectURL(e.target.files[0]);
  im.onload=async()=>{const s=Math.min(1,1080/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.round(im.width*s);c.height=Math.round(im.height*s);
    const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(im,0,0,c.width,c.height);URL.revokeObjectURL(url);
    let p,q=.85;do{p=c.toDataURL('image/jpeg',q);q-=.15}while(p.length>600000&&q>.3);
    msg('Yuklanmoqda...');try{D=await api('/api/appadmin/spic',{key:k,img:p});draw();msg('Saqlandi')}catch(x){msg('Xato: '+x.message)}};
  im.onerror=()=>msg("Rasmni o'qib bo'lmadi");im.src=url});
load();
</script></body></html>"""


def staff_page(h):
    return h.send(200, STAFF.encode('utf-8'), 'text/html; charset=utf-8', [('X-Frame-Options', 'DENY')])


def page(h):
    if 'sw=1' in (getattr(h, 'path', '') or ''):
        return h.send(200, SW_JS.encode('utf-8'), 'application/javascript; charset=utf-8', [('Cache-Control', 'no-store')])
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
@media(min-width:900px){body{font-size:16px}header{padding:14px max(24px,calc((100vw - 1180px)/2))}nav{justify-content:center;flex-wrap:wrap}nav button{flex:none;padding:14px 18px;font-size:14px}
main{max-width:1180px;padding:20px 24px 100px;display:grid;grid-template-columns:repeat(auto-fill,minmax(400px,1fr));gap:12px;align-items:start}main>.card{margin:0}main>:not(.card){grid-column:1/-1}main>.stats{grid-column:1/-1;grid-template-columns:repeat(4,1fr)}
#save{left:50%;right:auto;width:420px;transform:translateX(-50%)}#login main{display:block;max-width:420px}}
</style></head><body>
<header><b>Mijoz ilovasi</b><a href="/">← CRM</a></header>
<div id="login" hidden><main><div class="card"><b>Rahbar sifatida kiring</b><label>Login</label><input id="l" autocapitalize="none"><label>Parol</label><input id="p" type="password"><button class="btn" id="go">Kirish</button></div></main></div>
<div id="app" hidden><nav></nav><main></main><button class="btn" id="save" hidden>Saqlash</button></div>
<div id="msg" hidden></div>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const som=n=>String(Math.round(n||0)).replace(/\B(?=(\d{3})+(?!\d))/g,' ')+" so'm";
const day=t=>new Date(t).toLocaleDateString('ru-RU'), IMG=['','gilam','adyol','korpacha','yostiq','mebel','parda','fasad','bruschatka'], ST={new:'Yangi',washing:'Yuvilmoqda',washed:'Yuvildi',packed:'Tayyor',delivered:'Yetkazildi',cancelled:'Bekor'};
let D, C, tab='users', q='', dirty=false, notify=true, pic='', ad={t:'',x:'',tg:true,rt:'',rx:'',et:'',ex:''};
function msg(t){const m=$('#msg');m.textContent=t;m.hidden=false;clearTimeout(m.t);m.t=setTimeout(()=>m.hidden=true,2500)}
async function api(path,body){const r=await fetch(path,{method:'POST',headers:{'X-CRM':'1','Content-Type':'application/json'},body:JSON.stringify(body||{})});
  const j=await r.json().catch(()=>({}));if(!r.ok){const e=new Error(j.error||r.status);e.code=r.status;throw e}return j}
function loadJs(u){return new Promise((ok,no)=>{const s=document.createElement('script');s.src=u;s.onload=ok;s.onerror=no;document.head.appendChild(s)})}
async function enableWeb(){
  const w=D.fcm.web;
  try{
    if(!('serviceWorker' in navigator)||!('Notification' in window)||!('PushManager' in window))return msg("Bu brauzerda push yoq ("+navigator.userAgent.replace(/.*\) /,'').slice(0,50)+"). Chrome ilovasida oching");
    if(await Notification.requestPermission()!=='granted')return msg("Bildirishnomaga ruxsat berilmadi");
    await loadJs('https://www.gstatic.com/firebasejs/10.12.2/firebase-app-compat.js');await loadJs('https://www.gstatic.com/firebasejs/10.12.2/firebase-messaging-compat.js');
    firebase.initializeApp(w.cfg);
    const reg=await navigator.serviceWorker.register('/ilova-admin?sw=1&c='+encodeURIComponent(JSON.stringify(w.cfg)),{scope:'/ilova-admin'});
    await navigator.serviceWorker.ready;
    if(!reg.pushManager)return msg("Bu brauzerda push yoq (pushManager). Chrome ilovasida oching");
    const m=firebase.messaging();
    const tok=await m.getToken(w.vapid?{vapidKey:w.vapid,serviceWorkerRegistration:reg}:{serviceWorkerRegistration:reg});
    if(!tok)return msg("Kalit olinmadi");
    m.onMessage(p=>{const d=p.data||{};reg.showNotification(d.title||'Toza Gilam',{body:d.text||''})});
    await api('/api/appadmin/webtoken',{tok});
    msg("Yoqildi. Endi yangi zakaz kelsa shu qurilmaga xabar keladi");load();
  }catch(e){msg("Xato: "+String(e&&e.message||e).slice(0,120))}
}
async function load(path,body){
  try{D=await api(path||'/api/appadmin/data',body);if(!dirty){C=D.cfg;C.holidays=(C.holidays||[]).map(x=>Object.assign({},x,{d:x.d.slice(3)+'.'+x.d.slice(0,2)+(x.y?'.'+x.y:'')}));C.brs=C.areas.map(n=>{const b=(C.branches||{})[n]||{};return {n,p:b.p||'',a:b.a||'',i:b.i||'',t:b.t||'',h:b.h||'',s:(C.sepAreas||[]).includes(n)}})}$('#login').hidden=true;$('#app').hidden=false;draw();return true}
  catch(e){if(e.code===401||e.code===403){$('#app').hidden=true;$('#login').hidden=false;if(e.code===403)msg('Bu panel faqat rahbar uchun')}else msg("Xato. Internetni tekshiring.");return false}}
const TABS={users:'Mijozlar',bx:'Filial zakazlari',lv:'Darajalar',err:'Xatolar',gender:'Ayol/erkak',bonus:'Bonus',promos:'Aksiyalar',services:'Narxlar',look:"Ko'rinish",order:'Buyurtma',set:'Sozlamalar',news:'Reklama',rev:'Sharhlar',ready:'Tayyor',gift:"Sovg'alar",safe:'Xavfsizlik'};
const F=(label,path,v,type)=>`<label>${label}</label><input data-f="${path}" value="${esc(v)}" ${type==='n'?'type="number" inputmode="numeric"':''}>`;
const T=(label,path,v,r)=>`<label>${label}</label><textarea rows="${r||3}" data-f="${path}">${esc(v)}</textarea>`;
const CK=(label,path,v)=>`<label><input type="checkbox" data-f="${path}" ${v?'checked':''}>${label}</label>`;
function userList(){const s=q.toLowerCase();return D.users.filter(u=>!s||(u.name+' '+u.phone+' '+u.area).toLowerCase().includes(s)).map(u=>
  `<div class="card"><div class="row"><b>${esc(u.name||'Ismsiz')}</b><a href="tel:+${esc(u.phone)}">+${esc(u.phone)}</a></div><div class="mut">${u.g==='f'?'👩 Ayol · ':u.g==='m'?'👨 Erkak · ':''}${esc(u.area)}${u.addr?', '+esc(u.addr):''} · ulangan ${day(u.first)} · oxirgi ${day(u.last)} · ${u.opens} marta kirgan${u.devices>1?' · '+u.devices+' ta telefon':''}</div><div class="row" style="margin-top:8px"><span>Buyurtma: <b>${u.orders}</b> · Bonus: <b>${som(u.bonus)}</b>${u.invited?' · Do\'st taklif qilgan: <b>'+u.invited+'</b>':''}</span><button class="btn alt" style="width:auto;margin:0;padding:7px 12px" data-bonus="${esc(u.phone)}" data-now="${u.bonus}">O'zgartirish</button></div><button class="btn alt" style="padding:6px;margin-top:6px;font-size:13px" data-udel="${esc(u.phone)}">Hisobni o'chirish</button></div>`).join('')||'<div class="card mut">Hali hech kim ulanmagan.</div>'}
function draw(){
  $('#app nav').innerHTML=Object.entries(TABS).map(([k,v])=>`<button data-tab="${k}" class="${k===tab?'on':''}">${v}</button>`).join('');
  const s=D.stats; let h='';
  if(tab==='users')h=`<div class="stats"><div><b>${s.phones}</b><span>ulangan nomer</span></div><div><b>${s.devices}</b><span>ulangan telefon</span></div><div><b>${s.today}</b><span>bugun yangi</span></div><div><b>${s.week}</b><span>7 kunda kirgan</span></div></div><div class="card">Ilovadan kelgan buyurtmalar: <b>${s.orders}</b></div><input id="q" placeholder="Qidirish: ism yoki nomer" value="${esc(q)}" style="margin-bottom:10px"><div id="list">${userList()}</div>`;
  if(tab==='bonus')h=`<div class="card">${CK('Yangi mijozga bonus berilsin','bonusOn',C.bonusOn)}${F("Har bir yangi nomerga bonus (so'm)",'bonus',C.bonus,'n')}${F("Bonus ishlashi uchun eng kam zakaz (so'm)",'bonusMin',C.bonusMin,'n')}<p class="mut">Bonus bir nomerga bir marta beriladi va ilovadan buyurtma berilganda zakaz summasidan ayriladi. Telegram botdagi mijozlarga bu bonus berilmaydi.</p></div><div class="card"><b>Do'stlarni taklif qilish</b>${CK("Do'st taklif qilish yoqilgan",'refOn',C.refOn)}${F("Taklif qilgan mijozga bonus (so'm)",'refBonus',C.refBonus,'n')}${F("Bitta mijoz ko'pi bilan nechta do'st taklif qila oladi",'refMax',C.refMax,'n')}<p class="mut">Do'st ilovaga kirganda taklif qilgan odamning raqamini yozadi. Do'stining birinchi buyurtmasi yetkazib berilgach, bonus taklif qilgan mijozga qo'shiladi. Taklif qilingan: <b>${s.invited||0}</b>, bonus berilgan: <b>${s.refPaid||0}</b>.</p></div><div class="card"><b>Hamma ulanganlarga qo'shimcha bonus</b>${'<label>Summa (so\'m)</label><input id="allsum" type="number" inputmode="numeric">'}<button class="btn alt" id="all">Hammaga qo'shish</button></div>`;
  if(tab==='promos')h=C.promos.map((p,i)=>`<div class="card">${CK("Ilovada ko'rinsin",'promos.'+i+'.on',p.on)}${F('Sarlavha','promos.'+i+'.title',p.title)}${F('Katta yozuv','promos.'+i+'.big',p.big)}${F('Izoh','promos.'+i+'.text',p.text)}${F('Ilova buyurtmasiga avtomatik chegirma, % (0 = yo\'q)','promos.'+i+'.pct',p.pct,'n')}<button class="btn alt" data-del="promos.${i}">O'chirish</button></div>`).join('')+'<button class="btn alt" data-new="promos">+ Yangi aksiya</button>';
  if(tab==='services')h=C.services.map((x,i)=>{const k='services.'+i+'.';return `<div class="card">${CK("Ilovada ko'rinsin",k+'on',x.on)}${F('Nomi',k+'n',x.n)}<div class="row2"><div>${x.sizes.length?'<label>Narx</label><div class="mut">o\'lchamlarda</div>':F("Narx (0 = kelishiladi)",k+'p',x.p,'n')}</div><div><label>O'lchov</label><select data-f="${k}u"><option value="ta" ${x.u!=='m²'?'selected':''}>dona</option><option value="m²" ${x.u==='m²'?'selected':''}>m²</option></select></div></div>${F('Narx yonidagi yozuv',k+'d',x.d)}<label>Rasm</label><select data-f="${k}img">${IMG.map(m=>`<option value="${m}" ${x.img===m?'selected':''}>${m||'rasmsiz'}</option>`).join('')}</select><label>O'lchamlar (har qatorda: 2 m=40000)</label><textarea rows="${Math.max(1,x.sizes.length)}" data-sizes="${i}">${esc(x.sizes.map(z=>z[0]+'='+z[1]).join('\n'))}</textarea><button class="btn alt" data-del="services.${i}">O'chirish</button></div>`}).join('')+'<button class="btn alt" data-new="services">+ Yangi xizmat</button>';
  if(tab==='set')h=`<div class="card">${F('Asosiy telefon raqam (filialning raqami yozilmagan bo\'lsa shu ko\'rinadi)','phone',C.phone)}${F('Ish vaqti','hours',C.hours)}${F('Necha kunda tayyor','days',C.days)}<label>Ilovaga birinchi kirganda ko'rinadigan shahar</label><select data-f="defArea"><option value="">G'ijduvon (avtomatik)</option>${C.brs.filter(b=>b.n.trim()).map(b=>`<option ${C.defArea===b.n.trim()?'selected':''}>${esc(b.n.trim())}</option>`).join('')}</select></div><b>Filiallar (shaharlar)</b><p class="mut">Mijoz ilovada shaharni tanlaganda shu shaharning raqami va manzili ko'rinadi.</p>`+C.brs.map((b,i)=>`<div class="card"><label style="margin-top:0">Shahar nomi</label><input data-br="${i}.n" value="${esc(b.n)}"><label>Shu filialning telefon raqami</label><input data-br="${i}.p" type="tel" value="${esc(b.p)}" placeholder="+998 90 123 45 67"><label>Manzil (shart emas)</label><input data-br="${i}.a" value="${esc(b.a)}"><label>Ish vaqti (bo'sh bo'lsa umumiy ish vaqti)</label><input data-br="${i}.h" value="${esc(b.h)}" placeholder="08:00–21:00"><label>Instagram (@nom yoki havola; bo'sh bo'lsa umumiy)</label><input data-br="${i}.i" value="${esc(b.i)}" placeholder="@nom" autocapitalize="none"><label>Telegram (@nom yoki havola; bo'sh bo'lsa umumiy)</label><input data-br="${i}.t" value="${esc(b.t)}" placeholder="@nom" autocapitalize="none"><label><input type="checkbox" data-brc="${i}" ${b.s?'checked':''}>Bu filial zakazlari CRMga tushmasin (admin panelda «Filial zakazlari» bo'limida alohida ko'rinsin)</label><button class="btn alt" data-delbr="${i}">O'chirish</button></div>`).join('')+'<button class="btn alt" data-newbr="1">+ Filial qo\'shish</button>';
  if(tab==='look')h=`<div class="card">${F('Ilova nomi','appName',C.appName)}${F('Nom ostidagi yozuv','slogan',C.slogan)}<label>Asosiy rang</label><input type="color" data-f="color" value="${esc(C.color)}" style="height:46px;padding:4px">${F('Instagram (@nom yoki havola)','insta',C.insta)}${F('Telegram (@nom yoki havola)','telegram',C.telegram)}${F('WhatsApp raqam (ixtiyoriy)','wa',C.wa)}${F('Bosh sahifadagi e\'lon (bo\'sh bo\'lsa ko\'rinmaydi)','notice',C.notice)}${T("Biz haqimizda (ilova menyusida ko'rinadi)",'about',C.about,4)}</div><b>Bosh sahifa bannerlari</b><p class="mut">Bo'sh qoldirsangiz, standart bannerlar chiqadi.</p>`+C.slides.map((s,i)=>`<div class="card">${F('Kichik yozuv','slides.'+i+'.tag',s.tag)}${F('Katta yozuv','slides.'+i+'.title',s.title)}<button class="btn alt" data-del="slides.${i}">O'chirish</button></div>`).join('')+(C.slides.length<5?'<button class="btn alt" data-new="slides">+ Banner qo\'shish</button>':'');
  if(tab==='order')h=`<div class="card">${CK("Buyurtma qabul qilinsin (o'chirilsa, ilovada buyurtma berib bo'lmaydi)",'orderOn',C.orderOn)}${F("Yopiq bo'lganda mijozga xabar",'closedMsg',C.closedMsg)}</div><div class="card">${CK('Olib ketish vaqtini tanlash','slotsOn',C.slotsOn)}<label>Vaqt oralig'i (har qatorda bittadan)</label><textarea rows="5" data-list="slots">${esc(C.slots.join('\n'))}</textarea></div><div class="card">${CK('«Joylashuvni yuborish» tugmasi','geoOn',C.geoOn)}${CK('Yetkazilgandan keyin baholash','rateOn',C.rateOn)}</div>`;
  if(tab==='rev')h=`<div class="stats"><div><b>${D.rateAvg||0}</b><span>o'rtacha baho</span></div><div><b>${D.rateN||0}</b><span>baho soni</span></div></div>`+((D.rates||[]).map(r=>`<div class="card"><div class="row"><b>${'★'.repeat(r.stars)}${'☆'.repeat(5-r.stars)}</b><span class="mut">${day(r.ts*1000)}</span></div><div>${esc(r.text)||'<span class="mut">izohsiz</span>'}</div><div class="mut">№${esc(r.no)} · ${esc(r.name)} · <a href="tel:+${esc(r.phone)}">+${esc(r.phone)}</a></div></div>`).join('')||'<div class="card mut">Hali baho yo\'q.</div>');
  if(tab==='safe'){const m=D.sms;h=`<div class="card"><b>Raqamni SMS kod bilan tasdiqlash</b><p class="mut">Yoqilsa, mijoz birovning raqami bilan kira olmaydi. SMS xizmati: Eskiz (eskiz.uz). Eskiz'da ro'yxatdan o'tib, SMS matni shablonini tasdiqlating. Tartib: 1) email va parolni yozib «Saqlash» bosing; 2) pastda o'z raqamingizga «Sinov SMS»; 3) SMS kelsa, yuqoridagi katakchani yoqib «Saqlash» bosing.</p><label>Eskiz email</label><input id="se" value="${esc(m.email)}" autocapitalize="none"><label>Eskiz parol ${m.hasPass?'(saqlangan; o\'zgartirmasangiz bo\'sh qoldiring)':''}</label><input id="sp" type="password" autocomplete="new-password"><label>Jo'natuvchi nomi (odatda 4546)</label><input id="sf" value="${esc(m.from)}" placeholder="4546"><label>SMS matni ({kod} o'rniga kod yoziladi)</label><input id="st" value="${esc(m.text)}"><label>Google Play tekshiruvchisi uchun sinov raqami (ixtiyoriy; shu raqamga SMS ketmaydi)</label><input id="sdp" type="tel" value="${esc(m.demo)}" placeholder="+998 99 000 00 00"><label>Sinov raqami uchun qat'iy 5 xonali kod</label><input id="sdc" inputmode="numeric" maxlength="5" value="${esc(m.demoCode)}" placeholder="12345"><label><input type="checkbox" id="son" ${m.on?'checked':''} ${m.tested?'':'disabled'}>Tasdiqlashni yoqish ${m.tested?'':'(avval sinov SMS yuboring)'}</label><button class="btn" id="ssave">Saqlash</button><label>Sinov uchun o'z raqamingiz</label><input id="sph" type="tel" placeholder="+998 90 123 45 67"><button class="btn alt" id="stest">Sinov SMS yuborish</button><p class="mut">Holat: <b>${m.on?'YOQILGAN':"o'chiq"}</b> · sinov: ${m.tested?"o'tgan":"o'tmagan"} · yuborilgan: ${m.sent} · xato: ${m.fail}${m.err?'<br>Oxirgi xato: '+esc(m.err):''}</p></div><div class="card"><b>Zudlik bilan bildirishnoma (Firebase)</b><p class="mut">Reklama, bonus va zakaz holati telefonga bir necha soniyada boradi. Firebase konsolida: Project settings → Service accounts → «Generate new private key». Yuklangan faylning ichidagi matnni to'liq nusxalab shu yerga qo'ying (boshqa hech kimga yubormang). Keyin «Tekshirish», so'ng yoqing.</p>${(()=>{const f=D.fcm;return `<label>Xizmat hisobi kaliti (JSON) ${f.has?'(saqlangan: '+esc(f.project)+')':''}</label><textarea id="fj" rows="4" placeholder='{"type":"service_account", ...}' autocapitalize="none"></textarea><label>Yoki yuklangan .json faylni tanlang (nusxalashdan ishonchliroq)</label><input type="file" id="ff" accept=".json,application/json" onchange="var f=this.files[0];if(f){var r=new FileReader();r.onload=function(){document.getElementById('fj').value=r.result;document.getElementById('fmsg').textContent='Fayl o\\'qildi ('+r.result.length+' belgi). Endi Saqlash bosing.'};r.readAsText(f)}"><p class="mut" id="fmsg"></p><label><input type="checkbox" id="fon" ${f.on?'checked':''} ${f.tested?'':'disabled'}>Yoqish ${f.tested?'':'(avval tekshiring)'}</label><button class="btn" id="fsave">Saqlash</button><button class="btn alt" id="fchk">Tekshirish</button><label>Sinov uchun mijoz raqami (ixtiyoriy)</label><input id="fph" type="tel" placeholder="+998 90 123 45 67"><button class="btn alt" id="ftest">Sinov xabari yuborish</button><p class="mut">Holat: <b>${f.on?'YOQILGAN':"o'chiq"}</b> · kalit: ${f.tested?"tekshirilgan":(f.has?'tekshirilmagan':'yo\'q')} · ulangan telefonlar: ${f.devices} · yuborilgan: ${f.sent} · xato: ${f.fail}${f.test?'<br>Sinov: '+f.test.sent+' / '+f.test.n+' qurilmaga yetdi':''}${f.err?'<br>Xato: '+esc(f.err):''}</p>`})()}</div><div class="card"><b>Rahbar telefoniga bildirishnoma (yangi zakaz, sharh)</b><p class="mut">Firebase → Project settings → General → «Add app» → Web (&lt;/&gt;) → ilovaga nom bering → chiqqan firebaseConfig matnini shu yerga qo'ying. VAPID kalit shart emas (bo'sh qoldirsangiz bo'ladi).</p>${(()=>{const w=D.fcm.web||{};return `<label>firebaseConfig ${w.cfg?'(saqlangan: '+esc(w.cfg.projectId)+')':''}</label><textarea id="fwc" rows="4" placeholder='{apiKey:"...", projectId:"...", messagingSenderId:"...", appId:"..."}' autocapitalize="none"></textarea><label>VAPID ochiq kalit (shart emas)</label><input id="fwv" value="${esc(w.vapid||'')}" autocapitalize="none"><button class="btn" id="fwsave">Saqlash</button>${w.cfg&&D.fcm.on?'<button class="btn alt" id="fwon">🔔 Shu qurilmada yoqish</button>':'<p class="mut">Avval yuqoridagi Firebase bildirishnomani yoqing va shu yerni saqlang.</p>'}<p class="mut">Yoqilgan qurilmalar: ${w.n||0}</p>`})()}</div><div class="card"><b>Zaxira nusxa (baza)</b><p class="mut">Mijozlar, zakazlar, bonuslar va ilova sozlamalari CRM bilan bir bazada saqlanadi, shuning uchun CRM zaxirasi ilovani ham o'z ichiga oladi.</p>${(()=>{const k=D.backup||{};return `<p>Har dushanba 09:00 da to'liq nusxa Telegram botdagi rahbarga yuboriladi. Oxirgi yuborilgan: <b>${esc(k.tg||'hali yo\'q')}</b>${k.admins?'':' (botga ulangan rahbar yo\'q!)'}<br>Serverda har kuni avtomatik nusxa olinadi (oxirgi 7 kun). Oxirgi: <b>${esc(k.auto||'hali yo\'q')}</b> · fayllar: ${k.files}</p><button class="btn" id="bktg">Hozir Telegramga yuborish</button><button class="btn alt" id="bkloc">Hozir serverda nusxa olish</button>`})()}</div><div class="card"><b>Hisobni o'chirish so'rovlari</b>${(D.delreqs||[]).map(r=>`<div class="row" style="margin-top:8px"><span>+${esc(r.phone)} · ${day(r.ts*1000)}</span><button class="btn alt" style="width:auto;margin:0;padding:6px 12px" data-udel="${esc(r.phone)}">O'chirish</button></div>`).join('')||'<p class="mut">So\'rov yo\'q.</p>'}</div><div class="card"><b>Havolalar (Play Market uchun)</b><p class="mut"><a href="/ilova-privacy" target="_blank">Maxfiylik siyosati</a><br><a href="/ilova-delete" target="_blank">Hisobni o'chirish sahifasi</a></p></div>`}
  if(tab==='news')h=`<div class="card"><b>Reklama yuborish</b><label>Rasm (shart emas)</label><input id="pf" type="file" accept="image/*">${pic?`<img src="${pic}" style="width:100%;border-radius:12px;margin-top:8px"><button class="btn alt" id="nopic">Rasmni olib tashlash</button>`:''}<label>Sarlavha</label><input id="nt" maxlength="60" value="${esc(ad.t)}"><label>Matn</label><textarea id="nx" rows="4" maxlength="500">${esc(ad.x)}</textarea><p class="mut">Boshqa tillar (shart emas). Ilovada rus tilini tanlagan mijozga ruscha, ingliz tilini tanlaganga inglizcha boradi. Bo'sh qoldirsangiz, o'zbekcha ketadi. Kirill o'zbekcha avtomatik.</p><label>Sarlavha (ruscha)</label><input id="rt" maxlength="60" value="${esc(ad.rt)}"><label>Matn (ruscha)</label><textarea id="rx" rows="3" maxlength="500">${esc(ad.rx)}</textarea><label>Sarlavha (inglizcha)</label><input id="et" maxlength="60" value="${esc(ad.et)}"><label>Matn (inglizcha)</label><textarea id="ex" rows="3" maxlength="500">${esc(ad.ex)}</textarea><label><input type="checkbox" id="nap" ${ad.ap===false?'':'checked'}>Ilovadagi mijozlarga (${(D.stats&&D.stats.phones)||0} kishi)</label><label><input type="checkbox" id="ntg" ${ad.tg?'checked':''}>Telegram botdagi mijozlarga ham (${D.tg||0} kishi)</label><button class="btn" id="send">Yuborish</button><p class="mut">Ilovada bosh sahifada ko'rinadi. Ilova yopiq bo'lsa, bildirishnoma 30 daqiqagacha (ba'zi telefonlarda kechroq) boradi.</p></div>`+(D.news||[]).map(n=>`<div class="card">${n.src?`<img src="${n.src}" style="width:100%;border-radius:10px">`:''}<b>${esc(n.title)}</b><div>${esc(n.text)}</div><div class="row"><span class="mut">${day(n.id)}${n.tr&&n.tr.ru?' · RU':''}${n.tr&&n.tr.en?' · EN':''}</span><button class="btn alt" style="width:auto;margin:0;padding:6px 12px" data-ndel="${n.id}">O'chirish</button></div></div>`).join('');
  if(tab==='ready')h=`<div class="card"><b>Tayyor gilam rasmi</b><p class="mut">Zakazga rasm tanlang. Zakaz «yuvildi» yoki «tayyor» bo'lganda mijozning telefoniga rasmli xabar boradi. Zakaz hozir shu holatda bo'lsa, rasm yuklanishi bilan darrov boradi.</p></div>`+((D.ords||[]).map(o=>`<div class="card"><div class="row"><b>№${esc(o.no)} · ${esc(o.name)}</b><span class="mut">${esc(ST[o.st]||o.st)}</span></div><div class="mut">+${esc(o.phone)} · ${day(o.ts)}</div><label class="btn alt" style="display:block;text-align:center"><input type="file" accept="image/*" data-pk="${esc(o.key)}" hidden>${o.pic?'📷 Rasm bor · almashtirish':'📷 Rasm tanlash'}</label>${o.pic?`<button class="btn alt" data-pdel="${esc(o.key)}">Rasmni olib tashlash</button>`:''}</div>`).join('')||'<div class="card mut">Ilovadan zakaz hali yo\'q.</div>');
  if(tab==='bx'){const B=D.bord||[],SEP=(C.sepAreas||[]).join(', ');const ST=[['new','Yangi'],['washing','Yuvilmoqda'],['washed','Yuvildi'],['packed','Tayyor'],['delivered','Yetkazildi'],['cancelled','Bekor']];
    h=`<div class="card"><b>Filial zakazlari</b><p class="mut">${SEP?'Quyidagi filial(lar)dan kelgan ilova zakazlari CRMga tushmaydi, faqat shu yerda: <b>'+esc(SEP)+'</b>. ':'Hozir alohida filial belgilanmagan: «Sozlamalar» ga o\'tib, filial kartasida «CRMga tushmasin» ni belgilang. '}Holatini o'zgartirsangiz, mijozga bildirishnoma boradi.</p></div>`+(B.map(o=>`<div class="card"><div class="row"><b>№${esc(o.no)} · ${esc(o.name)}</b><a href="tel:+${esc(o.phone)}">+${esc(o.phone)}</a></div><div class="mut">${esc(o.area)} · ${esc(o.addr)} · ${day(o.ts)}</div><div class="mut" style="margin-top:4px">${esc((o.note||'').slice(0,300))}</div>${o.dv?'<div style="margin-top:6px"><b>Yetkazish: '+esc(o.dv)+'</b></div>':''}<label>Holati</label><select data-bxst="${esc(o.key)}">${ST.map(s=>`<option value="${s[0]}" ${o.st===s[0]?'selected':''}>${s[1]}</option>`).join('')}</select><label>Narxi (so'm, chegirmagacha)</label><input type="number" inputmode="numeric" data-bxsum="${esc(o.key)}" value="${o.sum||''}"><p class="mut">${o.disc?'Daraja/aksiya chegirmasi: '+o.disc+'%. ':''}${o.bonus?'Bonus: '+som(o.bonus)+" so'm. ":''}</p><label><input type="checkbox" data-bxpaid="${esc(o.key)}" ${o.paid?'checked':''}>To'langan</label><button class="btn alt" data-bxdel="${esc(o.key)}">O'chirish</button></div>`).join('')||'<div class="card mut">Hali zakaz yo\'q.</div>')}
  if(tab==='lv'){const L=C.levels||[],V=D.lvc||{};h=`<div class="card"><b>Mijoz darajalari</b>${CK('Darajalar yoqilgan','lvOn',C.lvOn)}<p class="mut">Mijoz yetkazilgan zakazlari soniga qarab daraja oladi va ilovada ko'radi. Yangi darajaga chiqqanda bildirishnoma boradi. «Chegirma» har zakazga avtomatik qo'llanadi (aksiya chegirmasi bilan qo'shilmaydi, kattasi olinadi). 0 = chegirmasiz.</p></div>`+L.map((x,i)=>`<div class="card"><b>${i+1}-daraja</b> <span class="mut">· hozir ${V[i]||0} mijoz</span><div class="row2">${F('Nomi','levels.'+i+'.n',x.n)}${i?F('Yetkazilgan zakaz (dan)','levels.'+i+'.at',x.at,'n'):'<div><label>Boshlanishi</label><div class="mut">yangi mijoz</div></div>'}</div>${F('Chegirma (%)','levels.'+i+'.pct',x.pct,'n')}</div>`).join('')}
  if(tab==='err'){const E=D.errs||[];h=`<div class="card"><b>Ilovadagi xatolar</b><p class="mut">Mijozlar telefonida ilova buzilsa yoki xato chiqsa, shu yerda ko'rinadi (bir xil xatolar sanaladi) va yangi xato Telegramga ham xabar qiladi. Bu bo'sh bo'lsa, hammasi joyida.</p>${E.length?'<button class="btn alt" id="errclr">Hammasini tozalash</button>':''}</div>`+(E.map(x=>`<div class="card"><div class="row"><b>${x.kind==='java'?'Ilova qulashi':'Sahifa xatosi'}</b><span class="mut">${x.n} marta</span></div><div style="margin-top:6px">${esc(x.msg)}</div><div class="mut" style="margin-top:6px">${esc(x.dev)} · oxirgi ${day(x.last)}</div><details><summary class="mut">Batafsil</summary><div class="mut" style="word-break:break-all">${esc(x.stack)}</div></details></div>`).join('')||'<div class="card mut">Hozircha xato yo\'q.</div>')}
  if(tab==='gender'){const g=D.gender||{f:0,m:0,n:0,by:{}},tot=(g.f+g.m+g.n)||1,pc=v=>Math.round(v*100/tot)+'%';h=`<div class="stats"><div><b>${g.f}</b><span>ayol (${pc(g.f)})</span></div><div><b>${g.m}</b><span>erkak (${pc(g.m)})</span></div><div><b>${g.n}</b><span>tanlamagan</span></div><div><b>${g.f+g.m+g.n}</b><span>jami mijoz</span></div></div><div class="card"><b>Qayerdan (hudud bo'yicha)</b>${Object.keys(g.by||{}).map(k=>`<p style="margin-top:8px"><b>${esc(k)}</b>: ayol <b>${g.by[k].f}</b> · erkak <b>${g.by[k].m}</b> · tanlamagan ${g.by[k].n}</p>`).join('')||'<p class="mut">Hali mijoz yoq.</p>'}</div><div class="card"><p class="mut">Mijoz ilovaga kirganda jinsini tanlaydi (xato tanlasa, bir kun ichida tuzatadi). 8-mart kabi bayramni faqat ayollarga yoki erkaklarga yuborish: «Sovg'alar» bo'limida bayram ichida «Kimga» ni tanlang. Eski mijozlar ilovani yangilab jinsini tanlaguncha «tanlamagan» bo'lib turadi.</p></div>`}
  if(tab==='gift'){const g=D.gift||{};h=`<div class="card"><b>Eslatma (uzoq kelmagan mijozga)</b>${CK('Avtomatik eslatma yoqilgan','remOn',C.remOn)}${F("Oxirgi yuvishdan necha kun o'tgach (30–720)",'remDays',C.remDays,'n')}${F("Eslatmada bonus (so'm, 0 = bonussiz)",'remBonus',C.remBonus,'n')}${T("Xabar matni (bo'sh qoldirsangiz: «Oxirgi yuvishdan N oy o'tdi...»)",'remText',C.remText,2)}<p class="mut">Xabar kuniga bir marta, 10:00–20:00 oralig'ida boradi. Har mijozga ko'pi bilan ${C.remDays} kunda bir marta, faqat bildirishnoma yoqilgan mijozlarga.</p></div><div class="card"><b>Tug'ilgan kun</b>${CK("Tug'ilgan kunda tabriklash va bonus berish",'bdayOn',C.bdayOn)}${F("Bonus summasi (so'm, 0 = faqat tabrik)",'bdayBonus',C.bdayBonus,'n')}<p class="mut">Mijoz sanani ilova profilida bir marta yozadi (xato yozsa, bir kun ichida tuzatishi mumkin). Yozganiga 30 kun bo'lmagan bo'lsa, bonus berilmaydi. Sanani yozganlar: <b>${g.bday||0}</b>.</p></div><div class="card"><b>Bayramlar</b><p class="mut">Belgilangan kuni ilovasi bor hamma mijozga tabrik boradi, bonus yozsangiz qo'shiladi. Sana: 21.03 yozsangiz har yili shu kuni takrorlanadi. Hayit kabi sanasi o'zgaradigan bayramga yil bilan yozing (masalan 09.03.2027): faqat o'sha yili ishlaydi. Hayit sanalari taxminiy, rasmiy e'londan keyin tekshiring. Har bir bayramga bonus summasini o'zingiz belgilaysiz (0 = faqat tabrik).</p>${(C.holidays||[]).map((x,i)=>`<div class="card" style="background:#faf7f7">${CK('Yoqilgan','holidays.'+i+'.on',x.on)}<div class="row2">${F('Sana (kun.oy yoki kun.oy.yil)','holidays.'+i+'.d',x.d)}${F("Bonus (so'm)",'holidays.'+i+'.bonus',x.bonus,'n')}</div>${F('Bayram nomi','holidays.'+i+'.n',x.n)}${F("Xabar matni (bo'sh = tayyor matn)",'holidays.'+i+'.t',x.t)}<label>Kimga</label><select data-f="holidays.${i}.g"><option value="" ${!x.g?'selected':''}>Hammaga</option><option value="f" ${x.g==='f'?'selected':''}>Faqat ayollarga</option><option value="m" ${x.g==='m'?'selected':''}>Faqat erkaklarga</option></select><button class="btn alt" data-del="holidays.${i}">O'chirish</button></div>`).join('')}<button class="btn alt" data-new="holidays">+ Bayram qo'shish</button></div><div class="card"><button class="btn alt" id="perk">Hozir tekshirib yuborish</button><p class="mut">Tizim buni har kuni o'zi qiladi (10:00–20:00 oralig'ida). Tugma sinash uchun: shartga mos mijozlarga xabar darrov ketadi, ikkinchi marta ketmaydi. Oxirgi ishga tushgan kun: ${esc(g.last||"hali yo'q")}${g.n&&g.last?' · tabrik: '+(g.n.bday||0)+', bayram: '+(g.n.hol||0)+', eslatma: '+(g.n.rem||0):''}</p></div>`}
  if(tab==='promos'||tab==='services')h=`<label style="margin:0 0 8px"><input type="checkbox" id="notify" ${notify?'checked':''}>Saqlaganda mijozlarga bildirishnoma yuborilsin</label>`+h;
  $('#app main').innerHTML=h; $('#save').hidden=['users','news','rev','safe','ready'].includes(tab)}
function set(path,v){const k=path.split('.'),last=k.pop();k.reduce((o,x)=>o[x],C)[last]=v;dirty=true}
document.addEventListener('input',e=>{const t=e.target;
  if(t.id==='notify')notify=t.checked;
  else if(t.id==='nt')ad.t=t.value; else if(t.id==='nx')ad.x=t.value;else if(['rt','rx','et','ex'].includes(t.id))ad[t.id]=t.value; else if(t.id==='ntg')ad.tg=t.checked;else if(t.id==='nap')ad.ap=t.checked;
  else if(t.id==='pf'){}
  else if(t.id==='q'){q=t.value;$('#list').innerHTML=userList()}
  else if(t.dataset.list){C[t.dataset.list]=t.value.split('\n').map(x=>x.trim()).filter(Boolean);dirty=true}
  else if(t.dataset.f)set(t.dataset.f,t.type==='checkbox'?t.checked:t.value);
  else if(t.dataset.sizes!==undefined){C.services[t.dataset.sizes].sizes=t.value.split('\n').map(l=>l.split('=')).filter(z=>z.length===2&&z[0].trim()).map(z=>[z[0].trim(),+z[1].replace(/\D/g,'')]);dirty=true}
  else if(t.dataset.brc){C.brs[+t.dataset.brc].s=t.checked;dirty=true}
  else if(t.dataset.bxst){load('/api/appadmin/bx',{key:t.dataset.bxst,st:t.value})}
  else if(t.dataset.bxsum){load('/api/appadmin/bx',{key:t.dataset.bxsum,total:t.value})}
  else if(t.dataset.bxpaid){load('/api/appadmin/bx',{key:t.dataset.bxpaid,paid:t.checked})}
  else if(t.dataset.br){const [i,k]=t.dataset.br.split('.');C.brs[+i][k]=t.value;dirty=true}});
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.tab){tab=b.dataset.tab;draw();if(tab==='users')load()}
  else if(b.id==='go'){try{await api('/api/login',{login:$('#l').value,pass:$('#p').value});load()}catch(x){msg(x.message)}}
  else if(b.dataset.del){const [k,i]=b.dataset.del.split('.');if(confirm("O'chirilsinmi?")){C[k].splice(+i,1);dirty=true;draw();msg("«Saqlash»ni bosing")}}
  else if(b.dataset.new){C[b.dataset.new].push(b.dataset.new==='promos'?{title:'',big:'',text:'',pct:0,on:true}:b.dataset.new==='holidays'?{d:'',n:'',bonus:0,on:true,t:'',g:''}:b.dataset.new==='slides'?{tag:'',title:''}:{id:'',n:'',d:'1 dona',p:0,u:'ta',img:'',sizes:[],on:true});dirty=true;draw();scrollTo(0,document.body.scrollHeight)}
  else if(b.dataset.delbr){if(C.brs.length>1&&confirm("O'chirilsinmi?")){C.brs.splice(+b.dataset.delbr,1);dirty=true;draw();msg("«Saqlash»ni bosing")}}
  else if(b.dataset.newbr){C.brs.push({n:'',p:'',a:'',i:'',t:'',h:''});dirty=true;draw();scrollTo(0,document.body.scrollHeight)}
  else if(b.dataset.bxdel){if(confirm("Bu zakaz o'chirilsinmi?"))load('/api/appadmin/bx',{key:b.dataset.bxdel,del:1})}
  else if(b.id==='save'){C.areas=C.brs.map(x=>x.n.trim()).filter(Boolean);C.sepAreas=C.brs.filter(x=>x.s&&x.n.trim()).map(x=>x.n.trim());C.branches={};C.brs.forEach(x=>{const n=x.n.trim();if(n&&(x.p.trim()||x.a.trim()||x.i.trim()||x.t.trim()||x.h.trim()))C.branches[n]={p:x.p,a:x.a,i:x.i,t:x.t,h:x.h}});dirty=false;if(await load('/api/appadmin/save',{cfg:C,notify}))msg('Saqlandi. Mijozlar ilovani ochganda ko\'radi.');else dirty=true}
  else if(b.dataset.bonus){const v=prompt('Bu mijozning bonusi (so\'m):',b.dataset.now);if(v!==null&&/^\d+$/.test(v.trim())&&await load('/api/appadmin/bonus',{phone:b.dataset.bonus,sum:+v}))msg('Saqlandi')}
  else if(b.dataset.udel){if(confirm("Bu mijozning ilovadagi ma'lumotlari (ism, manzil, bonus, baho) butunlay o'chirilsinmi?")&&await load('/api/appadmin/user',{phone:b.dataset.udel,del:true}))msg("O'chirildi")}
  else if(b.id==='ssave'){if(await load('/api/appadmin/sms',{email:$('#se').value,pass:$('#sp').value,from:$('#sf').value,text:$('#st').value,demo:$('#sdp').value,demoCode:$('#sdc').value,on:$('#son').checked}))msg('Saqlandi')}
  else if(b.id==='stest'){b.disabled=true;const ok=await load('/api/appadmin/smstest',{phone:$('#sph').value});msg(ok?(D.sms.tested?'Sinov SMS yuborildi. Endi yoqishingiz mumkin':'Yuborilmadi: '+D.sms.err):'Xato')}
  else if(b.id==='fsave'){if(await load('/api/appadmin/fcm',{json:$('#fj').value,on:$('#fon')&&$('#fon').checked}))msg('Saqlandi. Endi «Tekshirish» bosing')}
  else if(b.id==='fchk'||b.id==='ftest'){b.disabled=true;if(await load('/api/appadmin/fcmtest',{phone:$('#fph').value}))msg(D.fcm.tested?'Google bilan aloqa yaxshi. Endi yoqing':'Xato: '+D.fcm.err)}
  else if(b.id==='fwsave'){if(await load('/api/appadmin/fcmweb',{cfg:$('#fwc').value||JSON.stringify((D.fcm.web||{}).cfg||{}),vapid:$('#fwv').value}))msg("Saqlandi")}
  else if(b.id==='fwon'){enableWeb()}
  else if(b.id==='bktg'||b.id==='bkloc'){b.disabled=true;try{await api('/api/appadmin/backup',{mode:b.id==='bktg'?'tg':'local'});msg(b.id==='bktg'?"Telegramga yuborildi (bir daqiqada keladi)":"Nusxa olindi");load()}catch(e){msg("Xato: botga ulangan rahbar yoq");b.disabled=false}}
  else if(b.id==='nopic'){pic='';draw()}
  else if(b.id==='errclr'){if(confirm("Xatolar ro'yxati tozalansinmi?"))await load('/api/appadmin/errclr',{})}
  else if(b.id==='perk'){if(confirm("Hozir tekshirib, shartga mos mijozlarga xabar yuborilsinmi?")&&await load('/api/appadmin/perks',{})){const n=(D.gift||{}).n||{};msg('Tayyor: tabrik '+(n.bday||0)+', bayram '+(n.hol||0)+', eslatma '+(n.rem||0))}}
  else if(b.dataset.pdel){if(confirm("Rasm olib tashlansinmi?")&&await load('/api/appadmin/pic',{key:b.dataset.pdel,del:true}))msg("Olib tashlandi")}
  else if(b.id==='send'){const title=ad.t.trim(),text=ad.x.trim();if(!title&&!pic)return msg('Rasm yoki sarlavha kerak');
    try{D=await api('/api/appadmin/data')}catch(e){return msg('Xato. Internetni tekshiring.')}
    const n=ad.tg?D.tg||0:0,ap=ad.ap!==false;if(!ap&&!n)return msg('Kamida bittasini belgilang: ilova yoki bot');
    if(confirm('Yuborilsinmi? '+(ap?'Ilovada '+D.stats.phones+' kishi':'')+(ap&&n?', ':'')+(n?'botda '+n+' kishi':''))){b.disabled=true;const body={title,text,img:pic||null,tg:ad.tg,app:ap,rut:ad.rt,rux:ad.rx,ent:ad.et,enx:ad.ex};
      pic='';ad.t=ad.x=ad.rt=ad.rx=ad.et=ad.ex='';if(await load('/api/appadmin/news',body))msg('Yuborildi');else{pic=body.img||'';ad.t=title;ad.x=text;draw()}}}
  else if(b.dataset.ndel){if(confirm("O'chirilsinmi?"))load('/api/appadmin/news',{del:+b.dataset.ndel})}
  else if(b.id==='all'){const v=+$('#allsum').value;if(v>0&&confirm('Hamma mijozga '+som(v)+' qo\'shilsinmi?')&&await load('/api/appadmin/bonus',{all:true,sum:v}))msg('Qo\'shildi')}});
// rasm telefonda kichraytiriladi (eni 1080 gacha, JPEG)
document.addEventListener('change',e=>{if(e.target.id!=='pf'||!e.target.files[0])return;
  const im=new Image(), url=URL.createObjectURL(e.target.files[0]);
  im.onload=()=>{const k=Math.min(1,1080/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.round(im.width*k);c.height=Math.round(im.height*k);
    const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(im,0,0,c.width,c.height);URL.revokeObjectURL(url);
    let q=.85;do{pic=c.toDataURL('image/jpeg',q);q-=.15}while(pic.length>600000&&q>.3);draw()};
  im.onerror=()=>msg("Rasmni o'qib bo'lmadi");im.src=url});
document.addEventListener('change',e=>{const k=e.target.dataset&&e.target.dataset.pk;if(!k||!e.target.files[0])return;
  const im=new Image(), url=URL.createObjectURL(e.target.files[0]);
  im.onload=async()=>{const s=Math.min(1,1080/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.round(im.width*s);c.height=Math.round(im.height*s);
    const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(im,0,0,c.width,c.height);URL.revokeObjectURL(url);
    let p,q=.85;do{p=c.toDataURL('image/jpeg',q);q-=.15}while(p.length>600000&&q>.3);
    msg('Yuklanmoqda...');try{D=await api('/api/appadmin/pic',{key:k,img:p});draw();msg('Saqlandi')}catch(x){msg('Xato: '+x.message)}};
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


GS_OLD = "        sheets = _gs_build()\n"
GS_NEW = ("        sheets = _gs_build()\n"
          "        try:  # app-admin-v4: ilova varaqlari\n"
          "            import app_order\n"
          "            sheets.update(app_order.gs_sheets(sys.modules[__name__]))\n"
          "        except Exception as e:\n"
          "            sys.stderr.write('gs app: %r\\n' % (e,))\n")
BK_OLD = "bk.execute(\"DELETE FROM meta WHERE k IN ('gs_secret','gs_url','gs_hash')\")"
BK_NEW = "bk.execute(\"DELETE FROM meta WHERE k IN ('gs_secret','gs_url','gs_hash','app_fcm','app_sms','app_fcmweb')\")"
TG_OLD = "            self.s.DB.execute('VACUUM INTO ?', (tmp,))\n        with open(tmp, 'rb') as f:\n            raw = f.read()"
TG_NEW = ("            self.s.DB.execute('VACUUM INTO ?', (tmp,))\n"
          "        _c = __import__('sqlite3').connect(tmp)  # app-admin-v4: maxfiy kalitlar nusxaga tushmasin\n"
          "        _c.execute(\"DELETE FROM meta WHERE k IN ('app_fcm','app_sms','app_fcmweb')\")\n"
          "        _c.commit()\n"
          "        _c.close()\n"
          "        with open(tmp, 'rb') as f:\n            raw = f.read()")


def patch_gs(t):
    """CRM'ning Google Sheets yuborishiga ilova varaqlari qo'shiladi; Drive nusxasiga maxfiy kalitlar tushmaydi."""
    if '# app-admin-v4' in t:
        return t
    if t.count(GS_OLD) == 1:
        t = t.replace(GS_OLD, GS_NEW)
    else:
        print("Eslatma: Google Sheets bloki mos kelmadi, ilova varaqlari qo'shilmadi.")
    if t.count(BK_OLD) == 1:
        t = t.replace(BK_OLD, BK_NEW)
    return t


def patch_tg(t):
    if '# app-admin-v4' in t:
        return t
    if t.count(TG_OLD) == 1:
        return t.replace(TG_OLD, TG_NEW)
    print("Eslatma: Telegram zaxira bloki mos kelmadi, o'zgartirilmadi.")
    return t


GET_HOOK3 = ("        if u.path in ('/ilova-privacy', '/ilova-delete'):  # app-admin-v3\n"
             "            import app_order\n"
             "            return app_order.pages(sys.modules[__name__], self, u.path)\n")


GET_HOOK5 = ("        if u.path == '/ilova-tayyor':  # app-admin-v5\n"
             "            import app_order\n"
             "            return app_order.staff_page(self)\n")


def patch_get5(t):
    """Xodimlar uchun tayyor gilam rasmi sahifasi."""
    if '# app-admin-v5' in t:
        return t
    if t.count(GET) != 1:
        sys.exit("Mos kelmadi (server.py, do_GET) - hech narsa o'zgarmadi.")
    return t.replace(GET, GET + GET_HOOK5)


SCRIPT2 = """<script id="app-staff-js">
/* app-staff-v5 */
setInterval(function(){try{if(typeof S==='undefined'||!S.me||S.me.role==='admin'||document.getElementById('tayyorBtn'))return;
const a=document.createElement('a');a.id='tayyorBtn';a.href='/ilova-tayyor';a.textContent='\\ud83d\\udcf7 Tayyor gilam rasmi';
a.style.cssText='position:fixed;right:12px;bottom:84px;z-index:50;padding:10px 14px;border-radius:22px;background:#b8121a;color:#fff;font:700 13px system-ui;text-decoration:none;box-shadow:0 4px 14px #0004';document.body.appendChild(a)}catch(e){}},2000);
</script>
"""


def patch_get3(t):
    """Maxfiylik siyosati va hisobni o'chirish sahifalari (Play Market talabi)."""
    if '# app-admin-v3' in t:
        return t
    if t.count(GET) != 1:
        sys.exit("Mos kelmadi (server.py, do_GET) - hech narsa o'zgarmadi.")
    return t.replace(GET, GET + GET_HOOK3)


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
        if 'app-staff-v5' in t:
            return t
        i = t.rfind('</body>')
        return t[:i] + SCRIPT2 + t[i:]
    for old, new in PAGE_PATCH:
        if t.count(old) != 1:
            sys.exit("Mos kelmadi (index.html: %s...) - hech narsa o'zgarmadi." % old[:40])
        t = t.replace(old, new)
    i = t.rfind('</body>')
    if i < 0:
        sys.exit("Mos kelmadi (index.html oxiri) - hech narsa o'zgarmadi.")
    return t[:i] + SCRIPT + SCRIPT2 + t[i:]


def healthy():
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    for _ in range(12):
        time.sleep(1)
        try:
            base = 'http://127.0.0.1:%s' % PORT
            urllib.request.urlopen(urllib.request.Request(base + '/api/public/hello', b'{"x":1}'), timeout=5)
            urllib.request.urlopen(base + '/ilova-admin', timeout=5)
            urllib.request.urlopen(base + '/ilova-privacy', timeout=5)
            urllib.request.urlopen(base + '/', timeout=5)
            return True
        except Exception:
            pass
    return False


def main():
    files = {n: os.path.join(D, n) for n in ('server.py', 'index.html', 'app_order.py', 'bot.py')}
    read = lambda n: open(files[n], encoding='utf-8', newline='').read()
    new = {'server.py': patch_gs(patch_get5(patch_get3(patch_queue(patch_server(read('server.py')))))), 'index.html': patch_page(read('index.html')),
           'app_order.py': MODULE, 'bot.py': patch_tg(patch_bot(read('bot.py')))}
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
