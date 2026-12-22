#!/usr/bin/env python3
"""CRM: mijoz xaritada belgilagan joy zakaz kartasida «📍 Lokatsiya» belgisi bilan ko'rinadi,
zakaz ichida esa katta «Yo'nalish (xarita)» tugmasi chiqadi (dastavchi bosib to'g'ri borishi uchun).
Ishga tushirish (Toza):  curl -fsSL <raw manzil> | python3 -
Fayz uchun:              curl -fsSL <raw manzil> | CRM_DIR=/opt/fayz-crm python3 -
Mos joy topilmasa, hech narsa o'zgarmaydi. Zaxira: index.html.bak-lok. Server qayta ishga tushirilmaydi.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', '/opt/gilam-crm'), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if '/*lok-v1*/' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
A1 = "function orderCard(o){"
A2 = '<div class="row" style="margin-top:8px;gap:6px">${seesMoney()'
A3 = '</dl>${isPick(o)?`<a class="btn pri wide" href="tel:'
for a in (A1, A2, A3):
    if t.count(a) != 1:
        sys.exit("Mos kelmadi (zakaz kartasi kodi boshqacha) - hech narsa o'zgarmadi.")
FUNC = """/*lok-v1*/function locPt(o){const ls=[...(o.locs||[])].sort((a,b)=>(b.t||0)-(a.t||0));for(const l of ls){const m=String(l.v||'').match(/(-?\\d{1,2}\\.\\d{3,})\\s*,\\s*(-?\\d{1,3}\\.\\d{3,})/);if(m)return[+m[1],+m[2]]}if(o.geo&&o.geo.length===2)return[+o.geo[0],+o.geo[1]];return null}
function locPill(o){return locPt(o)?'<span class="pill p-yes">\\ud83d\\udccd Lokatsiya</span>':''}
function locBtn(o){const c=locPt(o);return c?`<a class="btn pri wide" style="margin:6px 0 10px;min-height:52px;font-size:17px" href="https://www.google.com/maps/dir/?api=1&destination=${c[0]},${c[1]}" target="_blank" rel="noopener">\\ud83d\\udccd Yo'nalish (xarita)</a>`:''}
"""
t = t.replace(A1, FUNC + A1)
t = t.replace(A2, '<div class="row" style="margin-top:8px;gap:6px">${locPill(o)}${seesMoney()')
t = t.replace(A3, '</dl>${canLoc?locBtn(o):\'\'}${isPick(o)?`<a class="btn pri wide" href="tel:')
shutil.copy2(P, P + '.bak-lok')
open(P, 'w', encoding='utf-8', newline='').write(t)
print("Tayyor: zakaz kartasida «📍 Lokatsiya» va ichida «Yo'nalish» tugmasi. Sahifani yangilang.")
