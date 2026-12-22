#!/usr/bin/env python3
"""Fayz CRM: zakaz kartasida «Mijoz: ism» o'rniga manzil KATTA yozuvda ko'rinadi (telefon pastda kichik).
Faqat Fayz CRM ga ishlaydi (Toza Gilam ga tegmaydi). Ishga tushirish: curl -fsSL <raw manzil> | python3 -
Mos joy topilmasa, hech narsa o'zgarmaydi. Zaxira: index.html.bak-manzil
"""
import os, re, shutil, sys

D = os.environ.get('FAYZ_DIR', '/opt/fayz-crm')
P = os.path.join(D, 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if '/*fayz-manzil*/' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
pat = re.compile(r"""<div class="on">Mijoz: \$\{esc\(o\.name\)\}</div><div class="meta">\$\{esc\(o\.phone\)\}\$\{o\.address\?' · '\+esc\(o\.address\):''\}</div>""")
new = """<div class="on" style="font-size:22px;line-height:1.25;font-weight:800">${esc(o.address||o.name||'Manzil yo\\'q')/*fayz-manzil*/}</div><div class="meta">${esc(o.phone)}</div>"""
if len(pat.findall(t)) != 1:
    sys.exit("Mos kelmadi (zakaz kartasi kodi boshqacha) - hech narsa o'zgarmadi.")
shutil.copy2(P, P + '.bak-manzil')
open(P, 'w', encoding='utf-8', newline='').write(pat.sub(lambda m: new, t))
print("Tayyor: zakaz kartasida manzil katta yozuvda. Fayz CRM sahifasini yangilab ko'ring (server qayta ishga tushirish shart emas).")
