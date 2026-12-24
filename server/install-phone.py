#!/usr/bin/env python3
"""CRM: «Yangi zakaz» oynasida telefon maydoniga «+998 » oldindan yozib qo'yiladi.

Qolganini qo'lda yozasiz. Zakazni tahrirlashda mavjud raqam o'zgarmaydi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-phone. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
A = '''placeholder="+998 90 123 45 67" value="${esc(o?o.phone:'')}">'''
B = '''placeholder="+998 90 123 45 67" value="${esc(o?o.phone:'+998 ')}">'''
if B in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if t.count(A) != 1:
    sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")
shutil.copy2(P, P + '.bak-phone')
open(P, 'w', encoding='utf-8', newline='').write(t.replace(A, B))
print("Tayyor. Sahifani yangilang (Ctrl+F5).")
