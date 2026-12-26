#!/usr/bin/env python3
"""Caddy himoya sarlavhalarini BARCHA sayt fayllariga qo'shadi (/etc/caddy/Caddyfile va /etc/caddy/sites/*.caddy).
Avval install-himoya.py faqat asosiy Caddyfile'ni o'zgartirgan edi; CRM saytlari sites/ papkasida turadi.
Har bir fayl zaxiralanadi; sozlama tekshiriladi (caddy validate), xato bo'lsa hammasi qaytariladi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -"""
import glob, os, shutil, subprocess, sys, time

TEST = bool(os.environ.get('GILAM_TEST'))
CF = os.environ.get('CADDYFILE', '/etc/caddy/Caddyfile')
SITES = os.environ.get('CADDYSITES', '/etc/caddy/sites')

def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)

HDR = (
    '\theader {\n'
    '\t\tStrict-Transport-Security "max-age=31536000"\n'
    '\t\tX-Frame-Options "SAMEORIGIN"\n'
    '\t\tX-Content-Type-Options "nosniff"\n'
    '\t\tReferrer-Policy "strict-origin-when-cross-origin"\n'
    '\t\tPermissions-Policy "camera=(), microphone=(self), geolocation=(self)"\n'
    '\t\tContent-Security-Policy "frame-ancestors \'self\'"\n'
    '\t\t-Server\n'
    '\t}'
)

def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)

def patch_caddy(text):
    if 'X-Frame-Options' in text:
        return None
    out, depth, added = [], 0, 0
    for ln in text.split('\n'):
        out.append(ln)
        s = ln.strip()
        if depth == 0 and s.endswith('{') and not s.startswith(('(', '{', '#')) and s != '{':
            out.append(HDR); added += 1
        depth += s.count('{') - s.count('}') if not s.startswith('#') else 0
    return '\n'.join(out), added

def _unused():
    if not os.path.exists(CF):
        print('2) Caddyfile topilmadi - o\'tkazib yuborildi.'); return
    t = open(CF, encoding='utf-8').read()
    r = patch_caddy(t)
    if r is None:
        print('2) Caddy sarlavhalari allaqachon bor.'); return
    new, added = r
    if not added:
        print("2) Caddyfile'da sayt bloki topilmadi - o'tkazib yuborildi."); return
    if TEST:
        open(CF + '.new', 'w').write(new); print('TEST: %d blok' % added); return
    bak = CF + '.bak-' + time.strftime('%m%d-%H%M%S')
    shutil.copy2(CF, bak)
    open(CF, 'w', encoding='utf-8').write(new)
    v = sh('caddy', 'validate', '--config', CF, '--adapter', 'caddyfile')
    if v.returncode != 0:
        shutil.copy2(bak, CF)
        print("2) Caddy sozlamasi tekshiruvdan o'tmadi, eski holat qaytarildi. Hech narsa o'zgarmadi."); print((v.stderr or v.stdout)[-300:]); return
    sh('systemctl', 'reload', 'caddy')
    time.sleep(2)
    if sh('systemctl', 'is-active', 'caddy').stdout.strip() != 'active':
        shutil.copy2(bak, CF); sh('systemctl', 'restart', 'caddy')
        print("2) Caddy ishga tushmadi, eski holat qaytarildi."); return
    print("2) Caddy: himoya sarlavhalari %d ta saytga qo'shildi (zaxira: %s)." % (added, bak))

def main():
    if os.geteuid() != 0 and not TEST:
        sys.exit("Root bo'lib ishga tushiring.")
    files = [f for f in [CF] + sorted(glob.glob(os.path.join(SITES, '*.caddy'))) if os.path.isfile(f)]
    st = time.strftime('%m%d-%H%M%S'); done = []; total = 0
    for f in files:
        txt = open(f, encoding='utf-8').read()
        r = patch_caddy(txt)
        if r is None or not r[1]:
            print('  o\'tkazildi (allaqachon bor yoki sayt bloki yo\'q):', f); continue
        if TEST:
            open(f + '.new', 'w').write(r[0]); print('  TEST:', f, r[1], 'blok'); continue
        shutil.copy2(f, f + '.bak-' + st); open(f, 'w', encoding='utf-8').write(r[0]); done.append(f); total += r[1]
        print("  yozildi: %s (%d blok)" % (f, r[1]))
    if TEST or not done:
        print('Yangi o\'zgarish yo\'q.' if not TEST else 'TEST tugadi.'); return
    v = sh('caddy', 'validate', '--config', CF, '--adapter', 'caddyfile')
    ok = v.returncode == 0
    if ok:
        sh('systemctl', 'reload', 'caddy'); time.sleep(3)
        ok = sh('systemctl', 'is-active', 'caddy').stdout.strip() == 'active'
    if not ok:
        for f in done:
            shutil.copy2(f + '.bak-' + st, f)
        sh('systemctl', 'reload', 'caddy')
        print("Sozlama tekshiruvdan o'tmadi, hammasi eski holatga qaytarildi. Hech narsa o'zgarmadi."); print((v.stderr or v.stdout)[-300:]); return
    print("Tayyor: %d ta saytga himoya sarlavhalari qo'shildi." % total)

main()
