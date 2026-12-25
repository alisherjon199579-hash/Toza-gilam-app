#!/usr/bin/env python3
"""CRM ovoz 3c: Gemini modeli avtomatik tanlanadi (404/limit bo'lsa keyingisini sinaydi, ishlagani eslab qolinadi),
xato matni aniq ko'rsatiladi, panelda qaysi yo'l ishlayotgani ([server] / [brauzer]) ko'rinadi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
"""
import os, shutil, subprocess, sys, time, urllib.request

D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))
VP = os.path.join(D, 'crm_voice.py')
IP = os.path.join(D, 'index.html')

NEW_CALL = r'''MODELS = ['gemini-flash-lite-latest', 'gemini-flash-latest', 'gemini-2.5-flash-lite', 'gemini-2.0-flash']
GOOD = {}
LAST = {}


def call(key, e, parts, as_json):
    base = e.get('GEMINI_BASE', 'https://generativelanguage.googleapis.com')
    body = {'contents': [{'parts': parts}], 'generationConfig': {'temperature': 0}}
    if as_json:
        body['generationConfig']['responseMimeType'] = 'application/json'
    data = json.dumps(body).encode()
    first = GOOD.get('m') or e.get('GEMINI_MODEL')
    order = ([first] if first else []) + [m for m in MODELS if m != first]
    err = None
    for model in order:
        req = urllib.request.Request('%s/v1beta/models/%s:generateContent' % (base, model), data,
                                     {'x-goog-api-key': key, 'content-type': 'application/json'})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=25).read())
            GOOD['m'] = model
            return ''.join(p.get('text', '') for p in r['candidates'][0]['content']['parts']).strip()
        except urllib.error.HTTPError as x:
            try:
                msg = x.read().decode('utf-8', 'replace')[:300]
            except Exception:
                msg = ''
            print('crm_voice', model, 'http', x.code, msg.replace('\n', ' '), flush=True)
            LAST['e'] = '%s %s' % (model, x.code)
            err = x
            if x.code in (400, 401, 403):
                raise
        except Exception as x:
            print('crm_voice', model, 'xato', repr(x), flush=True)
            LAST['e'] = '%s %s' % (model, type(x).__name__)
            err = x
    raise err


'''

def main():
    t = open(VP, encoding='utf-8').read()
    h = open(IP, encoding='utf-8', newline='').read()
    if 'GOOD = {}' in t and 'voice-v3c' in h:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    a = t.find('def call(key, e, parts, as_json):'); b = t.find('def handle(h):')
    if a < 0 or b < 0 or 'GOOD = {}' in t:
        sys.exit("Mos kelmadi (avval install-voice3 bajarilsin) - hech narsa o'zgarmadi.")
    t2 = t[:a] + NEW_CALL + t[b:]
    t2 = t2.replace("return h.send(200, {'error': 'stt', 'code': x.code})", "return h.send(200, {'error': 'stt', 'code': x.code, 'model': GOOD.get('m') or LAST.get('e', '')})")
    t2 = t2.replace("        return h.send(200, {'error': 'stt'})\n    if mode == 'order':", "        return h.send(200, {'error': 'stt', 'model': LAST.get('e', '')})\n    if mode == 'order':")
    E = [
        ("barShow('\\uD83C\\uDFA4 Eshitaman… gapiring');\n    mr.ondataavailable", "/*voice-v3c*/barShow('\\uD83C\\uDFA4 Eshitaman [server]… gapiring');\n    mr.ondataavailable"),
        ("rec=r;cur=btn;btn.classList.add('vm-on');barShow('\\uD83C\\uDFA4 Eshitaman… gapiring');", "rec=r;cur=btn;btn.classList.add('vm-on');barShow('\\uD83C\\uDFA4 Eshitaman [brauzer]… gapiring');"),
        ("barShow('Taniy olmadim ('+d.error+(d.code?' '+d.code:'')+'). Qayta urinib koʻring.',5000)", "barShow('Taniy olmadim [server] ('+d.error+(d.code?' '+d.code:'')+(d.model?' '+d.model:'')+')',9000)"),
        (".catch(function(){barShow('Ovozni qayta ishlab boʻlmadi. Qayta urinib koʻring.',4000)})", ".catch(function(er){barShow('Ovoz xatosi [server]: '+((er&&er.message)||er),9000)})"),
    ]
    for x, y in E:
        if h.count(x) != 1:
            sys.exit("Mos kelmadi (index.html) - hech narsa o'zgarmadi: " + x[:40])
        h = h.replace(x, y)
    st = time.strftime('%Y%m%d%H%M%S')
    shutil.copy2(VP, VP + '.bak-v3c-' + st); shutil.copy2(IP, IP + '.bak-v3c-' + st)
    open(VP, 'w', encoding='utf-8').write(t2)
    open(IP, 'w', encoding='utf-8', newline='').write(h)
    if TEST:
        print('TEST: yozildi.'); return
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    ok = False
    for _ in range(12):
        time.sleep(1)
        try:
            if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200:
                ok = True; break
        except Exception:
            pass
    if ok:
        print("Tayyor. Telefonda sahifani to'liq yangilang (keshni tozalang yoki inkognito oching), 🎤 ni bosing.\nPanelda [server] yozuvi chiqsa - Gemini yo'li ishlayapti.")
    else:
        shutil.copy2(VP + '.bak-v3c-' + st, VP); shutil.copy2(IP + '.bak-v3c-' + st, IP)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        print("Xato: ishga tushmadi, eski fayllar qaytarildi.")

main()
