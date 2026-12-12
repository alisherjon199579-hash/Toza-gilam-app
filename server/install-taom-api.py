#!/usr/bin/env python3
"""Taom rejasi sinxronlash serverini o'rnatadi. CRM va botlarga tegmaydi.
Ishga tushirish (serverda, root):
  curl -sL https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/COMMIT/server/install-taom-api.py | python3
Nima qiladi: /opt/taom-api ga serverni qo'yadi, taom-api xizmatini ishga tushiradi (127.0.0.1:8095),
nginx'da kassa-api yoniga /taom-api manzilini qo'shadi. Nginx xato bersa, eski sozlamani qaytaradi.
"""
import os, re, shutil, subprocess, sys, time, urllib.request, py_compile, glob

BASE = 'https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/60cf3a100d9157d9a7dc5819065a6744c3f3a86d/server/'
TEST = bool(os.environ.get('TAOM_TEST'))
APP = os.environ.get('TAOM_APP', '/opt/taom-api')
DATA = os.environ.get('TAOM_DATA_DIR', '/var/lib/taom-api')
NGINX = os.environ.get('TAOM_NGINX', '/etc/nginx')
PORT = os.environ.get('TAOM_PORT', '8095')
UNIT = os.environ.get('TAOM_UNIT', '/etc/systemd/system/taom-api.service')


def run(cmd, check=True):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode != 0:
        print('XATO:', cmd, '\n', r.stdout, r.stderr)
        sys.exit(1)
    return r


def fetch(name):
    local = os.environ.get('TAOM_SRC')
    if local:
        return open(os.path.join(local, name), 'rb').read()
    return urllib.request.urlopen(BASE + name, timeout=30).read()


def find_block(text, marker):
    """marker bor 'location' blokini (boshlanish, tugash) qaytaradi."""
    m = re.search(r'^[ \t]*location\s+[^\n{]*%s[^\n{]*\{' % re.escape(marker), text, re.M)
    if not m:
        return None
    depth, i = 0, m.start()
    j = text.index('{', m.start())
    for k in range(j, len(text)):
        if text[k] == '{':
            depth += 1
        elif text[k] == '}':
            depth -= 1
            if depth == 0:
                return m.start(), k + 1
    return None


def main():
    print('1/4 Server fayli...')
    os.makedirs(APP, exist_ok=True)
    os.makedirs(DATA, exist_ok=True)
    dst = os.path.join(APP, 'taom-api.py')
    code = fetch('taom-api.py')
    tmp = dst + '.new'
    open(tmp, 'wb').write(code)
    py_compile.compile(tmp, doraise=True)
    os.replace(tmp, dst)

    print('2/4 Xizmat (systemd)...')
    unit = ('[Unit]\nDescription=Taom rejasi sinxronlash\nAfter=network.target\n\n[Service]\n'
            'Environment=TAOM_PORT=%s\nEnvironment=TAOM_DATA=%s/state.json\n'
            'ExecStart=/usr/bin/python3 %s\nRestart=always\nRestartSec=3\n\n[Install]\nWantedBy=multi-user.target\n'
            % (PORT, DATA, dst))
    open(UNIT, 'w').write(unit)
    if not TEST:
        run('systemctl daemon-reload')
        run('systemctl enable taom-api >/dev/null 2>&1')
        run('systemctl restart taom-api')
        time.sleep(1.5)
        h = run('curl -s -m 5 http://127.0.0.1:%s/health' % PORT, check=False).stdout
        if '"ok"' not in h:
            print('XATO: xizmat javob bermadi. Ko\'rish: journalctl -u taom-api -n 30')
            sys.exit(1)

    print('3/4 Nginx...')
    files = [f for f in glob.glob(NGINX + '/**/*', recursive=True) if os.path.isfile(f)]
    done = False
    for f in files:
        try:
            t = open(f, encoding='utf-8').read()
        except Exception:
            continue
        if re.search(r'location\s+[^\n{]*/taom-api', t):
            print('   /taom-api allaqachon bor:', f)
            done = True
            break
    if not done:
        for f in files:
            try:
                t = open(f, encoding='utf-8').read()
            except Exception:
                continue
            b = find_block(t, '/kassa-api')
            if not b:
                continue
            blk = t[b[0]:b[1]]
            new = blk.replace('kassa-api', 'taom-api')
            new = re.sub(r'(proxy_pass\s+https?://[^:/\s;]+):\d+', r'\1:' + PORT, new)
            if 'proxy_pass' not in new:
                continue
            bak = f + '.taom-bak'
            shutil.copy2(f, bak)
            open(f, 'w', encoding='utf-8').write(t[:b[1]] + '\n\n' + new + t[b[1]:])
            if not TEST:
                r = run('nginx -t', check=False)
                if r.returncode != 0:
                    shutil.copy2(bak, f)
                    print('XATO: nginx sozlamasi mos kelmadi, eski holat qaytarildi.\n', r.stderr)
                    sys.exit(1)
                run('systemctl reload nginx')
            print('   qo\'shildi:', f)
            done = True
            break
    if not done:
        print('   kassa-api topilmadi. Nginx\'ga qo\'lda qo\'shing:\n'
              '   location /taom-api/ { proxy_pass http://127.0.0.1:%s/; }' % PORT)

    print('4/4 Tekshiruv...')
    if not TEST:
        r = run('curl -s -m 10 "https://toza-gilam.uz/taom-api/health"', check=False).stdout
        print('   https://toza-gilam.uz/taom-api/health ->', r.strip() or 'javob yo\'q')
        if '"ok"' not in r:
            print('   Ogohlantirish: tashqaridan hali ko\'rinmayapti (nginx sozlamasini tekshiring).')
            sys.exit(2)
    print('TAYYOR: taom-api ishlayapti.')


main()
