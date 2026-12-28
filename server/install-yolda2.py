#!/usr/bin/env python3
"""Rasm qo'shish: «📷 Kamera» (bitta bosishda kamera ochiladi) va «🖼 Galereya» tugmalari (Toza CRM, serverda root bilan).
Faqat index.html o'zgaradi; zaxira olinadi; mos kelmasa hech narsa o'zgarmaydi.
Kamera to'g'ridan-to'g'ri ochilishi uchun xodimlar ilovasining yangi APK'si ham kerak (eskisida oddiy tanlash oynasi chiqadi, lekin ishlaydi).
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, sys, time
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html')
P = [('<label class="btn pri" style="display:block;text-align:center">📷 Rasm qo\'shish<input type="file" id="ph-in" accept="image/*" capture="environment" hidden></label>', '<div class="row" style="gap:8px"><label class="btn pri grow" style="text-align:center">📷 Kamera<input type="file" class="ph-in" accept="image/*" capture="environment" hidden></label><label class="btn grow" style="text-align:center">🖼 Galereya<input type="file" class="ph-in" accept="image/*" hidden></label></div>'), ("if(!t||t.id!=='ph-in'||!t.files||!t.files[0])return;", "if(!t||!t.classList||!t.classList.contains('ph-in')||!t.files||!t.files[0])return;")]
h = open(IP, encoding='utf-8', newline='').read()
if 'class="ph-in"' in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
for o, _ in P:
    if h.count(o) != 1: sys.exit("Mos kelmadi (avval install-yolda.py kerak) - hech narsa o'zgarmadi.")
for o, n in P: h = h.replace(o, n)
shutil.copy2(IP, IP + '.bak-yo2-' + time.strftime('%Y%m%d%H%M%S'))
open(IP, 'w', encoding='utf-8', newline='').write(h)
print('TEST: yozildi.' if TEST else "Tayyor. CRM sahifasini yangilang (ilovani yopib qayta oching).")
