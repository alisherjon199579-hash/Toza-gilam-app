#!/usr/bin/env python3
"""Server himoyasi va nazorati (serverda, root):
 1) fail2ban: SSH parolini taxmin qilganlarni avtomatik to'sadi (sizning hozirgi IP manzilingiz to'silmaydi).
 2) Nazoratchi: har 2 daqiqada Toza CRM (8087) va Fayz CRM (8088) javob berishini, diskni va xizmatlarni tekshiradi.
    Muammo bo'lsa CRM'ni o'zi qayta ishga tushirib ko'radi va Telegram'ga (rahbar botiga) xabar yozadi, tiklansa yana yozadi.
Ma'lumotlarga tegmaydi. Ishga tushirish:  curl -fsSL <raw manzil> | python3 -
Eslatma: butun server o'chib qolsa, o'zi xabar yubora olmaydi - buning uchun tashqi xizmat (masalan UptimeRobot) kerak.
"""
import os, subprocess, sys

TEST = bool(os.environ.get('GILAM_TEST'))
DIR = os.environ.get('NAZORAT_DIR', '/opt/gilam-nazorat')

WATCH = r'''#!/usr/bin/env python3
"""Toza Gilam nazoratchisi (har 2 daqiqada, systemd timer)."""
import json, os, shutil, sqlite3, subprocess, time, urllib.request

DIR = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(DIR, 'holat.json')
CHECKS = [  # nomi, port, systemd xizmati, baza papkasi
    ('Toza CRM', 8087, 'gilam-crm', '/var/lib/gilam-crm'),
    ('Fayz CRM', 8088, 'fayz-crm', '/var/lib/fayz-crm'),
]
TEST_URL = os.environ.get('NAZORAT_TEST_URL')


def http_ok(port):
    try:
        urllib.request.urlopen(TEST_URL or 'http://127.0.0.1:%d/api/me' % port, timeout=8)
        return True
    except urllib.error.HTTPError:
        return True          # 401/403 ham "javob beryapti" degani
    except Exception:
        return False


def tg(text):
    for _, _, _, data in CHECKS:
        db = os.path.join(data, 'crm.db')
        if not os.path.exists(db):
            continue
        try:
            c = sqlite3.connect('file:%s?mode=ro' % db, uri=True, timeout=5)
            tok = (c.execute("SELECT v FROM meta WHERE k='tg_token'").fetchone() or [''])[0]
            adm = json.loads((c.execute("SELECT v FROM meta WHERE k='tg_admins'").fetchone() or ['[]'])[0])
            c.close()
            if tok and adm:
                for a in adm[:3]:
                    req = urllib.request.Request('https://api.telegram.org/bot%s/sendMessage' % tok,
                                                 json.dumps({'chat_id': a, 'text': text}).encode(), {'content-type': 'application/json'})
                    urllib.request.urlopen(req, timeout=15)
                return True
        except Exception:
            continue
    return False


def main():
    try:
        st = json.load(open(STATE))
    except Exception:
        st = {}
    msgs = []
    for name, port, unit, data in CHECKS:
        if not os.path.isdir(data):
            continue                      # bu server'da bunday CRM yo'q
        ok = http_ok(port)
        s = st.get(name, {'fail': 0, 'down': False})
        if ok:
            if s.get('down'):
                msgs.append('✅ %s qayta ishlayapti.' % name)
            s = {'fail': 0, 'down': False}
        else:
            s['fail'] = s.get('fail', 0) + 1
            if s['fail'] == 2:            # ketma-ket 2 marta (4 daqiqa) javob bermasa
                subprocess.run(['systemctl', 'restart', unit], timeout=60)
                time.sleep(8)
                if http_ok(port):
                    msgs.append("⚠️ %s javob bermay qoldi, o'zim qayta ishga tushirdim, hozir ishlayapti." % name)
                    s = {'fail': 0, 'down': False}
                else:
                    msgs.append("🔴 %s ISHLAMAYAPTI (qayta ishga tushirish yordam bermadi). Serverga kirib tekshiring: journalctl -u %s -n 30" % (name, unit))
                    s['down'] = True
        st[name] = s
    du = shutil.disk_usage('/')
    pct = int(du.used * 100 / du.total)
    ds = st.get('disk', {})
    if pct >= 90 and not ds.get('warn'):
        msgs.append("⚠️ Server diski %d%% to'ldi. Joy ochish kerak." % pct)
        st['disk'] = {'warn': True}
    elif pct < 85:
        st['disk'] = {'warn': False}
    if msgs:
        tg('\n'.join(msgs))
    json.dump(st, open(STATE, 'w'))


main()
'''

def run(*a, **k):
    return subprocess.run(a, **k)

def main():
    if os.geteuid() != 0 and not TEST:
        sys.exit("Root bo'lib ishga tushiring.")
    os.makedirs(DIR, exist_ok=True)
    wp = os.path.join(DIR, 'nazorat.py')
    open(wp, 'w', encoding='utf-8').write(WATCH)
    os.chmod(wp, 0o755)
    import py_compile
    py_compile.compile(wp, doraise=True)
    if TEST:
        print('TEST: nazoratchi yozildi.'); return
    # --- systemd timer
    open('/etc/systemd/system/gilam-nazorat.service', 'w').write(
        "[Unit]\nDescription=Toza Gilam nazoratchisi\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 %s\n" % wp)
    open('/etc/systemd/system/gilam-nazorat.timer', 'w').write(
        "[Unit]\nDescription=Toza Gilam nazoratchisi (har 2 daqiqa)\n\n[Timer]\nOnBootSec=2min\nOnUnitActiveSec=2min\n\n[Install]\nWantedBy=timers.target\n")
    run('systemctl', 'daemon-reload'); run('systemctl', 'enable', '--now', 'gilam-nazorat.timer')
    r = run('systemctl', 'start', 'gilam-nazorat.service')
    print('Nazoratchi:', 'ishga tushdi' if r.returncode == 0 else "XATO (journalctl -u gilam-nazorat)")
    # --- fail2ban
    r = run('apt-get', 'install', '-y', 'fail2ban', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        print("fail2ban o'rnatilmadi (apt xatosi). Nazoratchi baribir ishlaydi."); return
    ip = (os.environ.get('SSH_CLIENT') or '').split(' ')[0]
    ign = '127.0.0.1/8 ::1' + (' ' + ip if ip else '')
    os.makedirs('/etc/fail2ban/jail.d', exist_ok=True)
    open('/etc/fail2ban/jail.d/toza.local', 'w').write(
        "[DEFAULT]\nignoreip = %s\n\n[sshd]\nenabled = true\nbackend = systemd\nmaxretry = 5\nfindtime = 10m\nbantime = 1h\n" % ign)
    run('systemctl', 'enable', 'fail2ban', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run('systemctl', 'restart', 'fail2ban')
    import time; time.sleep(3)
    r = run('fail2ban-client', 'status', 'sshd', capture_output=True, text=True)
    print('fail2ban:', 'faol (sshd himoyasi yoqildi)' if r.returncode == 0 else "yoqilmadi, tekshiring: systemctl status fail2ban")
    print("Tayyor. Telegram'ga sinov xabari kelmaydi: faqat muammo bo'lsa yoki tiklansa yozadi.")

main()
