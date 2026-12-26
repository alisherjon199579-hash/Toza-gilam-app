#!/usr/bin/env python3
"""Server himoyasini qattiqlashtirish (serverda, root). Har bir qadam xavfsiz va qaytariladi:
 1) Ma'lumotlar bazasi, zaxira nusxalar va kalit fayllari boshqa foydalanuvchilarga yopiladi (egasiga tegmaydi).
 2) Caddy saytlariga himoya sarlavhalari qo'shiladi: HSTS, X-Frame-Options, nosniff, Permissions-Policy, frame-ancestors.
    Sozlama tekshiriladi (caddy validate); xato bo'lsa eski Caddyfile qaytariladi.
 3) Xavfsizlik yangilanishlari o'rnatiladi (apt upgrade; xizmatlar o'zi qayta ishga tushmaydi, kerak bo'lsa keyin reboot).
SSH va firewall'ga TEGMAYDI. Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import glob, os, re, shutil, subprocess, sys, time

TEST = bool(os.environ.get('GILAM_TEST'))
CF = os.environ.get('CADDYFILE', '/etc/caddy/Caddyfile')
SNIP = '''(himoya_sarlavha) {
\theader {
\t\tStrict-Transport-Security "max-age=31536000"
\t\tX-Frame-Options "SAMEORIGIN"
\t\tX-Content-Type-Options "nosniff"
\t\tReferrer-Policy "strict-origin-when-cross-origin"
\t\tPermissions-Policy "camera=(), microphone=(self), geolocation=(self)"
\t\tContent-Security-Policy "frame-ancestors 'self'"
\t\t-Server
\t}
}
'''

def sh(*a, **k):
    return subprocess.run(a, capture_output=True, text=True, **k)

def perms():
    n = 0
    paths = ['/var/lib/gilam-crm', '/var/lib/fayz-crm', '/opt/gilam-nazorat'] + glob.glob('/root/*zaxira*') + glob.glob('/var/backups/gilam*') + glob.glob('/var/backups/fayz*')
    for p in paths:
        if os.path.exists(p):
            sh('chmod', '-R', 'o-rwx', p); n += 1
    for p in glob.glob('/opt/*/ai.env*') + glob.glob('/opt/*/.env*') + glob.glob('/opt/*/*.p12'):
        if os.path.isfile(p):
            os.chmod(p, 0o600); n += 1
    print("1) Ruxsatlar qattiqlashtirildi (%d joy). Xizmatlar bazani o'qiy oladi (egasi o'zgarmadi)." % n)

def patch_caddy(text):
    if 'himoya_sarlavha' in text:
        return None
    out, depth, added = [], 0, 0
    for ln in text.split('\n'):
        out.append(ln)
        s = ln.strip()
        if depth == 0 and s.endswith('{') and not s.startswith(('(', '{', '#')) and s != '{':
            out.append('\timport himoya_sarlavha'); added += 1
        depth += s.count('{') - s.count('}') if not s.startswith('#') else 0
    return '\n'.join(out).rstrip('\n') + '\n\n' + SNIP, added  # snippet oxirida: global blok birinchi turishi shart

def caddy():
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

def upgrades():
    env = dict(os.environ, DEBIAN_FRONTEND='noninteractive', NEEDRESTART_MODE='l')
    r = subprocess.run(['apt-get', 'update', '-qq'], env=env, capture_output=True, text=True)
    r = subprocess.run(['apt-get', '-y', '-qq', '-o', 'Dpkg::Options::=--force-confold', 'upgrade'], env=env, capture_output=True, text=True)
    print('3) Yangilanishlar:', "o'rnatildi" if r.returncode == 0 else "xato (apt-get upgrade qo'lda sinab ko'ring)")
    if os.path.exists('/var/run/reboot-required'):
        print("   Eslatma: yadro yangilandi, to'liq kuchga kirishi uchun serverni qayta yuklash kerak (reboot). Buni men aytganimda qiling.")

def main():
    if os.geteuid() != 0 and not TEST:
        sys.exit("Root bo'lib ishga tushiring.")
    if TEST:
        caddy(); return
    perms(); caddy(); upgrades()
    print("Tayyor. Saytlar ochilishini tekshiring: CRM va mijozlar ilovasi.")

main()
