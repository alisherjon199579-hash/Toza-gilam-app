#!/usr/bin/env python3
"""Ovoz tizimini tekshiradi (hech narsani o'zgartirmaydi, kalitni ko'rsatmaydi).
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
"""
import base64, io, json, math, os, struct, subprocess, urllib.error, urllib.request, wave

D = os.environ.get('GILAM_DIR', '/opt/gilam-crm')


def rd(n):
    try:
        return open(os.path.join(D, n), encoding='utf-8').read()
    except OSError:
        return None


print('1) Fayllar:')
print('   crm_voice.py:', 'bor' if rd('crm_voice.py') else "YO'Q (install-voice3 bajarilmagan)")
print('   server.py yo\'li:', 'bor' if 'crm_voice' in (rd('server.py') or '') else "YO'Q")
print('   index.html ovoz v3:', 'bor' if 'voice-v3' in (rd('index.html') or '') else "YO'Q (Ctrl+F5 qiling yoki o'rnatilmagan)")
print('   AI zakaz vositasi:', 'bor' if 'new_order' in (rd('crm_ai.py') or '') else "YO'Q")
env = {}
for l in (rd('ai.env') or '').split('\n'):
    if '=' in l:
        k, v = l.split('=', 1)
        env[k] = v.strip()
key = env.get('GEMINI_API_KEY')
print('2) Gemini kalit:', ('bor, uzunligi %d' % len(key)) if key else "YO'Q (python3 %s/set-gemini.py)" % D)
if not key:
    raise SystemExit
base = env.get('GEMINI_BASE', 'https://generativelanguage.googleapis.com')
model = env.get('GEMINI_MODEL', 'gemini-2.5-flash')
H = {'x-goog-api-key': key, 'content-type': 'application/json'}


def req(url, body=None):
    r = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, H)
    try:
        return 200, json.loads(urllib.request.urlopen(r, timeout=40).read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {'error': {'message': repr(e)}}


print('3) Gemini modellar ro\'yxati:')
c, r = req(base + '/v1beta/models?pageSize=200')
if c != 200:
    print('   XATO', c, (r.get('error') or {}).get('message', '')[:300])
    if c == 400 or c == 403:
        print("   Ehtimol: kalit noto'g'ri yoki server joylashgan mamlakatda Gemini yopiq.")
    raise SystemExit
names = [m['name'].split('/')[-1] for m in r.get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
fl = [n for n in names if 'flash' in n and 'image' not in n and 'tts' not in n and 'live' not in n]
print('   mavjud flash modellar:', ', '.join(fl[:12]) or 'topilmadi')
print('   hozirgi model:', model, '-> ', 'bor' if model in names else "YO'Q, boshqasini tanlash kerak")
buf = io.BytesIO()
w = wave.open(buf, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
w.writeframes(b''.join(struct.pack('<h', int(9000 * math.sin(2 * math.pi * 300 * i / 16000))) for i in range(16000)))
w.close()
print('4) Sinov so\'rovi (1 soniya ovoz) -', model + ':')
c, r = req('%s/v1beta/models/%s:generateContent' % (base, model),
           {'contents': [{'parts': [{'text': 'Transcribe the audio. If no speech return an empty string.'},
                                    {'inline_data': {'mime_type': 'audio/wav', 'data': base64.b64encode(buf.getvalue()).decode()}}]}]})
print('   HTTP', c, (r.get('error') or {}).get('message', 'OK')[:300])
if c == 429:
    print('   Kunlik/daqiqalik bepul chegara tugagan. Birozdan so\'ng urinib ko\'ring.')
if c == 404 and fl:
    pick = 'gemini-flash-latest' if 'gemini-flash-latest' in names else fl[0]
    print("   Model nomi eskirgan. Tuzatish buyrug'i:\n   echo GEMINI_MODEL=%s >> %s/ai.env && systemctl restart gilam-crm" % (pick, D))
print('5) CRM jurnalidagi oxirgi ovoz xatolari:')
try:
    out = subprocess.run(['journalctl', '-u', 'gilam-crm', '-n', '300', '--no-pager'], capture_output=True, text=True).stdout
    ls = [l[-160:] for l in out.split('\n') if 'crm_voice' in l or 'crm_ai' in l][-6:]
    print('\n'.join('   ' + l for l in ls) or "   yo'q")
except Exception:
    print('   jurnal o\'qilmadi')
