#!/usr/bin/env python3
"""Srochni narxi botda va chekda (Toza CRM, serverda root bilan):
 - Telegram bot «Narxlar» va o'lcham hisobida srochni va olib ketish narxlari ko'rinadi.
 - Chekda (CRM oynasi va Telegramga ketadigan chek) srochni zakazga «SROCHNI (2 kunda tayyor)» yoziladi.
Faqat index.html va bot.py o'zgaradi; zaxira olinadi; xato bo'lsa qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html'); BP = os.path.join(D, 'bot.py')
HELP = '''def fast_price(s):
    p = s.get('price') or 0
    return s['fast'] if (s.get('fast') or 0) > 0 else p + (2000 if s.get('unit') == 'm2' else 10000)


def pk_price(s):
    v = s.get('pk')
    return int(v) if v not in (None, '') else 2000


'''
HP = [
 ("    L += [('sep',), ('c', ST.get(st, '').upper(), '', 1, 0), ('c', cap(MSG.get(st, '')), '', 0, 0)]\n",
  "    L += [('sep',), ('c', ST.get(st, '').upper(), '', 1, 0), ('c', cap(MSG.get(st, '')), '', 0, 0)]\n    if o.get('fast') and st != 'cancelled':\n        L.append(('c', 'SROCHNI (2 kunda tayyor)', '', 1, 0))\n"),
 ("def money(n):\n", HELP + "def money(n):\n"),
 ("""        for s in sv:
            out.append('%s: %s%s' % (s.get('name'), money(s.get('price')), ' / m²' if s.get('unit') == 'm2' else ''))
""", """        for s in sv:
            u = ' / m²' if s.get('unit') == 'm2' else ''
            out.append('%s: %s%s' % (s.get('name'), money(s.get('price')), u))
            out.append('   ⚡ Srochni (2 kunda tayyor): %s%s' % (money(fast_price(s)), u))
"""),
 ("""        if any(s.get('unit') == 'm2' for s in sv):
            out += ['', "Gilam narxini hisoblash uchun o'lchamini yozing, masalan: 2x3"]""",
  """        if any(s.get('unit') == 'm2' for s in sv):
            pk = max(pk_price(s) for s in sv if s.get('unit') == 'm2')
            if pk:
                out += ['', "Gilamni uyingizdan biz olib ketib, yuvib qaytarib tashlasak, kvadratiga +%s qo'shiladi." % money(pk)]
            out += ['', "Gilam narxini hisoblash uchun o'lchamini yozing, masalan: 2x3"]"""),
 ("""            out.append('%s: taxminan %s' % (s.get('name'), money(area * (s.get('price') or 0))))
""", """            out.append('%s: taxminan %s' % (s.get('name'), money(area * (s.get('price') or 0))))
            out.append('   ⚡ Srochni: taxminan %s' % money(area * fast_price(s)))
"""),
]
IPAT = [("L.push({t:'sep'},{t:'c',a:(ST[o.status]||'').toUpperCase(),bold:1},{t:'c',a:cap(MSG[o.status]||'')});\n",
         "L.push({t:'sep'},{t:'c',a:(ST[o.status]||'').toUpperCase(),bold:1},{t:'c',a:cap(MSG[o.status]||'')});\n  if(o.fast&&!cancelled)L.push({t:'c',a:'SROCHNI (2 kunda tayyor)',bold:1});\n")]
h = open(IP, encoding='utf-8', newline='').read(); b = open(BP, encoding='utf-8').read()
if 'fast_price' in b: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
for src, P, nm in ((h, IPAT, 'index.html'), (b, HP, 'bot.py')):
    for o, _ in P:
        if src.count(o) != 1: sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi: %s" % (nm, o[:50]))
for o, n in IPAT: h = h.replace(o, n)
for o, n in HP: b = b.replace(o, n)
st = time.strftime('%Y%m%d%H%M%S')
for p in (IP, BP): shutil.copy2(p, p + '.bak-s4-' + st)
open(IP, 'w', encoding='utf-8', newline='').write(h); open(BP, 'w', encoding='utf-8').write(b)
try:
    import py_compile; py_compile.compile(BP, doraise=True)
except Exception as e:
    for p in (IP, BP): shutil.copy2(p + '.bak-s4-' + st, p)
    sys.exit('Kod xato, qaytarildi: %s' % e)
if TEST: print('TEST: yozildi.'); sys.exit()
subprocess.run(['systemctl', 'restart', 'gilam-crm'])
ok = False
for _ in range(12):
    time.sleep(1)
    try:
        if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200: ok = True; break
    except Exception: pass
if ok: print("Tayyor. Botda «Narxlar» va chekda srochni ko'rinadi. CRM sahifasini yangilang.")
else:
    for p in (IP, BP): shutil.copy2(p + '.bak-s4-' + st, p)
    subprocess.run(['systemctl', 'restart', 'gilam-crm']); sys.exit("Ishlamadi - eski holatga qaytarildi.")
