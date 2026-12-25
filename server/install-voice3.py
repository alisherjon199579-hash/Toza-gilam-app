#!/usr/bin/env python3
"""CRM: ovozni server orqali taniydigan qilish (Gemini) + AI orqali ovozdan zakaz qo'shish.

Muammo: brauzerning ichki ovoz tanishi ba'zi telefonlarda «Ovoz tanilmadi» deydi.
Yechim: mikrofon yozadi -> server Google Gemini bilan taniydi (o'zbek, rus) -> matn yoziladi.
  - Har bir 🎤 (qidiruv, AI, zakaz maydonlari) shu yo'l bilan ishlaydi. Gapirib bo'lsangiz o'zi to'xtaydi.
  - «Hammasini ovoz bilan aytish»: «Akmal, 90 841 89 00, Tavariyon, ertaga olib keling» desangiz ism,
    telefon, manzil, izoh o'zi ajratilib to'ldiriladi (kalit so'zsiz ham).
  - AI yordamchi: «Akmal, 90 841 89 00, Tavariyon, gilam olib kelish kerak. Zakaz qo'sh» desangiz
    AI zakazni o'zi qo'shadi («Olinishi kerak» zakaz) va «Bekor qilish» tugmasi chiqaradi.
Kalit bo'lmasa, eski usul (brauzer ovozi) ishlayveradi.

Ishga tushirish (serverda, root):
  1) curl -fsSL <raw manzil> | python3 -        (kod o'rnatiladi, server qayta ishga tushadi)
  2) python3 /opt/gilam-crm/set-gemini.py        (Gemini kalitini yashirin so'raydi va saqlaydi)
Kalit olish: aistudio.google.com -> Get API key (bepul).
Zaxira: *.bak-v3. Ishga tushmasa, eski fayllarni qaytaradi.
"""
import os, py_compile, re, shutil, subprocess, sys, time, urllib.request

D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))

VOICE_PY = r'''"""CRM: ovozni matnga aylantirish (Gemini). Kalit ai.env ichida GEMINI_API_KEY."""
import base64, datetime, json, urllib.error, urllib.request
import crm_ai

USED = {}
TZ = datetime.timezone(datetime.timedelta(hours=5))
ASK = {
    'text': ("Transcribe this short audio exactly as spoken. The speaker uses Uzbek (write it in Latin script) "
             "and sometimes Russian (Cyrillic). Write all numbers and phone numbers as digits, grouped naturally "
             "(for example 90 841 89 00). Return only the transcript, no comments. If there is no speech return an empty string."),
    'phone': ("The audio contains a phone number spoken in Uzbek or Russian. Return only the digits of the number, "
              "nothing else. If there is no number return an empty string."),
    'order': ("The audio is a staff member dictating a carpet-washing pickup order, in Uzbek or Russian. "
              "Return JSON with keys: transcript (what was said, Uzbek in Latin script, numbers as digits), "
              "name (customer name or empty), phone (digits only, local 9 digits without country code, or empty), "
              "address (village / street / landmark as spoken, or empty), note (other remarks such as time or wishes, or empty). "
              "Never invent values; use an empty string for anything not said."),
}


def call(key, e, parts, as_json):
    base = e.get('GEMINI_BASE', 'https://generativelanguage.googleapis.com')
    model = e.get('GEMINI_MODEL', 'gemini-2.5-flash')
    body = {'contents': [{'parts': parts}], 'generationConfig': {'temperature': 0}}
    if as_json:
        body['generationConfig']['responseMimeType'] = 'application/json'
    req = urllib.request.Request('%s/v1beta/models/%s:generateContent' % (base, model), json.dumps(body).encode(),
                                 {'x-goog-api-key': key, 'content-type': 'application/json'})
    r = json.loads(urllib.request.urlopen(req, timeout=45).read())
    return ''.join(p.get('text', '') for p in r['candidates'][0]['content']['parts']).strip()


def handle(h):
    try:
        n = int(h.headers.get('Content-Length') or 0)
    except ValueError:
        n = 0
    if n <= 0 or n > 3500000:
        h.close_connection = True
        return h.send(400, {'error': "So'rov noto'g'ri."})
    raw = h.rfile.read(n)
    me, s = h.auth()
    if not me:
        return h.send(401, {'error': 'Tizimga kiring.'})
    try:
        d = json.loads(raw.decode('utf-8'))
    except Exception:
        return h.send(400, {'error': "So'rov noto'g'ri."})
    e = crm_ai.env()
    key = e.get('GEMINI_API_KEY')
    if d.get('ping'):
        return h.send(200, {'on': bool(key)})
    if not key:
        return h.send(200, {'error': 'off'})
    day = datetime.datetime.now(TZ).strftime('%Y-%m-%d')
    USED[day] = USED.get(day, 0) + 1
    if USED[day] > 600:
        return h.send(200, {'error': 'limit'})
    mode = d.get('mode') if d.get('mode') in ASK else 'text'
    audio = str(d.get('audio') or '')
    if len(audio) < 200:
        return h.send(200, {'text': ''})
    try:
        base64.b64decode(audio[:64] + '=' * (-len(audio[:64]) % 4))
        out = call(key, e, [{'text': ASK[mode]}, {'inline_data': {'mime_type': 'audio/wav', 'data': audio}}], mode == 'order')
    except urllib.error.HTTPError as x:
        print('crm_voice http', x.code, flush=True)
        return h.send(200, {'error': 'stt', 'code': x.code})
    except Exception as x:
        print('crm_voice xato', repr(x), flush=True)
        return h.send(200, {'error': 'stt'})
    if mode == 'order':
        try:
            o = json.loads(out)
            if isinstance(o, list) and o:
                o = o[0]
        except Exception:
            return h.send(200, {'text': out, 'order': {}})
        o = {k: str(o.get(k) or '').strip()[:300] for k in ('transcript', 'name', 'phone', 'address', 'note')}
        return h.send(200, {'text': o['transcript'], 'order': o})
    return h.send(200, {'text': out})
'''

