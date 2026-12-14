#!/usr/bin/env python3
"""CRM kodini (bazasiz, tokenlar yashirilgan) zip qilib, CRM botining o'zi orqali rahbarga yuboradi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Faqat *.py va index.html olinadi. Bot tokeni faqat shu yuborish uchun o'qiladi va hech qayerga yozilmaydi.
"""
import glob, io, json, os, re, sqlite3, subprocess, sys, urllib.request, uuid, zipfile

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')
DATA = os.environ.get('CRM_DATA', '/var/lib/gilam-crm')
TG = os.environ.get('TG_BASE', 'https://api.telegram.org')
OWNER = os.environ.get('OWNER_ID', '282155346')
TOKEN = re.compile(r'\b[0-9]{8,10}:[A-Za-z0-9_-]{30,}')


def mask(t):
    t = TOKEN.sub('TOKEN_YASHIRILDI', t)
    return re.sub(r'sk-ant-[A-Za-z0-9_-]+', 'KALIT_YASHIRILDI', t)


def read(p):
    try:
        return open(p, encoding='utf-8', errors='ignore').read()
    except OSError:
        return ''


def bot_tokens():
    """CRM xizmatining o'z sozlamalaridan bot tokenini qidiradi."""
    texts = []
    try:
        texts.append(subprocess.run(['systemctl', 'cat', 'gilam-crm'], capture_output=True, text=True).stdout)
    except OSError:
        pass
    for t in list(texts):
        texts += [read(p) for p in re.findall(r'^EnvironmentFile=-?(\S+)', t, re.M)]
    for base in (D, DATA):
        for p in glob.glob(base + '/*') + glob.glob(base + '/.env'):
            if os.path.isfile(p) and re.search(r'\.(env|json|txt|conf|ini|py)$|/\.env$|token', p):
                texts.append(read(p))
    db = os.path.join(DATA, 'crm.db')
    if os.path.exists(db):
        c = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            try:
                for row in c.execute('SELECT * FROM "%s"' % t):
                    texts += [v for v in row if isinstance(v, str) and ':' in v and TOKEN.search(v)]
            except sqlite3.Error:
                pass
        c.close()
    out = []
    for t in texts:
        out += [x for x in TOKEN.findall(t) if x not in out]
    return out


def send(token, data):
    b = uuid.uuid4().hex
    body = (('--%s\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n%s\r\n' % (b, OWNER)).encode()
            + ('--%s\r\nContent-Disposition: form-data; name="document"; filename="crm-kod.zip"\r\n'
               'Content-Type: application/zip\r\n\r\n' % b).encode() + data + ('\r\n--%s--\r\n' % b).encode())
    req = urllib.request.Request('%s/bot%s/sendDocument' % (TG, token), body,
                                 {'Content-Type': 'multipart/form-data; boundary=' + b})
    return json.loads(urllib.request.urlopen(req, timeout=60).read()).get('ok')


def main():
    files = sorted(glob.glob(D + '/*.py')) + [p for p in [D + '/index.html'] if os.path.exists(p)]
    if not files:
        sys.exit('CRM fayllari topilmadi: %s' % D)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.writestr('crm-kod/' + os.path.basename(p), mask(read(p)))
    for token in bot_tokens():
        try:
            if send(token, buf.getvalue()):
                print("Tayyor: crm-kod.zip Telegram'ga yuborildi (CRM botidan).")
                return
        except Exception:
            pass
    sys.exit("Yuborilmadi: bot tokeni topilmadi yoki botga hali /start bosmagansiz.")


main()
