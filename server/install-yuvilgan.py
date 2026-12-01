#!/usr/bin/env python3
"""Toza Gilam: oylik hisobotga (Excel "Xulosa" varag'i) "Yuvilgan buyumlar" bo'limini qo'shadi.

Nima qo'shadi ("Chiqim turlari"dan keyin, Xulosa varag'ining pastiga):
  Yuvilgan buyumlar
  Gilam: 370,25 m2 x 12 000          | summa
  Adyol: 5 ta x 60 000               | summa
  Ko'rpa: ...                        | summa
  Ko'rpacha: 12 ta (hamma o'lchamlar bitta qatorda; narxlari alohida qatorda) | summa
  Jami                               | summa

Boshqa hech narsa o'zgarmaydi: mavjud qatorlar, boshqa varaqlar va Telegram matni shu holicha qoladi.
Qo'shilgan kod xato bersa, hisobot avvalgidek chiqaveradi.

Ishga tushirish (serverda, root):  python3 install-yuvilgan.py
Avval bot.py'ning zaxira nusxasini oladi. Yangi versiya ishga tushmasa, eski faylni qaytaradi.
"""
import glob, os, re, shutil, subprocess, sys, time, urllib.request

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))
MARK = '# yuvilgan-buyumlar-v1'

BLOCK = r'''# yuvilgan-buyumlar-v1
try:
    _g = {}
    for _o in ordp:
        for _i in (_o.get('items') or []):
            _n = str(_i.get('name') or '').strip()
            _k = _n.lower().replace('’', "'").replace('ʻ', "'").replace('`', "'")
            if _k.startswith("ko'rpacha"):
                _n = "Ko'rpacha"
            elif _k == "ko'rpa":
                _n = "Ko'rpa"
            _q = float(_i.get('qty') or 0)
            _s = float(_i.get('sum') or 0)
            _x = _g.setdefault(_n, {'q': 0.0, 's': 0.0, 'p': set(), 'm': False})
            _x['q'] += _q
            _x['s'] += _s
            if _q > 0:
                _x['p'].add(int(round(_s / _q)))
            if _i.get('unit') == 'm2':
                _x['m'] = True
    if _g:
        _f = lambda v: '{:,}'.format(int(round(v))).replace(',', ' ')
        _fq = lambda v: ('%d' % round(v)) if abs(v - round(v)) < 0.005 else ('%.2f' % v).replace('.', ',')
        _ord = {'Gilam': 0, 'Adyol': 1, "Ko'rpa": 2, "Ko'rpacha": 3, 'Yostiq': 4}
        _rows = [[], ['*Yuvilgan buyumlar', '']]
        _tot = 0.0
        for _n, _x in sorted(_g.items(), key=lambda kv: (_ord.get(kv[0], 9), kv[0])):
            _p = sorted(_x['p'])
            if len(_p) > 3:
                _ps = _f(_p[0]) + ' - ' + _f(_p[-1])
            else:
                _ps = ' / '.join(_f(v) for v in _p)
            _u = 'm²' if _x['m'] else 'ta'
            _lab = '%s: %s %s' % (_n, _fq(_x['q']), _u)
            if len(_p) == 1:
                _lab += ' × ' + _ps
            _rows.append([_lab, int(round(_x['s']))])
            if len(_p) > 1:
                _rows.append(['    narxi: ' + _ps, ''])
            _tot += _x['s']
        _rows.append(['*Jami', int(round(_tot))])
        s1 += _rows
except Exception:
    pass
'''

ANCHOR = re.compile(r"^([ \t]*)s2 = \[\['№', 'Sana', 'Mijoz', 'Telefon', 'Holat', 'Buyumlar',", re.M)
CHECK = "s1 += [[], ['*Chiqim turlari', '']]"


def services():
    """gilam-crm va bot.py'ni ishga tushiradigan boshqa servislar."""
    names = ['gilam-crm']
    for f in glob.glob('/etc/systemd/system/*.service'):
        try:
            t = open(f, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        if os.path.join(D, 'bot.py') in t:
            n = os.path.basename(f)[:-8]
            if n not in names:
                names.append(n)
    return names


def main():
    bp = os.path.join(D, 'bot.py')
    old = open(bp, encoding='utf-8').read()
    if MARK in old:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    ms = list(ANCHOR.finditer(old))
    if len(ms) != 1 or old.count(CHECK) != 1:
        sys.exit("Mos kelmadi (topilgan: %d ta) - hech narsa o'zgarmadi." % len(ms))
    ind = ms[0].group(1)
    block = ''.join((ind + ln if ln.strip() else ln) for ln in BLOCK.splitlines(True))
    new = old[:ms[0].start()] + block + old[ms[0].start():]
    compile(new, 'bot.py', 'exec')

    stamp = time.strftime('%m%d-%H%M%S')
    shutil.copy2(bp, bp + '.bak-' + stamp)
    open(bp, 'w', encoding='utf-8').write(new)
    if TEST:
        print('TEST: fayl yozildi.')
        return

    def healthy():
        for s in services():
            subprocess.run(['systemctl', 'restart', s])
        for _ in range(12):
            time.sleep(1)
            try:
                if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200:
                    return True
            except Exception:
                pass
        return False

    if healthy():
        print("Tayyor: oylik hisobotda (Xulosa) 'Yuvilgan buyumlar' bo'limi paydo bo'ladi. Hisobotni qaytadan oling.")
    else:
        shutil.copy2(bp + '.bak-' + stamp, bp)
        healthy()
        print("Xato: yangi versiya ishga tushmadi, eski fayl qaytarildi.")


main()
