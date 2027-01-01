#!/usr/bin/env python3
"""Reklama yuborishda tanlov (Toza CRM, serverda root bilan): «Ilovadagi mijozlarga» va «Telegram botdagi mijozlarga» alohida belgilanadi.
Faqat app_order.py o'zgaradi (zaxira olinadi; xato bo'lsa qaytariladi).
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, py_compile, shutil, subprocess, sys, time, urllib.error, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))
AP = os.path.join(D, 'app_order.py')
PATCHES = [
 ("                    add_news(srv, title, text, True, img, tr)\n                    if d.get('tg') and srv.BOT.token():",
  "                    if d.get('app') is False and not d.get('tg'):\n                        return h.send(400, {'error': 'bad'})\n                    if d.get('app') is not False:\n                        add_news(srv, title, text, True, img, tr)\n                    if d.get('tg') and srv.BOT.token():"),
 ("""<label><input type="checkbox" id="ntg" ${ad.tg?'checked':''}>""",
  """<label><input type="checkbox" id="nap" ${ad.ap===false?'':'checked'}>Ilovadagi mijozlarga (${(D.stats&&D.stats.phones)||0} kishi)</label><label><input type="checkbox" id="ntg" ${ad.tg?'checked':''}>"""),
 ("else if(t.id==='ntg')ad.tg=t.checked;", "else if(t.id==='ntg')ad.tg=t.checked;else if(t.id==='nap')ad.ap=t.checked;"),
 ("const n=ad.tg?D.tg||0:0;", "const n=ad.tg?D.tg||0:0,ap=ad.ap!==false;if(!ap&&!n)return msg('Kamida bittasini belgilang: ilova yoki bot');"),
 ("'Yuborilsinmi? Ilovada '+D.stats.phones+' kishi'+(n?', botda '+n+' kishi':'')",
  "'Yuborilsinmi? '+(ap?'Ilovada '+D.stats.phones+' kishi':'')+(ap&&n?', ':'')+(n?'botda '+n+' kishi':'')"),
 ("tg:ad.tg,rut:ad.rt,", "tg:ad.tg,app:ap,rut:ad.rt,"),
]
def apply(t):
    if "id=\"nap\"" in t: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    for o, _ in PATCHES:
        if t.count(o) != 1: sys.exit("Mos kelmadi - hech narsa o'zgarmadi.")
    for o, n in PATCHES: t = t.replace(o, n)
    return t
if __name__ == '__main__':
    src = open(AP, encoding='utf-8').read(); new = apply(src)
    bak = AP + '.bak-rt-' + time.strftime('%Y%m%d%H%M%S'); shutil.copy2(AP, bak)
    open(AP, 'w', encoding='utf-8').write(new)
    try: py_compile.compile(AP, doraise=True)
    except Exception as e:
        shutil.copy2(bak, AP); sys.exit("Xato, qaytarildi: %r" % (e,))
    if TEST: print('TEST: yozildi.'); sys.exit()
    subprocess.run(['systemctl', 'restart', 'gilam-crm'], check=False); ok = False
    for _ in range(15):
        time.sleep(1)
        try:
            urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=3); ok = True; break
        except urllib.error.HTTPError: ok = True; break
        except Exception: pass
    if not ok:
        shutil.copy2(bak, AP); subprocess.run(['systemctl', 'restart', 'gilam-crm'], check=False); sys.exit("Server ko'tarilmadi, eski holat qaytarildi.")
    print("Tayyor. Ilova panelini yangilang: Reklama bo'limida ikkita belgi chiqadi.")
