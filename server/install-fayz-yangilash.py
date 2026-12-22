#!/usr/bin/env python3
"""Fayz CRM: avto-yangilanish. Server yangilansa, ilovada «Dasturning yangi versiyasi chiqdi - Yangilash» tugmasi chiqadi.
Shuningdek sahifa keshlanmaydi (yangi o'zgarishlar darrov ko'rinadi). Toza Gilam ga tegmaydi.
Ishga tushirish: curl -fsSL <raw manzil> | python3 -     Zaxira: *.bak-yangi-<vaqt>. Ishga tushmasa, eski holat qaytariladi.
"""
import os, py_compile, shutil, subprocess, sys, tempfile, time, urllib.request

D = os.environ.get('FAYZ_DIR', '/opt/fayz-crm')
SVC = os.environ.get('FAYZ_SVC', 'fayz-crm')
PORT = os.environ.get('FAYZ_PORT', '8088')
TEST = bool(os.environ.get('GILAM_TEST'))

MODULE = r'''"""Fayz CRM: /api/ver (versiya) va sahifa keshini o'chirish."""
import hashlib, json, os


def _patch(cls):
    if getattr(cls, '_fv1', False):
        return
    o_resp, o_hdr, o_end = cls.send_response, cls.send_header, cls.end_headers

    def send_response(self, *a, **k):
        self._cc = False
        return o_resp(self, *a, **k)

    def send_header(self, k, v):
        if str(k).lower() == 'cache-control':
            self._cc = True
            if self.path.split('?')[0] in ('/', '/index.html'):
                v = 'no-cache'
        return o_hdr(self, k, v)

    def end_headers(self):
        if not getattr(self, '_cc', False) and self.path.split('?')[0] in ('/', '/index.html'):
            o_hdr(self, 'Cache-Control', 'no-cache')
        return o_end(self)
    cls.send_response, cls.send_header, cls.end_headers, cls._fv1 = send_response, send_header, end_headers, True


def handle(srv, h, path):
    _patch(type(h))
    if path != '/api/ver':
        return False
    with open(os.path.join(srv.APP, 'index.html'), 'rb') as f:
        hh = hashlib.md5(f.read()).hexdigest()[:8]
    with srv.LOCK:
        n = int(srv.meta('app_n') or 0)
        if srv.meta('app_h') != hh:
            n += 1
            srv.set_meta('app_h', hh)
            srv.set_meta('app_n', str(n))
    b = json.dumps({'h': hh, 'v': '1.%d' % n}).encode()
    h.send_response(200)
    h.send_header('Content-Type', 'application/json')
    h.send_header('Content-Length', str(len(b)))
    h.send_header('Cache-Control', 'no-store')
    h.end_headers()
    h.wfile.write(b)
    return True
'''

GET = "    def do_GET(self):\n        u = urlparse(self.path)\n"
HOOK = ("        import fayz_ver  # fayz-ver-v1\n"
        "        if fayz_ver.handle(sys.modules[__name__], self, u.path):\n"
        "            return\n")
