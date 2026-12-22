#!/usr/bin/env python3
"""Toza Gilam mijoz ilovasini brauzerda (Chrome) ochiladigan qilish: <sayt>/ilova/

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Avval zaxira nusxa oladi. Yangi versiya ishga tushmasa, eski faylni qaytaradi.
"""
import os, py_compile, shutil, subprocess, sys, tempfile, time, urllib.request

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))
SRC = os.environ.get('GILAM_SRC')  # sinov uchun: fayllar mahalliy papkada
BASE = 'https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/d07aca9467cac382be5313283f1a7f300354ecbb/mijoz/app/src/main/'
IMGS = ['adyol', 'bruschatka', 'fasad', 'gift', 'gilam', 'hero', 'korpacha', 'mebel', 'parda', 'yostiq']
MANIFEST = ('{"name":"Toza Gilam","short_name":"Toza Gilam","start_url":"/ilova/","scope":"/ilova/","display":"standalone",'
            '"background_color":"#ffffff","theme_color":"#b8121a","icons":[{"src":"icon.png","sizes":"432x432","type":"image/png","purpose":"any"}]}')
MODULE = r'''"""Mijoz ilovasining brauzer varianti (/ilova/)."""
import os, re

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app-web')
TYPES = {'html': 'text/html; charset=utf-8', 'js': 'application/javascript; charset=utf-8', 'jpg': 'image/jpeg', 'png': 'image/png',
         'webmanifest': 'application/manifest+json', 'css': 'text/css; charset=utf-8'}


def serve(h, path):
    if path == '/ilova':
        return h.send(301, b'', 'text/plain', [('Location', '/ilova/')])
    name = path[len('/ilova/'):] or 'index.html'
    if not re.match(r'^(index\.html|i18n\.js|leaflet\.js|leaflet\.css|manifest\.webmanifest|icon\.png|img/[a-z0-9_-]+\.(jpg|png))$', name):
        return h.send(404, b'{"error":"notfound"}')
    try:
        with open(os.path.join(WEB, name), 'rb') as f:
            body = f.read()
    except OSError:
        return h.send(404, b'{"error":"notfound"}')
    cache = 'no-cache' if name.endswith(('.html', '.js', '.webmanifest')) else 'public, max-age=86400'
    return h.send(200, body, TYPES[name.rsplit('.', 1)[1]], [('Cache-Control', cache)])
'''
GET = "    def do_GET(self):\n        u = urlparse(self.path)\n"
HOOK = ("        if u.path == '/ilova' or u.path.startswith('/ilova/'):  # app-web-v1\n"
        "            import app_web\n"
        "            return app_web.serve(self, u.path)\n")


def fetch(name):
    if SRC:
        return open(os.path.join(SRC, name), 'rb').read()
    return urllib.request.urlopen(BASE + name, timeout=30).read()


def build(dst):
    os.makedirs(os.path.join(dst, 'img'), exist_ok=True)
    html = fetch('assets/index.html').decode('utf-8')
    if '</head>' not in html or '<meta name="viewport"' not in html:
        sys.exit("Xato: ilova sahifasi kutilganday emas - hech narsa o'zgarmadi.")
    if html.count("'https://162-250-122-181.sslip.io'") != 1:
        sys.exit("Xato: ilova sahifasida server manzili topilmadi - hech narsa o'zgarmadi.")
    html = html.replace("'https://162-250-122-181.sslip.io'", 'location.origin')  # qaysi manzildan ochilsa, o'sha serverga ulanadi
    html = html.replace('</head>', '<link rel="manifest" href="manifest.webmanifest"><link rel="icon" href="icon.png"><meta name="theme-color" content="#b8121a"></head>', 1)
    open(os.path.join(dst, 'index.html'), 'w', encoding='utf-8').write(html)
    for n, src in (('i18n.js', 'assets/i18n.js'), ('leaflet.js', 'assets/leaflet.js'), ('leaflet.css', 'assets/leaflet.css'), ('icon.png', 'res/drawable-nodpi/ic_icon.png')):
        open(os.path.join(dst, n), 'wb').write(fetch(src))
    for n in IMGS:
        open(os.path.join(dst, 'img', n + '.jpg'), 'wb').write(fetch('assets/img/%s.jpg' % n))
    open(os.path.join(dst, 'manifest.webmanifest'), 'w').write(MANIFEST)


def healthy():
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    for _ in range(12):
        time.sleep(1)
        try:
            base = 'http://127.0.0.1:%s' % PORT
            urllib.request.urlopen(base + '/ilova/', timeout=5)
            urllib.request.urlopen(base + '/', timeout=5)
            return True
        except Exception:
            pass
    return False


def main():
    sp = os.path.join(D, 'server.py')
    t = open(sp, encoding='utf-8', newline='').read()
    if '# app-web-v1' not in t:
        if t.count(GET) != 1:
            sys.exit("Mos kelmadi (server.py, do_GET) - hech narsa o'zgarmadi.")
        t = t.replace(GET, GET + HOOK)
    with tempfile.TemporaryDirectory() as tmp:
        build(os.path.join(tmp, 'w'))
        for n, s in (('server.py', t), ('app_web.py', MODULE)):
            p = os.path.join(tmp, n)
            open(p, 'w', encoding='utf-8').write(s)
            try:
                py_compile.compile(p, doraise=True)
            except Exception as e:
                sys.exit("Xato: %s yaroqsiz (%s) - hech narsa o'zgarmadi." % (n, e))
        stamp = time.strftime('%m%d-%H%M%S')
        had = os.path.exists(sp)
        shutil.copy2(sp, sp + '.bak-' + stamp)
        wd = os.path.join(D, 'app-web')
        shutil.rmtree(wd + '.new', ignore_errors=True)
        shutil.copytree(os.path.join(tmp, 'w'), wd + '.new')
        shutil.rmtree(wd, ignore_errors=True)
        os.rename(wd + '.new', wd)
        open(sp, 'w', encoding='utf-8', newline='').write(t)
        open(os.path.join(D, 'app_web.py'), 'w', encoding='utf-8').write(MODULE)
    if TEST:
        print('TEST: fayllar yozildi.')
        return
    if healthy():
        print("Tayyor: ilova brauzerda ochiladi - /ilova/")
    else:
        shutil.copy2(sp + '.bak-' + stamp, sp)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        print("Xato: yangi versiya ishga tushmadi, eski fayl qaytarildi.")


main()
