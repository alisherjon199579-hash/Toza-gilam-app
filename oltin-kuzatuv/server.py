#!/usr/bin/env python3
"""Oltin Kuzatuv serveri: narx, yangiliklar, iqtisodiy taqvim. Faqat standart kutubxona."""
import json, os, re, threading, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ.get('TWELVE_KEY', '')
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE, LOCK = {}, threading.Lock()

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

def candles():
    if not KEY:
        raise RuntimeError("API kalit o'rnatilmagan")
    q = urllib.parse.urlencode({'symbol': 'XAU/USD', 'interval': '5min', 'outputsize': 5000, 'timezone': 'UTC', 'apikey': KEY})
    j = json.loads(get('https://api.twelvedata.com/time_series?' + q))
    if 'values' not in j:
        raise RuntimeError(j.get('message', "narx kelmadi"))
    out = []
    for v in reversed(j['values']):
        t = datetime.strptime(v['datetime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp()
        out.append({'time': int(t), **{k: float(v[k]) for k in ('open', 'high', 'low', 'close')}})
    return out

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
    return (total > 0) - (total < 0), '; '.join(w for _, w in hits)

def news():
    seen, out = set(), []
    for query in ('gold price', 'Federal Reserve rates', 'US dollar Treasury yields', 'war OR missile OR ceasefire'):
        url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
            {'q': query + ' when:1d', 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
        for it in list(ET.fromstring(get(url)).iter('item'))[:25]:
            title, link = it.findtext('title') or '', it.findtext('link') or ''
            key = title.rsplit(' - ', 1)[0].lower()
            if key in seen or not link.startswith('https://'):
                continue
            seen.add(key)
            when = parsedate_to_datetime(it.findtext('pubDate')).timestamp()
            s, why = score(title)
            out.append({'title': title, 'link': link, 'time': int(when), 'score': s, 'why': why})
    return sorted(out, key=lambda n: -n['time'])[:40]

def calendar():
    j = json.loads(get('https://nfs.faireconomy.media/ff_calendar_thisweek.json'))
    return [{'title': e['title'], 'time': int(datetime.fromisoformat(e['date']).timestamp()),
             'impact': e.get('impact'), 'forecast': e.get('forecast', ''), 'previous': e.get('previous', '')}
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

def snapshot():
    with LOCK:
        c = cached('candles', 120, candles)          # kuniga ko'pi bilan 720 so'rov
        n = cached('news', 300, news)
        k = cached('cal', 3600, calendar)
        return {'now': int(time.time()), 'candles': c['data'] or [], 'news': n['data'] or [], 'calendar': k['data'] or [],
                'nfp': nfp(k['data']),
                'fresh': {'news': time.time() - n['ok'] < 1800, 'calendar': time.time() - k['ok'] < 6 * 3600},
                'errors': [f"{name}: {x['error']}" for name, x in (('Narx', c), ('Yangilik', n), ('Taqvim', k)) if x['error']]}

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/':
            body, kind = open(os.path.join(HERE, 'index.html'), 'rb').read(), 'text/html; charset=utf-8'
        elif path == '/lib.js':
            body, kind = open(os.path.join(HERE, 'lib.js'), 'rb').read(), 'text/javascript'
        elif path == '/api/data':
            body, kind = json.dumps(snapshot()).encode(), 'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass

if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', 8088))), H).serve_forever()
