#!/usr/bin/env python3
"""CRM ovoz: server ovozi ulanmagan bo'lsa qayta tekshirsin (sahifani yangilamasdan ham), va qaysi
yo'l ishlatilgani xatoda ko'rinsin ([brauzer ovozi]). Faqat index.html o'zgaradi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if 'voice-v3b' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
E = [
    ("if(srv!==null)return Promise.resolve(srv);", "/*voice-v3b*/if(srv===true)return Promise.resolve(true);"),
    ("barShow('Ovoz tanilmadi'+(err?' ('+err+')':'')+'. Qayta", "barShow('Ovoz tanilmadi [brauzer ovozi]'+(err?' ('+err+')':'')+'. Qayta"),
]
for a, b in E:
    if t.count(a) != 1:
        sys.exit("Mos kelmadi (avval install-voice3 bajarilsin) - hech narsa o'zgarmadi.")
    t = t.replace(a, b)
shutil.copy2(P, P + '.bak-v3b')
open(P, 'w', encoding='utf-8', newline='').write(t)
print("Tayyor. Telefonda sahifani to'liq yangilang (brauzerni yopib qayta oching yoki keshni tozalang).")
