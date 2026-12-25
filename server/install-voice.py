#!/usr/bin/env python3
"""CRM: ovoz bilan gapirish (mikrofon tugmasi 🎤).

1) AI yordamchi: mikrofonni bosing, savolni ayting, gap tugagach o'zi yuboriladi.
2) Qidiruv (zakazlar, mijozlar): mikrofonni bosib ayting, ro'yxat o'zi filtrlanadi.
3) Yangi zakaz oynasi: telefon, ism, manzil, izoh maydonlarida alohida 🎤 bor.
   Tepada «Hammasini ovoz bilan aytish» tugmasi: masalan
   «telefon 90 123 45 67 ism Akmal manzil Tavariyon izoh ertaga olib keling» desangiz hammasi o'zi to'ladi.
Brauzerning ovoz tanish xizmatidan foydalanadi (Chrome/Edge, telefonda ham). Birinchi bosganda
mikrofonga ruxsat so'raladi. Ovoz tanish brauzer tomonidan bo'ladi, server o'zgarmaydi.
Brauzer qo'llamasa tugmalar chiqmaydi.

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-voice. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if 'id="voice-js"' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if '</body>' not in t or 'function toast(' not in t:
    sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")

BLOCK = r'''<style id="voice-css">
.vmw{position:relative;display:block;width:100%}
.vmw>input{padding-right:50px!important;width:100%;box-sizing:border-box}
.vm{width:38px;height:38px;min-height:0;padding:0;border-radius:50%;border:1px solid var(--line,#d5dfe2);background:var(--surface,#fff);color:var(--ink,#10252b);font-size:18px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:none}
.vmw>.vm{position:absolute;right:5px;top:50%;transform:translateY(-50%)}
#crmai-foot .vm{width:46px;height:46px;padding:0;border:1px solid var(--line,#d5dfe2);background:var(--surface,#fff);color:var(--ink,#10252b);border-radius:50%}
.vm.vm-on{background:#e5484d!important;color:#fff!important;border-color:#e5484d!important;animation:vmp 1s infinite}
@keyframes vmp{0%,100%{box-shadow:0 0 0 0 rgba(229,72,77,.5)}50%{box-shadow:0 0 0 8px rgba(229,72,77,0)}}
.vm-all{width:100%;margin:2px 0 4px}
.vm-all.vm-on{background:#e5484d!important;color:#fff!important}
</style>
<script id="voice-js">
(function(){
var SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(!SR)return;
var rec=null,cur=null,lang='uz-UZ';
function say(m){try{toast(m)}catch(e){}}
function stopAll(){try{rec&&rec.stop()}catch(e){}}
function done(){if(cur){cur.classList.remove('vm-on');cur=null}rec=null}
function listen(btn,onText){
  if(rec){var same=(cur===btn);stopAll();if(same)return}
  var r=new SR(),got=false,txt='',fd=false;
  r.lang=lang;r.interimResults=true;r.continuous=false;r.maxAlternatives=1;
  rec=r;cur=btn;btn.classList.add('vm-on');
  r.onresult=function(e){var s='',fin=false;for(var i=0;i<e.results.length;i++){s+=e.results[i][0].transcript+' ';fin=e.results[i].isFinal}
    txt=s.trim();got=true;if(fin)fd=true;onText(txt,fin)};
  r.onerror=function(e){
    if(e.error==='not-allowed'||e.error==='service-not-allowed')say('Mikrofonga ruxsat bering (brauzer sozlamasi).');
    else if(e.error==='no-speech')say('Ovoz eshitilmadi. Qayta bosing.');
    else if(e.error==='language-not-supported'){lang='ru-RU';say('Til qoʻllanmadi, rus tilida eshitaman.')}
    else if(e.error!=='aborted')say('Ovoz tanilmadi ('+e.error+').')};
  r.onend=function(){var was=cur===btn;done();if(was&&got&&txt&&!fd)onText(txt,true)};
  try{r.start()}catch(e){done()}}
function mkBtn(cls){var b=document.createElement('button');b.type='button';b.className=cls||'vm';b.textContent='\uD83C\uDFA4';b.setAttribute('aria-label','Ovoz bilan yozish');return b}
function cap(s){return s?s.charAt(0).toUpperCase()+s.slice(1):s}
function fire(el){el.dispatchEvent(new Event('input',{bubbles:true}))}
function phoneFmt(s){var d=String(s).replace(/\D/g,'');if(d.length>=12&&d.indexOf('998')===0)d=d.slice(3);else if(d.length>9)d=d.slice(-9);
  if(d.length!==9)return null;return '+998 '+d.slice(0,2)+' '+d.slice(2,5)+' '+d.slice(5,7)+' '+d.slice(7)}
var KW={phone:'telefon raqam raqami nomer telefoni тел телефон номер',name:'ism ismi mijoz mijozning имя клиент',addr:'manzil manzili adres адрес',note:'izoh eslatma izohi заметка комментарий'};
var KWM={};Object.keys(KW).forEach(function(k){KW[k].split(' ').forEach(function(w){KWM[w]=k})});
function parseAll(text){
  var f={},fld=null,toks=text.split(/\s+/);
  toks.forEach(function(w){var c=w.toLowerCase().replace(/[.,:;!?]/g,'');
    if(KWM[c]){fld=KWM[c];if(!(fld in f))f[fld]=[];return}
    if(!fld){fld='addr';f[fld]=[]}
    f[fld].push(w.replace(/[,;]$/,''))});
  return f}
function fillAll(text){
  var f=parseAll(text),ok=[];
  function set(id,v){var el=document.getElementById(id);if(el&&v){el.value=v;fire(el);ok.push(id)}}
  if(f.phone){var p=phoneFmt(f.phone.join(' '));if(p)set('of-phone',p)}
  if(f.name)set('of-name',cap(f.name.join(' ')));
  if(f.addr)set('of-addr',cap(f.addr.join(' ')));
  if(f.note)set('of-note',cap(f.note.join(' ')));
  var nm={'of-phone':'telefon','of-name':'ism','of-addr':'manzil','of-note':'izoh'};
  say(ok.length?'Yozildi: '+ok.map(function(i){return nm[i]}).join(', ')+'. Tekshirib «Saqlash»ni bosing.':'Tushunmadim. Masalan: «telefon 90 123 45 67 ism Akmal manzil Tavariyon».')}
var SEL='#oq,#cq,#of-phone,#of-name,#of-addr,#of-note';
function decorate(){
  var els=document.querySelectorAll(SEL);
  for(var i=0;i<els.length;i++){var el=els[i];if(el.dataset.vm||el.offsetParent===null&&el.type!=='search')continue;
    if(el.style.display==='none'){continue}
    el.dataset.vm='1';
    var w=document.createElement('span');w.className='vmw';
    if(el.classList.contains('grow'))w.style.flex='1';
    el.parentNode.insertBefore(w,el);w.appendChild(el);
    var b=mkBtn('vm');w.appendChild(b);
    (function(el,b){b.onclick=function(){
      listen(b,function(t,fin){
        if(el.id==='of-phone'){if(fin){var p=phoneFmt(t);if(p){el.value=p;fire(el)}else say('Raqam tushunilmadi. Raqamlarni ayting.')}return}
        el.value=(el.id==='oq'||el.id==='cq')?t:cap(t);fire(el)})}})(el,b)}
  var ph=document.getElementById('of-phone');
  if(ph&&!document.getElementById('vm-all')){var lab=ph.closest('label');if(lab){
    var a=mkBtn('btn vm-all');a.id='vm-all';a.textContent='\uD83C\uDFA4 Hammasini ovoz bilan aytish';
    a.onclick=function(){say('Eshitaman: telefon, ism, manzil, izoh deb ayting.');listen(a,function(t,fin){if(fin)fillAll(t)})};
    lab.parentNode.insertBefore(a,lab)}}
  var foot=document.getElementById('crmai-foot');
  if(foot&&!foot.querySelector('.vm')){var ta=foot.querySelector('textarea'),sb=foot.querySelector('button');
    var m=mkBtn('vm');m.onclick=function(){listen(m,function(t,fin){ta.value=t;if(fin){setTimeout(function(){if(ta.value.trim()&&sb&&!sb.disabled)sb.click()},150)}})};
    foot.insertBefore(m,sb)}}
var q=0;function sch(){if(q)return;q=requestAnimationFrame(function(){q=0;try{decorate()}catch(e){}})}
new MutationObserver(sch).observe(document.body,{childList:true,subtree:true});
sch();
})();
</script>
'''
i = t.rfind('</body>')
new = t[:i] + BLOCK + t[i:]
shutil.copy2(P, P + '.bak-voice')
open(P, 'w', encoding='utf-8', newline='').write(new)
print("Tayyor. Sahifani yangilang (Ctrl+F5). Birinchi bosganda mikrofonga ruxsat bering.")
