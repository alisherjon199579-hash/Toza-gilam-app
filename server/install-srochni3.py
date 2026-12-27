#!/usr/bin/env python3
"""Srochni va kuryer belgisi dostavchi panelida (Marshrut kartasi va zakaz oynasi) ko'rinadi (Toza CRM, serverda root bilan).
Faqat index.html o'zgaradi; zaxira olinadi; mos kelmasa hech narsa o'zgarmaydi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST')); IP = os.path.join(D, 'index.html')
JS = r"""<script id="srochni3-js">
/* srochni-v3 */
function srBanner(o){let h='';
  if(o.fast)h+='<div class="pill p-wait" style="display:block;margin:6px 0;font-weight:700">⚡ SROCHNI: 2 kunda tayyor bo\'lishi kerak</div>';
  if(o.pk)h+='<div class="pill st-new" style="display:block;margin:6px 0;font-weight:700">🚚 Uydan yig\'ishtirib olib, yuvib qaytib tashlab beriladi</div>';
  return h}
</script>"""
P = [
 ('const body=`<div class="row"><span class="pill st-${esc(o.status)}">${ST[o.status]||\'\'}</span>',
  'const body=`${srBanner(o)}<div class="row"><span class="pill st-${esc(o.status)}">${ST[o.status]||\'\'}</span>'),
 ('<div class="name">${esc(o.name)}</div><div class="meta">${esc(o.phone)}${o.address?\' · \'+esc(o.address):\'\'}${o.slot&&SLOT[o.slot]?\' · \'+SLOT[o.slot]:\'\'}</div>',
  '<div class="name">${esc(o.name)}</div>${srBanner(o)}<div class="meta">${esc(o.phone)}${o.address?\' · \'+esc(o.address):\'\'}${o.slot&&SLOT[o.slot]?\' · \'+SLOT[o.slot]:\'\'}</div>'),
]
h = open(IP, encoding='utf-8', newline='').read()
if 'srochni-v3' in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if 'srochni-v1' not in h: sys.exit("Avval install-srochni.py kerak - hech narsa o'zgarmadi.")
for o, _ in P:
    if h.count(o) != 1: sys.exit("Mos kelmadi - hech narsa o'zgarmadi: " + o[:50])
for o, n in P: h = h.replace(o, n)
i = h.rfind('</body>')
if i < 0: sys.exit("Mos kelmadi (</body>) - hech narsa o'zgarmadi.")
h = h[:i] + JS + '\n' + h[i:]
st = time.strftime('%Y%m%d%H%M%S'); shutil.copy2(IP, IP + '.bak-sr3-' + st)
open(IP, 'w', encoding='utf-8', newline='').write(h)
if TEST: print('TEST: yozildi.'); sys.exit()
print("Tayyor. CRM sahifasini yangilang (ilovani yopib qayta oching).")
