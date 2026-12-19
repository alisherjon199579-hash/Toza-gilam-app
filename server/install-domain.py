#!/usr/bin/env python3
"""Ilova serveriga o'z domeningizdan manzil qo'shadi (masalan api.toza-gilam.uz).
Ishlatish: python3 install-domain.py api.toza-gilam.uz
Avval DNS'da shu nom serverga (A yozuvi) yo'naltirilgan bo'lishi kerak.
Eski sslip.io manzil ham ishlashda davom etadi. Xato bo'lsa, Caddyfile avvalgi holatiga qaytariladi."""
import os, re, shutil, subprocess, sys, socket, time

CF = '/etc/caddy/Caddyfile'


def run(*a):
    return subprocess.run(a, capture_output=True, text=True)


def main():
    if len(sys.argv) < 2 or not re.match(r'^[a-z0-9.-]+\.[a-z]{2,}$', sys.argv[1]):
        sys.exit("Domen kiriting: python3 install-domain.py api.toza-gilam.uz")
    dom = sys.argv[1].lower()
    me = '162.250.122.181'
    try:
        ip = socket.gethostbyname(dom)
    except Exception:
        sys.exit("%s hali DNS'da topilmadi. Domen sozlamalarida A yozuvi: %s -> %s. 5-30 daqiqadan keyin qayta urinib ko'ring." % (dom, dom, me))
    if ip != me:
        sys.exit("%s hozir %s ga yo'naltirilgan, kerak bo'lgani %s. DNS'dagi A yozuvini to'g'rilang." % (dom, ip, me))
    t = open(CF).read()
    if re.search(r'^\s*%s\s*[{,]' % re.escape(dom), t, re.M):
        print('Bu domen Caddyfile\'da bor.')
    else:
        # CRM bloki: sslip.io sarlavhali va :8087 ga yo'naltirilgan blok (boshqa ilovalar, masalan kundalik, emas)
        allt = t
        sd = os.path.join(os.path.dirname(CF), 'sites')
        if os.path.isdir(sd):
            for fn in sorted(os.listdir(sd)):
                try:
                    allt += '\n' + open(os.path.join(sd, fn)).read()
                except Exception:
                    pass
        m = None
        for mm in re.finditer(r'^([^\s#][^{\n]*sslip\.io[^{\n]*)\{\n(.*?)\n\}', allt, re.S | re.M):
            if ':8087' in mm.group(2):
                m = mm
                break
        if not m:
            sys.exit("Caddyfile'dagi sslip.io bloki topilmadi. Faylni menga ko'rsating: cat %s" % CF)
        block = '\n\n%s {\n%s\n}\n' % (dom, m.group(2))
        shutil.copy(CF, CF + '.bak-' + time.strftime('%Y%m%d%H%M%S'))
        open(CF, 'w').write(t.rstrip('\n') + '\n' + block)
        v = run('caddy', 'validate', '--config', CF, '--adapter', 'caddyfile')
        if v.returncode != 0:
            baks = sorted(f for f in os.listdir(os.path.dirname(CF)) if f.startswith('Caddyfile.bak-'))
            shutil.copy(os.path.join(os.path.dirname(CF), baks[-1]), CF)
            sys.exit('Caddy sozlamasi xato, avvalgisi qaytarildi:\n' + (v.stderr or v.stdout)[-400:])
        r = run('systemctl', 'reload', 'caddy')
        if r.returncode != 0:
            sys.exit('Caddy qayta yuklanmadi: ' + r.stderr[-300:])
    print('Caddy sozlandi. Sertifikat olinishi 1 daqiqagacha davom etishi mumkin.')
    for i in range(12):
        time.sleep(5)
        c = run('curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', '--max-time', '8', 'https://%s/ilova-privacy' % dom)
        if c.stdout.strip() == '200':
            print('TAYYOR: https://%s ishlayapti.' % dom)
            return
    print("Hali javob yo'q. Bir necha daqiqadan keyin brauzerda https://%s/ilova-privacy ni oching." % dom)


main()
