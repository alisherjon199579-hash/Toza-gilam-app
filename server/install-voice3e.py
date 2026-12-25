#!/usr/bin/env python3
"""CRM ovoz 3e: tezlashtirish. Gemini "o'ylashi" o'chiriladi (thinking=0), tez model (flash-lite) birinchi sinaladi,
gapirib bo'lgandan keyin kutish 1.5 s -> 0.8 s, so'rov vaqti jurnalga yoziladi. Faqat crm_voice.py va index.html o'zgaradi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, sys, time

D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
VP = os.path.join(D, 'crm_voice.py'); IP = os.path.join(D, 'index.html')

NEW = r'''MODELS = ['gemini-flash-lite-latest', 'gemini-2.5-flash-lite', 'gemini-flash-latest', 'gemini-2.5-flash']
GOOD = {}
LAST = {}


def call(key, e, parts, as_json):
    t0 = time.time()
    base = e.get('GEMINI_BASE', 'https://generativelanguage.googleapis.com')
    first = GOOD.get('m')
    env_m = e.get('GEMINI_MODEL')
    order = ([first] if first else []) + [m for m in MODELS if m != first] + ([env_m] if env_m and env_m not in MODELS and env_m != first else [])
    err = None
    for model in order:
        for think in (True, False):
            body = {'contents': [{'parts': parts}], 'generationConfig': {'temperature': 0}}
            if think:
                body['generationConfig']['thinkingConfig'] = {'thinkingBudget': 0}
            if as_json:
                body['generationConfig']['responseMimeType'] = 'application/json'
            req = urllib.request.Request('%s/v1beta/models/%s:generateContent' % (base, model), json.dumps(body).encode(),
                                         {'x-goog-api-key': key, 'content-type': 'application/json'})
            try:
                r = json.loads(urllib.request.urlopen(req, timeout=20).read())
                GOOD['m'] = model
                print('crm_voice', model, 'ok %.1fs' % (time.time() - t0), flush=True)
                return ''.join(p.get('text', '') for p in r['candidates'][0]['content']['parts']).strip()
            except urllib.error.HTTPError as x:
                try:
                    msg = x.read().decode('utf-8', 'replace')[:300]
                except Exception:
                    msg = ''
                print('crm_voice', model, 'think' if think else 'plain', 'http', x.code, msg.replace('\n', ' '), flush=True)
                LAST['e'] = '%s %s' % (model, x.code)
                err = x
                if x.code == 400 and think:
                    continue          # bu model thinking sozlamasini qabul qilmadi: shu modelni sozlamasiz sinaymiz
                if x.code in (401, 403):
                    raise
                break
            except Exception as x:
                print('crm_voice', model, 'xato', repr(x), flush=True)
                LAST['e'] = '%s %s' % (model, type(x).__name__)
                err = x
                break
    raise err


'''

def main():
    t = open(VP, encoding='utf-8').read(); h = open(IP, encoding='utf-8', newline='').read()
    if 'thinkingBudget' in t:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    a = t.find('MODELS = ['); b = t.find('def handle(h):')
    if a < 0 or b < a or 'GOOD = {}' not in t:
        sys.exit("Mos kelmadi (avval install-voice3c bajarilsin) - hech narsa o'zgarmadi.")
    t2 = t[:a] + NEW + t[b:]
    if 'import base64, datetime, json, urllib.error, urllib.request' in t2:
        t2 = t2.replace('import base64, datetime, json, urllib.error, urllib.request', 'import base64, datetime, json, time, urllib.error, urllib.request', 1)
    elif ' time' not in t2.split('\n', 3)[1]:
        t2 = t2.replace('import crm_ai', 'import time\nimport crm_ai', 1)
    x = "if((spoke&&quiet>=1500)||el>25000||(!spoke&&el>9000))finish()"
    if h.count(x) != 1:
        sys.exit("Mos kelmadi (index.html: avval install-voice3d bajarilsin) - hech narsa o'zgarmadi.")
    h2 = h.replace(x, "if((spoke&&quiet>=800)||el>25000||(!spoke&&el>9000))finish()")
    st = time.strftime('%Y%m%d%H%M%S')
    shutil.copy2(VP, VP + '.bak-v3e-' + st); shutil.copy2(IP, IP + '.bak-v3e-' + st)
    open(VP, 'w', encoding='utf-8').write(t2); open(IP, 'w', encoding='utf-8', newline='').write(h2)
    print("Tayyor. Xizmatni qayta ishga tushirish shart emas, lekin telefonda ilovani yopib qayta oching va 🎤 ni sinang.")

main()
