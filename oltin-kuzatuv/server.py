#!/usr/bin/env python3
"""Oltin Kuzatuv serveri: narx, yangiliklar, iqtisodiy taqvim. Faqat standart kutubxona."""
import gzip, hashlib, hmac, http.client, json, os, re, secrets, threading, time, urllib.parse, urllib.request
import bars, engine, news_uz, research
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ.get('TWELVE_KEY', '')
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = {}
VERSION = hashlib.sha256(b''.join(open(os.path.join(HERE, f), 'rb').read() for f in sorted(os.listdir(HERE))
                                  if os.path.isfile(os.path.join(HERE, f)))).hexdigest()[:12]

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 OltinKuzatuv'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()

def cached(name, ttl, fn):
    """Natijani ttl soniya saqlaydi; xato bo'lsa ham qayta-qayta so'ramaydi."""
    c = CACHE.get(name)
    if c and time.time() - c['t'] < ttl:
        return c
    try:
        c = {'t': time.time(), 'data': fn(), 'ok': time.time(), 'error': None}
    except Exception as e:  # kalit xato matniga tushmasin
        msg = str(e).replace(KEY, '***') if KEY else str(e)
        c = {'t': time.time(), 'data': c['data'] if c else None, 'ok': c['ok'] if c else 0, 'error': msg[:200]}
    CACHE[name] = c
    return c

