#!/usr/bin/env python3
"""Taom rejasi: telefonlar o'rtasida umumiy reja va ombor holati (sinxronlash serveri).
  GET  /api/state?key=KALIT   -> {"ents": {...}, "rev": N}
  POST /api/state?key=KALIT   -> tanasi {"ents": {...}}; server o'zidagi bilan BIRLASHTIRIB, natijani qaytaradi
Har bir yozuv (taom, bo'lim, mahsulot) alohida: u (o'zgargan vaqt) kattasi yutadi, d=1 - o'chirilgan.
Shu sababli ikki telefon bir vaqtda o'zgartirsa ham, bir-birining ishi ustidan yozilmaydi.
"""
import json, os, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get('TAOM_PORT', '8095'))
HOST = os.environ.get('TAOM_HOST', '127.0.0.1')
DATA = os.environ.get('TAOM_DATA', '/var/lib/taom-api/state.json')
KEYS = set(k for k in os.environ.get('TAOM_KEYS', 'tm_4b8e1d7a96').split(',') if k)
MAX_BODY = 2 * 1024 * 1024
TOMB_DAYS = 90
LOCK = threading.Lock()


def _tie(e):
    return '%s|%s|%s|%s' % (e.get('n') or '', e.get('tm') or '', e.get('b') or 0, e.get('p') or '')


def merge(a, b):
    """Ikki {id: yozuv} to'plamini birlashtiradi. Yangiroq (u katta) yutadi; teng bo'lsa o'chirilgani yutadi."""
    out = {}
    for k in set(a) | set(b):
        x, y = a.get(k), b.get(k)
        if x is None:
            out[k] = y
        elif y is None:
            out[k] = x
        elif x.get('u', 0) > y.get('u', 0):
            out[k] = x
        elif y.get('u', 0) > x.get('u', 0):
            out[k] = y
        else:
            if bool(x.get('d')) != bool(y.get('d')):
                out[k] = x if x.get('d') else y
            else:
                out[k] = x if _tie(x) >= _tie(y) else y
    return out


def clean(ents):
    if not isinstance(ents, dict):
        return {}
    out = {}
    for k, e in ents.items():
        if isinstance(k, str) and isinstance(e, dict) and e.get('t') in ('m', 'c', 'i') and isinstance(e.get('u'), (int, float)):
            out[k] = e
    return out


def load():
    try:
        with open(DATA, 'r', encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save(db):
    os.makedirs(os.path.dirname(DATA) or '.', exist_ok=True)
    tmp = DATA + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False)
    os.replace(tmp, DATA)


def prune(ents):
    cut = (time.time() - TOMB_DAYS * 86400) * 1000
    return {k: e for k, e in ents.items() if not (e.get('d') and e.get('u', 0) < cut)}


class H(BaseHTTPRequestHandler):
    server_version = 'TaomApi/1'

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None):
        body = json.dumps(obj if obj is not None else {}, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _key(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        return u.path, (q.get('key', [''])[0])

    def do_OPTIONS(self):
        self._send(204)

    def do_GET(self):
        path, key = self._key()
        if path.endswith('/health'):
            return self._send(200, {'ok': True})
        if not path.endswith('/api/state'):
            return self._send(404, {'error': 'topilmadi'})
        if key not in KEYS:
            return self._send(403, {'error': 'kalit noto\'g\'ri'})
        with LOCK:
            doc = load().get(key) or {}
        self._send(200, {'ents': doc.get('ents', {}), 'rev': doc.get('rev', 0)})

    def do_POST(self):
        path, key = self._key()
        if not path.endswith('/api/state'):
            return self._send(404, {'error': 'topilmadi'})
        if key not in KEYS:
            return self._send(403, {'error': 'kalit noto\'g\'ri'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n > MAX_BODY:
                return self._send(413, {'error': 'juda katta'})
            body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
        except Exception:
            return self._send(400, {'error': 'noto\'g\'ri so\'rov'})
        incoming = clean(body.get('ents'))
        with LOCK:
            db = load()
            doc = db.get(key) or {'ents': {}, 'rev': 0}
            merged = prune(merge(clean(doc.get('ents')), incoming))
            if merged != doc.get('ents'):
                doc = {'ents': merged, 'rev': doc.get('rev', 0) + 1}
                db[key] = doc
                save(db)
        self._send(200, {'ents': doc['ents'], 'rev': doc['rev']})


if __name__ == '__main__':
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print('taom-api: %s:%d, ma\'lumot: %s' % (HOST, PORT, DATA), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
