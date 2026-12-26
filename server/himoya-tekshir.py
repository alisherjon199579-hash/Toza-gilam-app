#!/usr/bin/env python3
"""Server himoyasini FAQAT TEKSHIRADI (hech narsani o'zgartirmaydi, kalit qiymatlarini ko'rsatmaydi).
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -"""
import glob, os, re, subprocess, stat

def sh(c):
    try:
        return subprocess.run(c, shell=True, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return ''
def line(ok, t, hint=''):
    print(('  OK     ' if ok else '  DIQQAT ') + t + ('' if ok else ('   -> ' + hint if hint else '')))

print('== Portlar (tashqaridan ochiq)')
ports = sh("ss -tlnH | awk '{print $4}'")
pub = sorted({p.rsplit(':', 1)[1] for p in ports.split('\n') if p and not p.startswith(('127.', '[::1]', 'localhost'))})
print('  tashqariga ochiq portlar:', ', '.join(pub) or "yo'q")
for p in ('8087', '8088'):
    line(p not in pub, 'CRM porti %s faqat ichkarida (Caddy orqali)' % p, "tashqaridan to'g'ridan-to'g'ri ochiq!")
extra = [p for p in pub if p not in ('22', '80', '443')]
line(not extra, "Faqat 22/80/443 ochiq", 'qo\'shimcha: ' + ', '.join(extra))

print('== Firewall')
ufw = sh('ufw status 2>&1 | head -1')
line('active' in ufw and 'inactive' not in ufw, 'ufw firewall yoqilgan', 'yoqilmagan')

print('== SSH')
t = sh('sshd -T 2>/dev/null')
def v(k):
    m = re.search(r'^%s (\S+)' % k, t, re.M); return m.group(1) if m else '?'
line(v('passwordauthentication') == 'no', 'SSH parol bilan kirish o\'chiq (faqat kalit)', 'parol bilan kirish yoqilgan (kalit bilan kirishga o\'tish kerak)')
line(v('permitrootlogin') in ('no', 'prohibit-password', 'without-password'), 'root parol bilan kira olmaydi', 'permitrootlogin=' + v('permitrootlogin'))
line('sshd' in sh('fail2ban-client status 2>&1'), 'fail2ban sshd himoyasi faol', 'faol emas')

print('== Fayllar')
def mode(p):
    try: return stat.S_IMODE(os.stat(p).st_mode)
    except OSError: return None
for p in ('/opt/gilam-crm/ai.env', '/opt/fayz-crm/ai.env', '/opt/gilam-nazorat/holat.json'):
    m = mode(p)
    if m is not None: line(m & 0o077 == 0, '%s ruxsati %o' % (p, m), "boshqalar o'qiy oladi (600 bo'lishi kerak)")
for d in ('/var/lib/gilam-crm', '/var/lib/fayz-crm'):
    for p in glob.glob(d + '/crm.db*'):
        m = mode(p)
        if m is not None: line(m & 0o004 == 0, '%s ruxsati %o' % (p, m), "hamma o'qiy oladi")
bak = [p for p in glob.glob('/root/*zaxira*') + glob.glob('/var/backups/gilam*')]
line(all((mode(p) or 0) & 0o007 == 0 for p in bak), "zaxira nusxalar boshqalarga yopiq (%d ta)" % len(bak), "ba'zilari hamma uchun ochiq")

print('== Yangilanishlar')
line(os.path.exists('/usr/bin/unattended-upgrade') or 'unattended-upgrades' in sh('dpkg -l unattended-upgrades 2>/dev/null'), "xavfsizlik yangilanishlari avtomatik o'rnatiladi", "yoqilmagan")
n = sh("apt list --upgradable 2>/dev/null | grep -c upgradable")
line((n or '0') == '0', "o'rnatilmagan yangilanishlar: %s ta" % (n or '?'), "o'rnatish kerak")

print('== Caddy (sayt sarlavhalari)')
cf = open('/etc/caddy/Caddyfile').read() if os.path.exists('/etc/caddy/Caddyfile') else ''
for h in ('Strict-Transport-Security', 'X-Frame-Options', 'Content-Security-Policy'):
    line(h in cf, h + ' qo\'yilgan', "yo'q")
