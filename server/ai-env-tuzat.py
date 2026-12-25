#!/usr/bin/env python3
"""ai.env ni tekshiradi va ANTHROPIC_API_KEY yo'qolgan bo'lsa, eski joydan (/opt/gilam-ai/.env yoki zaxiralardan) qaytaradi.
Kalit qiymatlari ekranga chiqmaydi. Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -"""
import glob, os, re, shutil, time
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
P = os.path.join(D, 'ai.env')
def rd(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''
def kv(text):
    out = {}
    for l in text.split('\n'):
        if '=' in l and not l.lstrip().startswith('#'):
            k, v = l.split('=', 1); out[k.strip()] = v.strip()
    return out
cur = rd(P)
print("ai.env ichidagi nomlar:", ', '.join(sorted(kv(cur))) or "(bo'sh yoki yo'q)")
# yopishib qolgan qatorlarni ajratish: ...kalitGEMINI_MODEL=...
fixed = re.sub(r'([A-Za-z0-9_\-])(GEMINI_MODEL=|GEMINI_API_KEY=|AI_MODEL=|API_BASE=|GEMINI_BASE=)', r'\1\n\2', cur)
d = kv(fixed)
if not d.get('ANTHROPIC_API_KEY'):
    srcs = ['/opt/gilam-ai/.env'] + sorted(glob.glob(os.path.join(D, 'ai.env.*')) + glob.glob(os.path.join(D, '*.bak*ai.env*')), reverse=True)
    for s in srcs:
        k = kv(rd(s)).get('ANTHROPIC_API_KEY')
        if k:
            d['ANTHROPIC_API_KEY'] = k
            print("ANTHROPIC_API_KEY topildi: %s (qiymati ko'rsatilmaydi)" % s)
            break
if not d.get('ANTHROPIC_API_KEY'):
    raise SystemExit("ANTHROPIC_API_KEY hech qayerda topilmadi. Uni qaytadan qo'yish kerak (men yo'l ko'rsataman). Hech narsa o'zgarmadi.")
if os.path.exists(P):
    shutil.copy2(P, P + '.bak-' + time.strftime('%m%d-%H%M%S'))
order = ['ANTHROPIC_API_KEY', 'AI_MODEL', 'GEMINI_API_KEY', 'GEMINI_MODEL']
lines = ['%s=%s' % (k, d[k]) for k in order if d.get(k)] + ['%s=%s' % (k, v) for k, v in d.items() if k not in order and v]
open(P, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
try:
    db = '/var/lib/gilam-crm/crm.db'
    st = os.stat(db if os.path.exists(db) else D); os.chmod(P, 0o600); os.chown(P, st.st_uid, st.st_gid)  # xizmat bazani yozadigan foydalanuvchi o'qiydi
except Exception: pass
print("Tayyor. Hozirgi nomlar:", ', '.join(k for k in order if d.get(k)))
print("CRM'da AI yordamchini qayta sinang (xizmatni qayta ishga tushirish shart emas).")
