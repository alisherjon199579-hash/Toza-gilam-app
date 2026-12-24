#!/usr/bin/env python3
"""CRM: «+ Yangi zakaz» tugmasi «Asosiy» (Bosh sahifa) bo'limida ham chiqadi.

Oldin u faqat «Zakazlar» bo'limida edi. Kimga ko'rinishi o'zgarmaydi (rahbar va dostavchi).
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-fabdash. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
A = "fab.hidden=!(S.tab==='orders'&&(isAdmin()||S.me.role==='courier'))"
B = "fab.hidden=!((S.tab==='orders'||S.tab==='dash')&&(isAdmin()||S.me.role==='courier'))"
if B in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if t.count(A) != 1:
    sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")
shutil.copy2(P, P + '.bak-fabdash')
open(P, 'w', encoding='utf-8', newline='').write(t.replace(A, B))
print("Tayyor. Sahifani yangilang (Ctrl+F5).")