def candles(end=None):
    if not KEY:
        raise RuntimeError("API kalit o'rnatilmagan")
    p = {'symbol': 'XAU/USD', 'interval': '5min', 'outputsize': 5000, 'timezone': 'UTC', 'apikey': KEY}
    if end:
        p['end_date'] = datetime.fromtimestamp(end, timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    j = json.loads(get('https://api.twelvedata.com/time_series?' + urllib.parse.urlencode(p)))
    if 'values' not in j:
        raise RuntimeError(j.get('message', "narx kelmadi"))
    out = []
    for v in reversed(j['values']):
        t = datetime.strptime(v['datetime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp()
        out.append({'time': int(t), **{k: float(v[k]) for k in ('open', 'high', 'low', 'close')}})
    return out

RESEARCH = {'data': None}

def history():
    """Tarixda sinov uchun: joriy 5000 shamdan oldingi 6 sahifa, 100 kundan ortiq (kuniga bir marta)."""
    out = cached('candles', 120, candles)['data'] or []
    for _ in range(6):
        if not out:
            raise RuntimeError("narx yo'q")
        time.sleep(10)
        older = candles(out[0]['time'] - 1)
        out = [x for x in older if x['time'] < out[0]['time']] + out
    result = engine.backtest(out)
    try:
        RESEARCH['data'] = research.run(out)
    except Exception as e:
        print('tadqiqot:', type(e).__name__, str(e)[:150], flush=True)
        RESEARCH['data'] = {'error': type(e).__name__}
    return result

# (andoza, oltinga ta'siri, izoh)
RULES = [
    (r'rate cut|cuts? (interest )?rates|dovish', 1, "Stavka pasayishi kutilsa, oltin odatda ko'tariladi"),
    (r'rate hike|raises? (interest )?rates|hikes? rates|more hikes|hawkish', -1, "Stavka oshishi oltinga bosim beradi"),
    (r'dollar (rises|gains|climbs|strengthens|surges|jumps)|strong(er)? dollar', -1, "Dollar kuchayishi oltinni tushiradi"),
    (r'dollar (falls|drops|slides|weakens|sinks|eases)|weak(er)? dollar', 1, "Dollar susayishi oltinni ko'taradi"),
    (r'yields? (rise|climb|jump|surge)', -1, "Obligatsiya daromadi oshishi oltinga salbiy"),
    (r'yields? (fall|drop|slide|ease)', 1, "Obligatsiya daromadi pasayishi oltinga ijobiy"),
    (r'missile|air ?strikes?|invasion|invades|escalat|declares? war|nuclear test', 1, "Geosiyosiy xavf oshsa, xavfsiz aktivga talab ortadi"),
    (r'ceasefire|peace (deal|agreement|talks)', -1, "Keskinlik pasaysa, oltinga talab kamayadi"),
    (r'central banks? (buy|buying|purchases|add)', 1, "Markaziy banklar xaridi oltinni qo'llaydi"),
]

def score(title):
    hits = [(s, why) for rx, s, why in RULES if re.search(rx, title, re.I)]
    total = sum(s for s, _ in hits)
    if re.search(r"fade|unlikely|rules? out|less likely|no (more )?rate|pushes? back|dims?\b|doubts?", title, re.I):
        return 0, "Sarlavhada inkor yoki shubha bor"
    return (total > 0) - (total < 0), '; '.join(w for _, w in hits)

def news():
    seen, out = set(), []
    for query in ('gold price', 'Federal Reserve rates', 'US dollar Treasury yields', 'war OR missile OR ceasefire'):
        url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
            {'q': query + ' when:1d', 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
        for it in list(ET.fromstring(get(url)).iter('item'))[:25]:
            title, link = it.findtext('title') or '', it.findtext('link') or ''
            key = title.rsplit(' - ', 1)[0].lower()
            if key in seen or not link.startswith('https://') or not news_uz.relevant(title):
                continue
            seen.add(key)
            when = parsedate_to_datetime(it.findtext('pubDate')).timestamp()
            s, why = score(title)
            out.append({'title': title, 'link': link, 'time': int(when), 'score': s, 'why': why})
    return sorted(out, key=lambda n: -n['time'])[:40]

def translated():
    c = cached('news', 300, news)
    return news_uz.add_translations(c['data'] or []) + (c['data'] or [])[15:]

def calendar():
    j = json.loads(get('https://nfs.faireconomy.media/ff_calendar_thisweek.json'))
    return [{'title': e['title'], 'time': int(datetime.fromisoformat(e['date']).timestamp()),
             'impact': e.get('impact'), 'explain': news_uz.explain_event(e['title']), 'forecast': e.get('forecast', ''), 'previous': e.get('previous', '')}
            for e in j if e.get('country') == 'USD' and e.get('impact') in ('High', 'Medium')]

def payrolls():
    j = json.loads(get('https://api.bls.gov/publicAPI/v1/timeseries/data/CES0000000001'))
    a, b = j['Results']['series'][0]['data'][:2]
    return {'month': f"{a['year']}-{a['period'][1:]}", 'change': float(a['value']) - float(b['value'])}

def nfp(events):
    """Non-Farm chiqqandan keyin 6 soat davomida haqiqiy raqamni prognoz bilan solishtiradi."""
    now = time.time()
    for e in events or []:
        if e['title'] == 'Non-Farm Employment Change' and 0 <= now - e['time'] <= 6 * 3600:
            p = cached('bls', 900, payrolls)
            d = datetime.fromtimestamp(e['time'], timezone.utc)
            want = f"{d.year if d.month > 1 else d.year - 1}-{(d.month - 2) % 12 + 1:02d}"
            m = re.match(r'\s*(-?[\d.]+)K', e['forecast'])
            if not p['data'] or p['data']['month'] != want or not m:
                return {'waiting': True}
            actual, forecast = p['data']['change'], float(m.group(1))
            diff = actual - forecast
            return {'waiting': False, 'actual': actual, 'forecast': forecast, 'score': 0 if abs(diff) < 30 else (-1 if diff > 0 else 1)}
    return None

STATE = {'snap': None}
STATE_DIR = os.environ.get('STATE_DIRECTORY', '/tmp')
SENT = os.path.join(STATE_DIR, 'oltin-last-signal')
try:
    import push
    PUSH = push.Push(STATE_DIR)
except Exception as e:  # kutubxona bo'lmasa ham ilova ishlayveradi
    print('push o‘chiq:', e, flush=True)
    PUSH = None

def notify(s):
    """Har bir M15 signal bir marta yuboriladi; bir yo'nalishda 1 soat ichida takrorlanmaydi."""
    if not (s['ok'] and PUSH and PUSH.subs):
        return False
    try:
        t, d = open(SENT).read().split()
        if int(d) == s['dir'] and s['time'] - int(t) < 3600:
            return False
    except (OSError, ValueError):
        pass
    sent, errors = PUSH.broadcast({'title': f"{'🟢 BUY' if s['dir'] > 0 else '🔴 SELL'} signali — XAUUSD",
                                   'body': f"Kirish {s['price']} · SL {s['sl']} · TP {s['tp']}\nKafolat emas.", 'tag': 'signal'})
    if not sent:
        raise RuntimeError('Bildirishnoma ketmadi: ' + '; '.join(errors))
    with open(SENT, 'w') as f:
        f.write(f"{s['time']} {s['dir']}")
    return True

def announce():
    """Yangi versiya o'rnatilgan bo'lsa, qurilmalarga bir marta xabar beradi."""
    path = os.path.join(STATE_DIR, 'version')
    try:
        old = open(path).read()
    except OSError:
        old = ''
    with open(path, 'w') as f:
        f.write(VERSION)
    if old and old != VERSION and PUSH and PUSH.subs:
        PUSH.broadcast({'title': '⬆️ Oltin Kuzatuv yangilandi', 'body': 'Yangi versiya o‘rnatildi.', 'tag': 'update'})

QUOTE = 'https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD'
TICK = {'price': None, 'time': 0, 'seen': 0}

def quote(raw):
    """Swissquote javobidan eng yangi bid narx va vaqt (soniya)."""
    best = max(json.loads(raw), key=lambda x: x['ts'])
    return round(float(best['spreadProfilePrices'][0]['bid']), 2), best['ts'] / 1000

TOKEN_FILE = os.path.join(STATE_DIR, 'mt5-token')
MT5 = {'seen': 0}

def mt5_token():
    """MT5 sovetnigi uchun maxfiy kalit: birinchi ishga tushishda yaratiladi."""
    try:
        return open(TOKEN_FILE).read().strip()
    except OSError:
        t = secrets.token_hex(16)
        with os.fdopen(os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
            f.write(t)
        return t

def mt5_active():
    return time.time() - MT5['seen'] < 10

BARS = bars.Bars(os.path.join(STATE_DIR, 'bars.json'))

def publish(price, when):
    try:
        BARS.add(price, when, time.time())
    except OSError as e:
        print('sham saqlanmadi:', e, flush=True)
    with NEW:
        TICK['price'], TICK['time'] = price, when
        NEW.notify_all()

WAKE = threading.Event()
NEW = threading.Condition()
STREAMS = threading.BoundedSemaphore(30)

def viewed():
    """Kimdir narxni so'radi: uxlab yotgan bo'lsa darhol uyg'otadi."""
    TICK['seen'] = time.time()
    WAKE.set()

def fetch_quote(conn):
    """Bitta ulanishni qayta ishlatadi, shunda har so'rov tezroq keladi."""
    u = urllib.parse.urlsplit(QUOTE)
    conn = conn or http.client.HTTPSConnection(u.netloc, timeout=8)
    conn.request('GET', u.path, headers={'User-Agent': 'Mozilla/5.0 OltinKuzatuv'})
    r = conn.getresponse()
    body = r.read()
    if r.status != 200:
        raise RuntimeError(f'HTTP {r.status}')
    return conn, body

def tick_loop():
    """Kimdir ilovani ochib turgan bo'lsa har 0,5 soniyada, bo'lmasa har 2 soniyada (shamlar to'liq yig'ilishi uchun)."""
    conn, fails = None, 0
    while True:
        started = time.time()
        WAKE.clear()
        try:
            try:
                conn, body = fetch_quote(conn)
            except (http.client.HTTPException, OSError):  # eskirgan ulanish: yangisini ochamiz
                conn, body = fetch_quote(None)
            price, when = quote(body)
            fails = 0
            if not mt5_active():  # MT5 narxi kelayotgan bo'lsa, u ustun
                publish(price, when)
        except Exception as e:
            conn, fails = None, fails + 1
            print('jonli narx:', type(e).__name__, str(e)[:100], flush=True)
            time.sleep(min(2 ** fails, 30))  # manba rad etsa, so'rovni siyraklashtiramiz
        if time.time() - TICK['seen'] < 30:
            time.sleep(max(0, 0.5 - (time.time() - started)))
        else:
            WAKE.wait(2)

def tick_json():
    return json.dumps({'price': TICK['price'], 'time': TICK['time'], 'now': time.time(),
                       'src': 'MT5' if mt5_active() else 'Swissquote'})

def refresh():
    c = cached('candles', 115, candles)              # kuniga ko'pi bilan ~750 so'rov
    items_uz = translated()
    n = CACHE['news']
    k = cached('cal', 3600, calendar)
    now = int(time.time())
    data, events, items = BARS.apply(c['data'] or [], time.time()), k['data'] or [], items_uz
    release = nfp(events)
    fresh = {'news': now - n['ok'] < 1800, 'calendar': now - k['ok'] < 6 * 3600}
    sig = engine.signal(data, items, events, release, fresh, now) if data else {'ok': False, 'checks': [["Narx yo'q", False]], 'time': 0}
    try:
        forward = research.forward(data, os.path.join(STATE_DIR, 'forward.json')) if data else None
    except Exception as e:
        print('sinov:', type(e).__name__, str(e)[:150], flush=True)
        forward = None
    errors = [f"{name}: {x['error']}" for name, x in (('Narx', c), ('Yangilik', n), ('Taqvim', k)) if x['error']]
    try:
        notify(sig)
    except Exception as e:
        errors.append(str(e)[:200])
    STATE['snap'] = {'now': now, 'candles': data, 'lines': engine.lines(data) if data else {}, 'signal': sig,
                     'news': items, 'forward': forward, 'calendar': events, 'nfp': release, 'errors': errors}

def loop():
    while True:
        try:
            refresh()
        except Exception as e:
            print('xato:', type(e).__name__, e, flush=True)
        time.sleep(30)

def test_loop():
    time.sleep(70)
    while True:
        c = cached('history', 86400, history)
        time.sleep(3600 if c['error'] else 86400)

def snapshot():
    h = CACHE.get('history') or {}
    return dict(STATE['snap'] or {'errors': ["Server ma'lumot yig'yapti, 1 daqiqa kuting"]}, backtest=h.get('data'), version=VERSION)

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        files = {'/sw.js': 'text/javascript', '/manifest.json': 'application/manifest+json', '/icon.png': 'image/png'}
        if path in files:
            body, kind = open(os.path.join(HERE, path[1:]), 'rb').read(), files[path]
        elif path == '/api/key':
            body, kind = json.dumps({'key': PUSH.public if PUSH else None}).encode(), 'application/json'
        elif path == '/api/research':
            body, kind = json.dumps(RESEARCH['data']).encode(), 'application/json'
        elif path == '/api/stream':
            return self.stream()
        elif path == '/api/price':
            viewed()
            body, kind = tick_json().encode(), 'application/json'
        elif path == '/api/signal':  # telefon ilovasi uchun yengil javob
            snap = snapshot()
            sig = snap.get('signal') or {}
            body, kind = json.dumps({'version': VERSION, 'price': (snap.get('candles') or [{}])[-1].get('close'),
                                     **{k: sig.get(k) for k in ('ok', 'dir', 'sl', 'tp', 'time')},
                                     'entry': sig.get('price')}).encode(), 'application/json'
        elif path == '/':
            body, kind = open(os.path.join(HERE, 'index.html'), 'rb').read(), 'text/html; charset=utf-8'
        elif path == '/lib.js':
            body, kind = open(os.path.join(HERE, 'lib.js'), 'rb').read(), 'text/javascript'
        elif path == '/api/data':
            body, kind = json.dumps(snapshot()).encode(), 'application/json'
        else:
            return self.send_error(404)
        small = len(body) < 1500 or path == '/icon.png' or 'gzip' not in self.headers.get('Accept-Encoding', '')
        if not small:
            body = gzip.compress(body, 5)
        self.send_response(200)
        self.send_header('Content-Type', kind)
        if not small:
            self.send_header('Content-Encoding', 'gzip')
        # kutubxona o'zgarmaydi: telefon uni bir marta yuklab, saqlab qo'yadi
        self.send_header('Cache-Control', 'public, max-age=2592000' if path == '/lib.js' else 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def stream(self):
        """Narx o'zgarishi bilan darhol yuboradi (Server-Sent Events)."""
        if not STREAMS.acquire(blocking=False):
            return self.send_error(503)
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            last, sent, end = None, 0, time.time() + 600
            while time.time() < end:
                viewed()
                with NEW:
                    NEW.wait(1)
                if TICK['price'] != last or time.time() - sent >= 2:
                    last, sent = TICK['price'], time.time()
                    self.wfile.write(f'data: {tick_json()}\n\n'.encode())
                    self.wfile.flush()
        except OSError:
            pass  # telefon ulanishni yopdi
        finally:
            STREAMS.release()

    def mt5_tick(self):
        """MT5 sovetnigidan narx. Kalitsiz so'rov qabul qilinmaydi."""
        if not hmac.compare_digest(self.headers.get('X-Token', '').encode(), mt5_token().encode()):
            return self.send_error(403)
        try:
            n = int(self.headers.get('Content-Length', 0))
            if not 0 < n < 200:
                return self.send_error(400)
            bid = float(json.loads(self.rfile.read(n))['bid'])
            if not 100 < bid < 100000:
                raise ValueError(bid)
        except (ValueError, KeyError, TypeError):
            return self.send_error(400)
        MT5['seen'] = time.time()
        publish(round(bid, 2), time.time())
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        """/api/subscribe — qurilmani ro'yxatga oladi va o'ziga sinov xabari yuboradi."""
        if self.path == '/api/tick':
            return self.mt5_tick()
        try:
            n = int(self.headers.get('Content-Length', 0))
            if self.path != '/api/subscribe' or not PUSH or not 0 < n < 4000:
                return self.send_error(404)
            if self.headers.get('Content-Type') != 'application/json':
                return self.send_error(415)
            sub = json.loads(self.rfile.read(n))
            PUSH.add(sub)
            PUSH.send(sub['endpoint'], {'title': '✅ Bildirishnoma yoqildi', 'body': 'Signal chiqsa shu yerga keladi.'})
        except Exception as e:
            print('obuna xatosi:', type(e).__name__, str(e)[:150], flush=True)
            return self.send_error(400)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *a):
        pass

if __name__ == '__main__':
    mt5_token()
    threading.Thread(target=tick_loop, daemon=True).start()
    threading.Thread(target=announce, daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=test_loop, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', 8088))), H).serve_forever()