SET_PY = r'''#!/usr/bin/env python3
"""Gemini API kalitini ai.env ichiga saqlaydi (kalit ekranda ko'rinmaydi)."""
import getpass, os, re, subprocess
D = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(D, 'ai.env')
k = getpass.getpass("Gemini API kalit (aistudio.google.com, yozganingiz ko'rinmaydi): ").strip()
if not re.fullmatch(r'[A-Za-z0-9_\-]{20,80}', k):
    raise SystemExit("Kalit noto'g'ri ko'rinadi. Hech narsa saqlanmadi.")
lines = []
try:
    lines = [l for l in open(p, encoding='utf-8').read().split('\n') if l and not l.startswith('GEMINI_API_KEY=')]
except OSError:
    pass
lines.append('GEMINI_API_KEY=' + k)
open(p, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
try:
    db = '/var/lib/gilam-crm/crm.db'
    st = os.stat(db if os.path.exists(db) else D)
    os.chmod(p, 0o600)
    os.chown(p, st.st_uid, st.st_gid)
except Exception:
    pass
print("Saqlandi. Hech narsani qayta ishga tushirish shart emas: CRM'da sahifani yangilang va 🎤 ni bosing.")
'''

NEW_ORDER_PY = r'''

def new_order(inp, acts):
    """Zakaz shaklini tayyorlaydi; zakazni CRM sahifasi o'zi saqlaydi."""
    if acts is None:
        return "Zakaz qo'shib bo'lmadi."
    if acts:
        return "Zakaz allaqachon yuborilgan. Qayta yubormang."
    ph = re.sub(r'\D', '', str(inp.get('phone') or ''))
    if len(ph) >= 12 and ph.startswith('998'):
        ph = ph[3:]
    if len(ph) != 9:
        return "Telefon raqami 9 xonali bo'lishi kerak. Foydalanuvchidan raqamni so'ra."
    a = {'type': 'new_order', 'phone': ph, 'name': str(inp.get('name') or 'Mijoz').strip()[:80] or 'Mijoz',
         'address': str(inp.get('address') or '').strip()[:200], 'note': str(inp.get('note') or '').strip()[:300]}
    acts.append(a)
    return "Zakaz shakli CRM sahifasiga yuborildi va saqlanadi. Foydalanuvchiga qisqa ayt: ism, telefon, manzil bilan zakaz qo'shilmoqda."


TOOLS.append({'name': 'new_order',
              'description': "«Olinishi kerak» (dostavchi borib oladi) yangi zakaz qo'shadi. Faqat foydalanuvchi zakaz qo'shishni so'raganda va telefon raqami aytilgan bo'lsa chaqir. Aytilmagan narsani to'qima.",
              'input_schema': {'type': 'object', 'properties': {
                  'name': {'type': 'string', 'description': 'Mijoz ismi (aytilmasa Mijoz)'},
                  'phone': {'type': 'string', 'description': '9 xonali telefon, raqamlar bilan'},
                  'address': {'type': 'string', 'description': 'Manzil yoki qishloq nomi'},
                  'note': {'type': 'string', 'description': 'Izoh (vaqt, istak)'}}, 'required': ['phone']}})
'''

