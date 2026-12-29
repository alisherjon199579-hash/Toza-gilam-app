#!/usr/bin/env python3
"""CRM ichidagi AI yordamchiga butun tizim haqida bilim berish (serverda root bilan):
 - crm_ai.py: mijozlar ilovasi va bot jadvallari (maxfiy ustunlarsiz) o'qiladi; tizim haqida bilim matni qo'shiladi.
 - ai_know.txt: bilim matni (keyinroq tahrirlash mumkin, qayta ishga tushirish shart emas).
Zaxira olinadi; xato bo'lsa qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST')); CP = os.path.join(D, 'crm_ai.py'); KP = os.path.join(D, 'ai_know.txt')
BASE = os.environ.get('BILIM_URL', 'https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/8e827b0c549181c48b44913c4eeb7862f76cd9e6/server/ai_know.txt')
KNOW = open(os.environ['BILIM_FILE'], encoding='utf-8').read() if os.environ.get('BILIM_FILE') else urllib.request.urlopen(BASE, timeout=30).read().decode('utf-8')

EXTRA = r'''EXTRA = {'app_users': 0, 'app_rate': 0, 'app_bonus': 0, 'app_ref': 0, 'app_delreq': 0, 'app_gender': 0, 'app_bday': 0,
         'app_gift': 0, 'app_chat': 0, 'app_err': 0, 'tg_users': 0, 'tg_chats': 0}
HIDE = {'tok', 'th', 'h', 'stack', 'tokn', 'data'}


def _extra(src, mem):
    for t in list(EXTRA):
        try:
            cur = src.execute('SELECT * FROM %s LIMIT 30000' % t)
        except Exception:
            continue
        cols = [d[0] for d in cur.description]
        keep = [i for i, c in enumerate(cols) if not SECRET.search(c) and c not in HIDE]
        if not keep:
            continue
        mem.execute('CREATE TABLE %s(%s)' % (t, ','.join('"%s"' % cols[i] for i in keep)))
        n = 0
        for r in cur:
            mem.execute('INSERT INTO %s VALUES(%s)' % (t, ','.join('?' * len(keep))),
                        [(r[i][:300] if isinstance(r[i], str) else r[i]) for i in keep])
            n += 1
        EXTRA[t] = n
    mem.execute('CREATE TABLE meta(k,v)')
    for k in ('app_cfg', 'app_news'):
        try:
            r = src.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
        except Exception:
            r = None
        if r:
            mem.execute('INSERT INTO meta VALUES(?,?)', (k, str(r[0])[:6000]))


def _extra_schema(db):
    out = []
    for t in EXTRA:
        try:
            cols = [r[1] for r in db.execute('PRAGMA table_info(%s)' % t)]
            if cols:
                out.append('JADVAL %s (%d qator): %s' % (t, db.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0], ', '.join(cols)))
        except Exception:
            pass
    try:
        out.append('JADVAL meta(k,v): ' + ', '.join(r[0] for r in db.execute('SELECT k FROM meta')) + " (app_cfg: mijozlar ilovasi sozlamasi JSON)")
    except Exception:
        pass
    return '\n'.join(out)


def know():
    try:
        with open(os.path.join(HERE, 'ai_know.txt'), encoding='utf-8') as f:
            return '\n\n' + f.read()[:14000]
    except OSError:
        return ''


'''
P = [
 ("def snapshot():", EXTRA + "def snapshot():"),
 ("    finally:\n        src.close()\n", "        _extra(src, mem)\n    finally:\n        src.close()\n"),
 ("    return '\\n'.join(out)[:9000] or \"Baza bo'sh.\"", "    out.append(_extra_schema(db))\n    return '\\n'.join(out)[:12000] or \"Baza bo'sh.\""),
 ("    db = snapshot()\n    try:\n        for _ in range(8):", "    system += know()\n    db = snapshot()\n    try:\n        for _ in range(8):"),
]
t = open(CP, encoding='utf-8').read()
if '_extra_schema' in t:
    if not TEST: shutil.copy2  # allaqachon: faqat bilim matnini yangilaymiz
    open(KP, 'w', encoding='utf-8').write(KNOW)
    sys.exit("Kod allaqachon o'rnatilgan. Bilim matni yangilandi.")
for o, _ in P:
    if t.count(o) != 1: sys.exit("Mos kelmadi - hech narsa o'zgarmadi: " + o[:50])
for o, n in P: t = t.replace(o, n)
st = time.strftime('%Y%m%d%H%M%S'); shutil.copy2(CP, CP + '.bak-bilim-' + st)
open(CP, 'w', encoding='utf-8').write(t)
had = os.path.exists(KP)
open(KP, 'w', encoding='utf-8').write(KNOW); os.chmod(KP, 0o644)
try:
    import py_compile; py_compile.compile(CP, doraise=True)
except Exception as e:
    shutil.copy2(CP + '.bak-bilim-' + st, CP); sys.exit('Kod xato, qaytarildi: %s' % e)
if TEST: print('TEST: yozildi.'); sys.exit()
subprocess.run(['systemctl', 'restart', 'gilam-crm'])
ok = False
for _ in range(12):
    time.sleep(1)
    try:
        if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200: ok = True; break
    except Exception: pass
if ok:
    print("Tayyor. AI yordamchiga endi tizim, mijozlar ilovasi va bot haqida ham savol bering.")
else:
    shutil.copy2(CP + '.bak-bilim-' + st, CP); subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    sys.exit("Ishlamadi - eski holatga qaytarildi.")