CSS = r'''#updcard{position:fixed;left:12px;right:12px;top:calc(env(safe-area-inset-top,0px) + 10px);z-index:99999;background:var(--surface,#fff);border:1px solid var(--line,#ddd);border-radius:20px;padding:16px;box-shadow:0 8px 28px rgba(0,0,0,.22);max-width:560px;margin:0 auto}
#updcard b{display:block;font-size:20px;line-height:1.25;margin-bottom:14px;color:var(--ink,#000)}
#updcard button{display:block;width:100%;border:0;border-radius:16px;padding:16px;font-size:18px;font-weight:700;background:var(--accent,#0a6f79);color:var(--accent-ink,#fff);cursor:pointer}
#updcard button[disabled]{opacity:.75}
'''
JS = r'''<script id="upd-js">
(function(){
  var cur=null,card=null;
  function show(v){
    var t='Dasturning yangi versiyasi chiqdi: '+v;
    if(card){card.querySelector('b').textContent=t;return}
    card=document.createElement('div');card.id='updcard';
    var b=document.createElement('b');b.textContent=t;
    var btn=document.createElement('button');btn.type='button';btn.textContent='Yangilash';
    btn.addEventListener('click',function(){btn.disabled=true;btn.textContent='Yuklanmoqda…';
      var go=function(){location.reload()};
      try{if(window.caches)caches.keys().then(function(ks){return Promise.all(ks.map(function(k){return caches.delete(k)}))}).then(go,go);else go()}catch(e){go()}
      setTimeout(go,4000)});
    card.appendChild(b);card.appendChild(btn);document.body.appendChild(card)}
  function chk(){fetch('/api/ver',{cache:'no-store'}).then(function(r){return r.ok?r.json():null}).then(function(d){
    if(!d)return;if(cur===null){cur=d.h;return}if(d.h!==cur)show(d.v)}).catch(function(){})}
  chk();setInterval(chk,60000);
  document.addEventListener('visibilitychange',function(){if(!document.hidden)chk()});
})();
</script>'''


def healthy():
    subprocess.run(['systemctl', 'restart', SVC])
    for _ in range(12):
        time.sleep(1)
        try:
            urllib.request.urlopen('http://127.0.0.1:%s/' % PORT, timeout=5)
            urllib.request.urlopen('http://127.0.0.1:%s/api/ver' % PORT, timeout=5)
            return True
        except Exception:
            pass
    return False


def main():
    fs = {n: os.path.join(D, n) for n in ('server.py', 'index.html', 'fayz_ver.py')}
    srv = open(fs['server.py'], encoding='utf-8', newline='').read()
    idx = open(fs['index.html'], encoding='utf-8', newline='').read()
    if '# fayz-ver-v1' not in srv:
        if srv.count(GET) != 1:
            sys.exit("Mos kelmadi (server.py, do_GET) - hech narsa o'zgarmadi.")
        srv = srv.replace(GET, GET + HOOK)
    if 'id="upd-js"' not in idx:
        if idx.count('</body>') != 1:
            sys.exit("Mos kelmadi (index.html) - hech narsa o'zgarmadi.")
        idx = idx.replace('</body>', '<style id="upd-css">\n' + CSS + '</style>\n' + JS + '\n</body>')
    new = {'server.py': srv, 'index.html': idx, 'fayz_ver.py': MODULE}
    with tempfile.TemporaryDirectory() as tmp:
        for n in ('server.py', 'fayz_ver.py'):
            p = os.path.join(tmp, n)
            open(p, 'w', encoding='utf-8').write(new[n])
            try:
                py_compile.compile(p, doraise=True)
            except Exception as e:
                sys.exit("Xato: %s yaroqsiz (%s) - hech narsa o'zgarmadi." % (n, e))
    stamp = time.strftime('%m%d-%H%M%S')
    had = {n: os.path.exists(p) for n, p in fs.items()}
    for n, p in fs.items():
        if had[n]:
            shutil.copy2(p, p + '.bak-yangi-' + stamp)
    for n, p in fs.items():
        open(p, 'w', encoding='utf-8', newline='').write(new[n])
    os.chmod(fs['fayz_ver.py'], 0o644)
    if TEST:
        print('TEST: fayllar yozildi.')
        return
    if healthy():
        print("Tayyor: Fayz CRM endi o'zi yangilanadi. Ilovani to'liq yopib, 2 marta oching.")
    else:
        for n, p in fs.items():
            if had[n]:
                shutil.copy2(p + '.bak-yangi-' + stamp, p)
        if not had['fayz_ver.py']:
            os.remove(fs['fayz_ver.py'])
        subprocess.run(['systemctl', 'restart', SVC])
        print("Xato: ishga tushmadi, eski holat qaytarildi.")


main()