AI_EDITS = [
    ("\n\ndef ask(history):", NEW_ORDER_PY + "\n\ndef ask(history, acts=None):"),
    ("Sen ma'lumotni o'zgartira olmaysan. ",
     "Ma'lumotni o'zgartira olmaysan, faqat new_order vositasi bilan zakaz qo'sha olasan: foydalanuvchi zakaz qo'shishni "
     "(masalan «zakaz qo'sh», «yozib qo'y») aytsa va telefon raqami bor bo'lsa, uni bir marta chaqir, so'ramasdan. "
     "Telefon yo'q bo'lsa faqat raqamni so'ra. "),
    ("out = schema(db) if b['name'] == 'schema' else sql(db, (b.get('input') or {}).get('query'))",
     "out = new_order(b.get('input') or {}, acts) if b['name'] == 'new_order' else (schema(db) if b['name'] == 'schema' else sql(db, (b.get('input') or {}).get('query')))"),
    ("answer = ask(json.loads(body.decode('utf-8')).get('messages') or [])",
     "acts = []\n        answer = ask(json.loads(body.decode('utf-8')).get('messages') or [], acts)"),
    ("    return h.send(200, {'text': answer})", "    return h.send(200, {'text': answer, 'acts': locals().get('acts') or []})"),
]

ROUTE_OLD = "    if h.path.split('?')[0] == '/api/app/ai':  # crm-ai-v1\n"
ROUTE_NEW = ("    if h.path.split('?')[0] == '/api/app/voice':  # crm-voice-v3\n        import crm_voice\n        return crm_voice.handle(h)\n" + ROUTE_OLD)

HOOK_OLD = "w.textContent=d.text;hist.push({role:'assistant',text:d.text})"
HOOK_NEW = "w.textContent=d.text;hist.push({role:'assistant',text:d.text});if(d.acts&&d.acts.length&&window.__aiActs)window.__aiActs(d.acts,w)"

