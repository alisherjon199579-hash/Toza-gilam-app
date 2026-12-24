#!/usr/bin/env python3
"""CRM: joylarni xaritadan belgilab nom yozish + xarita zakaz oynasi ustiga chiqib qolmasin.

1) Xato tuzatildi: «Asosiy» sahifadan «+ Yangi zakaz» bosilganda xarita oyna ustiga chiqib turardi.
2) Moliya -> Joylar lug'ati -> «+ Joy qo'shish»: endi xaritani bosib joyni belgilaysiz, nomini yozasiz.
   Oldin qo'shilgan joylar xaritada ko'rinib turadi (nomi bilan). «Saqlash va yangisi» tugmasi bilan
   ketma-ket yozib ketasiz.
3) Yangi zakazda manzilga joy nomini yozsangiz, ostida «📍 xaritada belgilangan» yozuvi chiqadi.
   Zakaz xaritada va dostavchi marshrutida shu nuqtada ko'rinadi (bu oldindan ishlaydi).

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-places. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if 'id="places2-js"' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if t.count('</body>') < 1 or 'function openPlace(' not in t or 'function placeLL(' not in t or 'function pnrm' not in t and 'pnrm=' not in t:
    sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")

BLOCK = r'''<style id="places2-css">
.leaflet-container{isolation:isolate}
#pl-map{height:300px;border-radius:14px;overflow:hidden;background:#e5e7eb;margin:6px 0 10px;border:1px solid var(--line)}
#of-plh{margin:-6px 0 8px;font-weight:600}
#of-plh.ok{color:#0a7a3d}
</style>
<script id="places2-js">
(function(){
var LQ=null;
function loadL(cb){
  if(window.L)return cb();
  if(LQ){LQ.push(cb);return}
  LQ=[cb];
  if(!document.querySelector('link[href*="leaflet"]')){var c=document.createElement('link');c.rel='stylesheet';c.href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';document.head.appendChild(c)}
  var s=document.createElement('script');s.src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
  s.onload=function(){var q=LQ;LQ=null;q.forEach(function(f){f()})};s.onerror=function(){LQ=null};
  document.head.appendChild(s)}
var pmap=null,pmark=null;
function setVal(ll){var v=document.getElementById('pl-v');if(v)v.value=ll[0].toFixed(6)+', '+ll[1].toFixed(6)}
function drawMap(){
  var box=document.getElementById('pl-map');if(!box||!window.L)return;
  if(pmap){try{pmap.remove()}catch(e){}pmap=null;pmark=null}
  var cur=null;try{cur=placeLL((document.getElementById('pl-v')||{}).value)}catch(e){}
  var pts=(S.place||[]).filter(function(p){return p.lat&&p.lng});
  var c=cur||(pts.length?[pts[0].lat,pts[0].lng]:[40.10,64.68]);
  pmap=L.map(box,{zoomControl:true}).setView(c,cur?16:(pts.length?13:12));
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap'}).addTo(pmap);
  pts.forEach(function(p){
    if(F&&F.pid&&p.id===F.pid)return;
    L.circleMarker([p.lat,p.lng],{radius:7,color:'#0a6a78',weight:2,fillColor:'#35b6c6',fillOpacity:.85}).addTo(pmap).bindTooltip(String(p.name),{permanent:pts.length<=40,direction:'top',offset:[0,-6]})});
  function put(ll){if(pmark)pmark.setLatLng(ll);else{pmark=L.marker(ll,{draggable:true}).addTo(pmap);pmark.on('dragend',function(){var q=pmark.getLatLng();setVal([q.lat,q.lng])})}setVal([ll.lat!==undefined?ll.lat:ll[0],ll.lng!==undefined?ll.lng:ll[1]])}
  if(cur)put(cur);
  pmap.on('click',function(e){put(e.latlng)});
  setTimeout(function(){try{pmap.invalidateSize()}catch(e){}},200)}
function mapUI(){
  var v=document.getElementById('pl-v');if(!v||document.getElementById('pl-map'))return;
  var lab=v.closest('label');if(!lab)return;
  var h=document.createElement('div');
  h.innerHTML='<div class="meta" style="margin-top:8px">Xaritani bosib joyni belgilang (marker'+"'"+'ni surish ham mumkin). Ko'+"'"+'k nuqtalar oldin yozilgan joylar.</div><div id="pl-map"></div>';
  lab.parentNode.insertBefore(h,lab.nextSibling);
  var foot=document.querySelector('#sheet [data-act="placesave"]');
  if(foot&&!document.getElementById('pl-next')&&!(F&&F.pid)){var b=document.createElement('button');b.id='pl-next';b.type='button';b.className='btn grow';b.textContent='Saqlash va yangisi';foot.parentNode.insertBefore(b,foot.nextSibling)}
  var inp=document.getElementById('pl-v');inp.addEventListener('change',function(){var q=null;try{q=placeLL(inp.value)}catch(e){}if(q&&pmap){pmap.setView(q,16);if(pmark)pmark.setLatLng(q);else{pmark=L.marker(q,{draggable:true}).addTo(pmap);pmark.on('dragend',function(){var z=pmark.getLatLng();setVal([z.lat,z.lng])})}}});
  loadL(drawMap)}
var _op=openPlace;
openPlace=function(id,name){_op(id,name);setTimeout(mapUI,0)};
document.addEventListener('click',async function(e){
  var b=e.target&&e.target.closest?e.target.closest('#pl-next'):null;if(!b)return;
  e.preventDefault();e.stopPropagation();
  var n=document.getElementById('pl-n').value.trim(),v=document.getElementById('pl-v').value.trim(),E=document.getElementById('pl-err'),c=placeLL(v);
  if(n.length<2){E.textContent='Joy nomini kiriting.';return}
  if(!c){E.textContent="Xaritani bosib joyni belgilang.";return}
  if(S.place.some(function(x){return pnrm(x.name)===pnrm(n)})){E.textContent='Bu nom allaqachon bor.';return}
  b.disabled=true;
  var ok=await save(db.doc('place/p'+Date.now().toString(36)).set({name:n,lat:c[0],lng:c[1]}),'«'+n+'» saqlandi');
  if(ok){openPlace('','')}else b.disabled=false},true);
/* zakaz oynasi: manzilda joy nomi topilsa, belgilanganini ko'rsatadi */
document.addEventListener('input',function(e){
  if(!e.target||e.target.id!=='of-addr')return;
  var inp=e.target,h=document.getElementById('of-plh');
  if(!h){h=document.createElement('div');h.id='of-plh';h.className='meta';var lab=inp.closest('label');lab.parentNode.insertBefore(h,lab.nextSibling)}
  var k=pnrm(inp.value),best=null;
  if(k&&S.place)S.place.forEach(function(p){var n=pnrm(p.name);if(n.length>=2&&p.lat&&k.includes(n)&&(!best||n.length>pnrm(best.name).length))best=p});
  if(best){h.className='meta ok';h.textContent='📍 «'+best.name+'» xaritada belgilangan: zakaz shu nuqtada ko\u2018rinadi.'}
  else if(k.length>=3&&S.place&&S.place.length){h.className='meta';h.textContent='Bu joy lug\u2018atda yo\u2018q. Moliya → Joylar lug\u2018ati orqali qo\u2018shsangiz, xaritada o\u2018zi chiqadi.'}
  else{h.textContent='';h.className='meta'}});
})();
</script>
'''
i = t.rfind('</body>')
new = t[:i] + BLOCK + t[i:]
shutil.copy2(P, P + '.bak-places')
open(P, 'w', encoding='utf-8', newline='').write(new)
print("Tayyor. Sahifani yangilang (Ctrl+F5).")
