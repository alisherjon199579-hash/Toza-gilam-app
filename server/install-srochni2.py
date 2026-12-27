#!/usr/bin/env python3
"""Srochni belgisi matnini aniqlashtirish (Toza CRM, serverda root bilan): faqat index.html'dagi bitta yozuv almashadi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST')); IP = os.path.join(D, 'index.html')
O = "🚚 Biz olib ketamiz (gilamga qo'shimcha)"
N = "🚚 Kuryer uydan yig'ishtirib olib, yuvib qaytib tashlab bersin (gilamga qo'shimcha)"
h = open(IP, encoding='utf-8', newline='').read()
if N in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if h.count(O) != 1: sys.exit("Mos kelmadi (avval install-srochni.py kerak) - hech narsa o'zgarmadi.")
bak = IP + '.bak-sr2-' + time.strftime('%Y%m%d%H%M%S'); shutil.copy2(IP, bak)
open(IP, 'w', encoding='utf-8', newline='').write(h.replace(O, N))
if TEST: print('TEST: yozildi.'); sys.exit()
print("Tayyor. CRM sahifasini yangilang (ilovani yopib qayta oching).")