CLIENT = r'''<style id="voice-css">
.vmw{position:relative;display:block;width:100%}
.vmw>input{padding-right:50px!important;width:100%;box-sizing:border-box}
.vm{width:38px;height:38px;min-height:0;padding:0;border-radius:50%;border:1px solid var(--line,#d5dfe2);background:var(--surface,#fff);color:var(--ink,#10252b);font-size:18px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:none}
.vmw>.vm{position:absolute;right:5px;top:50%;transform:translateY(-50%)}
#crmai-foot .vm{width:46px;height:46px;padding:0;border:1px solid var(--line,#d5dfe2);background:var(--surface,#fff);color:var(--ink,#10252b);border-radius:50%}
.vm.vm-on{background:#e5484d!important;color:#fff!important;border-color:#e5484d!important;animation:vmp 1s infinite}
@keyframes vmp{0%,100%{box-shadow:0 0 0 0 rgba(229,72,77,.5)}50%{box-shadow:0 0 0 8px rgba(229,72,77,0)}}
.vm-all{width:100%;margin:2px 0 4px}
.vm-all.vm-on{background:#e5484d!important;color:#fff!important}
#vm-bar{position:fixed;left:50%;transform:translateX(-50%);top:calc(env(safe-area-inset-top,0px) + 62px);z-index:99999;max-width:92vw;background:#10252b;color:#fff;padding:9px 16px;border-radius:999px;font-weight:600;font-size:14px;box-shadow:0 4px 16px rgba(0,0,0,.3);display:none;text-align:center}
.vm-undo{margin-top:8px;display:inline-block;border:1px solid #e5484d;color:#e5484d;background:transparent;border-radius:12px;padding:6px 12px;font-weight:700}
</style>
<script id="voice-js">
/*voice-v3*/
(function(){
var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
var canRec=!!(navigator.mediaDevices&&navigator.mediaDevices.getUserMedia&&window.MediaRecorder);
if(!SR&&!canRec)return;
var rec=null,cur=null,lang='uz-UZ',retried=false,srv=null;
try{lang=localStorage.getItem('vm_lang')||'uz-UZ'}catch(e){}
var bar=null,barT=null;
function barShow(m,ms){if(!bar){bar=document.createElement('div');bar.id='vm-bar';document.body.appendChild(bar)}bar.textContent=m;bar.style.display='block';clearTimeout(barT);if(ms)barT=setTimeout(function(){bar.style.display='none'},ms)}
function barHide(){clearTimeout(barT);if(bar)bar.style.display='none'}
function say(m){try{toast(m)}catch(e){}}
function done(){if(cur){cur.classList.remove('vm-on');cur=null}rec=null}
function swap(){lang=(lang==='uz-UZ')?'ru-RU':'uz-UZ';try{localStorage.setItem('vm_lang',lang)}catch(e){}}
function put(url,body){return fetch(url,{method:'PUT',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).then(function(r){return r.json()})}
function ping(){if(srv!==null)return Promise.resolve(srv);return put('/api/app/voice',{ping:1}).then(function(d){srv=!!d.on;return srv}).catch(function(){srv=false;return false})}
/* --- server (Gemini) yo'li: yozib olish -> WAV -> server --- */
function wavFrom(buf){
  var sr=16000,len=Math.max(1,Math.round(buf.duration*sr)),oc=new OfflineAudioContext(1,len,sr),s=oc.createBufferSource();s.buffer=buf;s.connect(oc.destination);s.start();
  return oc.startRendering().then(function(r){var d=r.getChannelData(0),b=new ArrayBuffer(44+d.length*2),v=new DataView(b);
    function w(o,t){for(var i=0;i<t.length;i++)v.setUint8(o+i,t.charCodeAt(i))}
    w(0,'RIFF');v.setUint32(4,36+d.length*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,sr,true);v.setUint32(28,sr*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,d.length*2,true);
    for(var i=0;i<d.length;i++){var x=Math.max(-1,Math.min(1,d[i]));v.setInt16(44+i*2,x<0?x*0x8000:x*0x7FFF,true)}
    var u=new Uint8Array(b),bin='',CH=0x8000;for(var j=0;j<u.length;j+=CH)bin+=String.fromCharCode.apply(null,u.subarray(j,j+CH));return btoa(bin)})}
function recordServer(btn,onText,mode){
  navigator.mediaDevices.getUserMedia({audio:true}).then(function(stream){
    var mr=new MediaRecorder(stream),chunks=[],stopped=false,AC=window.AudioContext||window.webkitAudioContext,ac=new AC(),an=ac.createAnalyser(),src=ac.createMediaStreamSource(stream);
    an.fftSize=1024;src.connect(an);var data=new Uint8Array(an.fftSize),spoke=false,quiet=0,t0=Date.now(),iv=null;
    rec={stop:function(){if(!stopped){stopped=true;try{mr.stop()}catch(e){}}}};cur=btn;btn.classList.add('vm-on');
    barShow('\uD83C\uDFA4 Eshitaman… gapiring');
    mr.ondataavailable=function(e){if(e.data&&e.data.size)chunks.push(e.data)};
    mr.onstop=function(){clearInterval(iv);stream.getTracks().forEach(function(t){t.stop()});try{ac.close()}catch(e){}
      var was=cur===btn;done();if(!was)return;
      if(!spoke){barShow('Ovoz eshitilmadi. Qayta bosing.',3500);return}
      barShow('Taniyapman…');
      new Blob(chunks).arrayBuffer().then(function(ab){var c2=new AC();return c2.decodeAudioData(ab).then(function(b){try{c2.close()}catch(e){}return wavFrom(b)})})
        .then(function(b64){return put('/api/app/voice',{audio:b64,mode:mode||'text'})})
        .then(function(d){
          if(d.error==='off'){srv=false;barHide();return}
          if(d.error){barShow('Taniy olmadim ('+d.error+(d.code?' '+d.code:'')+'). Qayta urinib koʻring.',5000);return}
          var t=(d.text||'').trim();if(!t&&!(d.order&&(d.order.name||d.order.phone||d.order.address))){barShow('Ovoz tanilmadi. Qayta bosing va aniqroq gapiring.',4000);return}
          barShow('\u2705 '+t,2500);onText(t,true,d.order)})
        .catch(function(){barShow('Ovozni qayta ishlab boʻlmadi. Qayta urinib koʻring.',4000)})};
    mr.start(250);
    iv=setInterval(function(){an.getByteTimeDomainData(data);var m=0;for(var i=0;i<data.length;i++){var v=Math.abs(data[i]-128);if(v>m)m=v}
      var loud=m>6,el=Date.now()-t0;
      if(loud){spoke=true;quiet=0}else if(spoke)quiet+=100;
      if((spoke&&quiet>=1500)||el>25000||(!spoke&&el>9000))rec.stop()},100)
  }).catch(function(e){done();barShow('Mikrofonga ruxsat bering (brauzer sozlamasi).',4500)})}
/* --- brauzer ovozi (zaxira) --- */
function listenBrowser(btn,onText){
  var r=new SR(),got=false,txt='',fd=false,err='';
  r.lang=lang;r.interimResults=true;r.continuous=false;r.maxAlternatives=1;
  rec=r;cur=btn;btn.classList.add('vm-on');barShow('\uD83C\uDFA4 Eshitaman… gapiring');
  r.onresult=function(e){var s='',fin=false;for(var i=0;i<e.results.length;i++){s+=e.results[i][0].transcript+' ';fin=e.results[i].isFinal}
    txt=s.trim();got=true;retried=false;if(fin)fd=true;barShow('\uD83C\uDFA4 '+txt);onText(txt,fin)};
  r.onerror=function(e){err=e.error||'xato'};
  r.onend=function(){var was=cur===btn;done();if(!was)return;
    if(got&&txt){if(!fd)onText(txt,true);setTimeout(barHide,1200);return}
    if(err==='not-allowed'||err==='service-not-allowed'){barShow('Mikrofonga ruxsat bering (brauzer sozlamasi).',4000);return}
    if(!retried){retried=true;swap();barShow('Tanilmadi. Boshqa tilda qayta urinaman, gapiring…');setTimeout(function(){listen(btn,onText)},400);return}
    retried=false;barShow('Ovoz tanilmadi'+(err?' ('+err+')':'')+'. Qayta bosing va aniq gapiring.',4500)};
  try{r.start()}catch(e){done();barShow('Mikrofon ishga tushmadi.',3000)}}
function listen(btn,onText,mode){
  if(rec){var same=(cur===btn);try{rec.stop()}catch(e){}if(same)return}
  ping().then(function(on){
    if(on&&canRec)recordServer(btn,onText,mode);
    else if(SR)listenBrowser(btn,onText);
    else barShow('Ovoz tanish bu brauzerda ishlamaydi.',3500)})}
function mkBtn(cls){var b=document.createElement('button');b.type='button';b.className=cls||'vm';b.textContent='\uD83C\uDFA4';b.setAttribute('aria-label','Ovoz bilan yozish');return b}
function cap(s){return s?s.charAt(0).toUpperCase()+s.slice(1):s}
function fire(el){el.dispatchEvent(new Event('input',{bubbles:true}))}
function phoneFmt(s){var d=String(s).replace(/\D/g,'');if(d.length>=12&&d.indexOf('998')===0)d=d.slice(3);else if(d.length>9)d=d.slice(-9);
  if(d.length!==9)return null;return '+998 '+d.slice(0,2)+' '+d.slice(2,5)+' '+d.slice(5,7)+' '+d.slice(7)}
var KW={phone:'telefon raqam raqami nomer telefoni тел телефон номер',name:'ism ismi mijoz mijozning имя клиент',addr:'manzil manzili adres адрес',note:'izoh eslatma izohi заметка комментарий'};
var KWM={};Object.keys(KW).forEach(function(k){KW[k].split(' ').forEach(function(w){KWM[w]=k})});
function parseAll(text){
  if(/^[\d\s+()-]{7,}$/.test(text))return {phone:[text]};
  var f={},fld=null;
  text.split(/\s+/).forEach(function(w){var c=w.toLowerCase().replace(/[.,:;!?]/g,'');
    if(KWM[c]){fld=KWM[c];if(!(fld in f))f[fld]=[];return}
    if(!fld){fld='addr';f[fld]=[]}
    f[fld].push(w.replace(/[,;]$/,''))});
  return f}
function setF(id,v){var el=document.getElementById(id);if(el&&v){el.value=v;fire(el);return true}return false}
function fillOrder(o,text){
  var ok=[],f=null;
  if(o&&(o.name||o.phone||o.address||o.note)){
    var p=o.phone?phoneFmt(o.phone):null;
    if(p&&setF('of-phone',p))ok.push('telefon');
    if(o.name&&setF('of-name',cap(o.name)))ok.push('ism');
    if(o.address&&setF('of-addr',cap(o.address)))ok.push('manzil');
    if(o.note&&setF('of-note',cap(o.note)))ok.push('izoh')}
  else{f=parseAll(text||'');
    if(f.phone){var q=phoneFmt(f.phone.join(' '));if(q&&setF('of-phone',q))ok.push('telefon')}
    if(f.name&&setF('of-name',cap(f.name.join(' '))))ok.push('ism');
    if(f.addr&&setF('of-addr',cap(f.addr.join(' '))))ok.push('manzil');
    if(f.note&&setF('of-note',cap(f.note.join(' '))))ok.push('izoh')}
  say(ok.length?'Yozildi: '+ok.join(', ')+'. Tekshirib «Saqlash»ni bosing.':'Tushunmadim. Masalan: «Akmal, 90 841 89 00, Tavariyon».')}
var SEL='#oq,#cq,#of-phone,#of-name,#of-addr,#of-note';
function decorate(){
  var els=document.querySelectorAll(SEL);
  for(var i=0;i<els.length;i++){var el=els[i];if(el.dataset.vm||el.offsetParent===null&&el.type!=='search')continue;
    if(el.style.display==='none')continue;
    el.dataset.vm='1';
    var w=document.createElement('span');w.className='vmw';
    if(el.classList.contains('grow'))w.style.flex='1';
    el.parentNode.insertBefore(w,el);w.appendChild(el);
    var b=mkBtn('vm');w.appendChild(b);
    (function(el,b){b.onclick=function(){
      listen(b,function(t,fin){
        if(el.id==='of-phone'){var p=phoneFmt(t);if(p){el.value=p;fire(el)}else if(fin)say('Raqam tushunilmadi. Raqamlarni ayting.');return}
        if(el.id==='oq'||el.id==='cq'){el.value=/^[\d\s+()-]+$/.test(t)?t.replace(/[\s()-]/g,''):t;fire(el);return}
        el.value=cap(t);fire(el)},el.id==='of-phone'?'phone':'text')}})(el,b)}
  var ph=document.getElementById('of-phone');
  if(ph&&!document.getElementById('vm-all')){var lab=ph.closest('label');if(lab){
    var a=mkBtn('btn vm-all');a.id='vm-all';a.textContent='\uD83C\uDFA4 Hammasini ovoz bilan aytish';
    a.onclick=function(){listen(a,function(t,fin,o){if(fin)fillOrder(o,t)},'order')};
    lab.parentNode.insertBefore(a,lab)}}
  var foot=document.getElementById('crmai-foot');
  if(foot&&!foot.querySelector('.vm')){var ta=foot.querySelector('textarea'),sb=foot.querySelector('button');
    var m=mkBtn('vm');m.onclick=function(){listen(m,function(t,fin){ta.value=t;if(fin){setTimeout(function(){if(ta.value.trim()&&sb&&!sb.disabled)sb.click()},150)}})};
    foot.insertBefore(m,sb)}}
var q=0;function sch(){if(q)return;q=requestAnimationFrame(function(){q=0;try{decorate()}catch(e){}})}
new MutationObserver(sch).observe(document.body,{childList:true,subtree:true});
sch();
/* --- AI: «zakaz qo'sh» buyrug'ini bajarish --- */
function wait(f,ms){return new Promise(function(res){var t0=Date.now();(function t(){if(f()||Date.now()-t0>ms)return res(f());setTimeout(t,100)})()})}
window.__aiActs=function(acts,w){
  acts.forEach(function(a){if(a.type!=='new_order')return;
    var panel=document.getElementById('crmai-panel');
    try{closeSheet()}catch(e){}
    if(panel)panel.hidden=true;
    openOrderForm(null);
    var p=phoneFmt(a.phone);
    setTimeout(function(){
      setF('of-phone',p||'+998 '+a.phone);setF('of-name',cap(a.name||'Mijoz'));setF('of-addr',cap(a.address||''));setF('of-note',cap(a.note||''));
      var pk=document.getElementById('of-pick');if(pk&&!pk.checked)pk.checked=true;
      var no=(document.getElementById('of-no')||{}).value,btn=document.getElementById('of-save');
      if(btn)btn.click();
      wait(function(){var e=document.getElementById('of-err');return !document.getElementById('of-save')||(e&&e.textContent)},4000).then(function(c1){
        var e1=(document.getElementById('of-err')||{}).textContent||'';
        if(document.getElementById('of-save')&&/allaqachon/.test(e1)){
          var mx=0;(S.orders||[]).forEach(function(x){if(+x.no>mx)mx=+x.no});no=String(mx+1);setF('of-no',no);
          var b2=document.getElementById('of-save');if(b2)b2.click();
          return wait(function(){return !document.getElementById('of-save')},4000)}
        return c1&&!document.getElementById('of-save')}).then(function(closed){
        if(panel)panel.hidden=false;
        if(closed){
          w.textContent='\u2705 Zakaz №'+no+' qo\u2018shildi: '+cap(a.name||'Mijoz')+', '+(p||a.phone)+(a.address?', '+cap(a.address):'')+(a.note?' ('+a.note+')':'')+'.';
          var u=document.createElement('button');u.type='button';u.className='vm-undo';u.textContent='Bekor qilish (o\u2018chirish)';
          u.onclick=function(){var o=(S.orders||[]).find(function(x){return String(x.no)===String(no)});
            if(!o){say('Zakaz topilmadi.');return}u.disabled=true;
            db.doc('orders/'+o.id).delete().then(function(){w.textContent='Zakaz №'+no+' o\u2018chirildi.';say('Zakaz o\u2018chirildi')}).catch(function(){u.disabled=false;say('O\u2018chirib boʻlmadi.')})};
          w.appendChild(document.createElement('br'));w.appendChild(u)}
        else{var er=(document.getElementById('of-err')||{}).textContent||'';
          if(panel)panel.hidden=true;
          w.textContent='Zakaz shakli toʻldirildi, lekin saqlanmadi'+(er?': '+er:'')+'. «Yangi zakaz» oynasida tekshirib saqlang.'}})},350)})};
})();
</script>
'''


