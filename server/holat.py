#!/usr/bin/env python3
"""Faqat o'qiydi, hech narsani o'zgartirmaydi: qaysi yangilanishlar serverda o'rnatilganini ko'rsatadi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import glob, os
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
def rd(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''
idx = rd(os.path.join(D, 'index.html'))
py = ''.join(rd(p) for p in glob.glob(os.path.join(D, '*.py')))
C = [
 ("Buyurtma tezligi (install-app-admin)", 'order_scan' in py, "install-app-admin.py"),
 ("Kompyuter dizayni (install-desktop)", 'id="desk2"' in idx, "install-desktop.py"),
 ("Tez ochilish (install-fast)", 'fastload-v1' in idx, "install-fast.py"),
 ("Telefon +998 (install-phone)", "o?o.phone:'+998 '" in idx, "install-phone.py"),
 ("Asosiyda Yangi zakaz tugmasi (install-fab-dash)", "S.tab==='dash')&&" in idx, "install-fab-dash.py"),
 ("Xodim ruxsatlari (install-perms2)", '/* perms-fix v1 */' in idx, "install-perms2.py"),
 ("Joylar xaritasi (install-places)", 'id="places2-js"' in idx, "install-places.py"),
 ("Ovoz v3 (install-voice3)", 'voice-v3' in idx and os.path.exists(os.path.join(D, 'crm_voice.py')), "install-voice3.py"),
 ("Ovoz 3b", 'voice-v3b' in idx, "install-voice3b.py"),
 ("Ovoz 3c (model avto, [server] belgisi)", 'Taniy olmadim [server]' in idx and 'GOOD = {}' in py, "install-voice3c.py"),
 ("Ovoz 3d (PCM yozish)", 'voice-v3d' in idx, "install-voice3d.py"),
]
for n, ok, f in C:
    print(('  BOR   ' if ok else "  YO'Q  ") + n + ('' if ok else '   <- ' + f))