def main():
    ip = os.path.join(D, 'index.html'); sp = os.path.join(D, 'server.py'); ap = os.path.join(D, 'crm_ai.py')
    h = open(ip, encoding='utf-8', newline='').read()
    s = open(sp, encoding='utf-8', newline='').read()
    try:
        a = open(ap, encoding='utf-8', newline='').read()
    except OSError:
        sys.exit("AI yordamchi o'rnatilmagan (crm_ai.py yo'q) - hech narsa o'zgarmadi.")
    if 'voice-v3' in h or 'crm_voice' in s:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    old = re.compile(r'<style id="voice-css">.*?</script>\n', re.S)
    if len(old.findall(h)) == 1:
        h2 = old.sub('', h, count=1)
    elif 'id="voice-js"' in h:
        sys.exit("Mos kelmadi (eski ovoz bloki) - hech narsa o'zgarmadi.")
    else:
        h2 = h
    if h2.count(HOOK_OLD) != 1 or h2.count('</body>') < 1 or 'function openOrderForm(' not in h2:
        sys.exit("Mos kelmadi (CRM sahifasi boshqacha) - hech narsa o'zgarmadi.")
    h2 = h2.replace(HOOK_OLD, HOOK_NEW)
    i = h2.rfind('</body>')
    h2 = h2[:i] + CLIENT + h2[i:]
    if s.count(ROUTE_OLD) != 1:
        sys.exit("Mos kelmadi (server yo'li) - hech narsa o'zgarmadi.")
    s2 = s.replace(ROUTE_OLD, ROUTE_NEW)
    a2 = a
    for o, n in AI_EDITS:
        if a2.count(o) != 1:
            sys.exit("Mos kelmadi (AI moduli: %r) - hech narsa o'zgarmadi." % o[:50])
        a2 = a2.replace(o, n)
    for name, txt in (('server.py', s2), ('crm_ai.py', a2), ('crm_voice.py', VOICE_PY)):
        tmp = os.path.join(D, name + '.v3tmp.py')
        open(tmp, 'w', encoding='utf-8').write(txt)
        try:
            py_compile.compile(tmp, doraise=True)
        except Exception as e:
            os.remove(tmp)
            sys.exit("%s tekshiruvdan o'tmadi (%s) - hech narsa o'zgarmadi." % (name, e))
        os.remove(tmp)
    st = time.strftime('%m%d-%H%M%S')
    for f in (ip, sp, ap):
        shutil.copy2(f, f + '.bak-v3-' + st)
    vp = os.path.join(D, 'crm_voice.py'); gp = os.path.join(D, 'set-gemini.py')
    open(ip, 'w', encoding='utf-8', newline='').write(h2)
    open(sp, 'w', encoding='utf-8', newline='').write(s2)
    open(ap, 'w', encoding='utf-8', newline='').write(a2)
    open(vp, 'w', encoding='utf-8').write(VOICE_PY)
    open(gp, 'w', encoding='utf-8').write(SET_PY)
    try:
        ref = os.stat(sp)
        for f in (vp, gp):
            os.chown(f, ref.st_uid, ref.st_gid)
        os.chmod(gp, 0o755)
    except Exception:
        pass
    if TEST:
        print('TEST: fayllar yozildi.'); return

    def healthy():
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        for _ in range(12):
            time.sleep(1)
            try:
                if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200:
                    return True
            except Exception:
                pass
        return False

    if healthy():
        print("Tayyor. Endi Gemini kalitini saqlang:\n  python3 %s\nKalit: aistudio.google.com -> Get API key. Keyin CRM sahifasini yangilang (Ctrl+F5)." % gp)
    else:
        for f in (ip, sp, ap):
            shutil.copy2(f + '.bak-v3-' + st, f)
        healthy()
        print("Xato: yangi versiya ishga tushmadi, eski fayllar qaytarildi.")


main()
