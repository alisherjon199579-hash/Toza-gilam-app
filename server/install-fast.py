#!/usr/bin/env python3
"""CRM: ilova bosilgan zahoti ochilsin (3-4 soniya kutish yo'q).

Nima qiladi: oxirgi yuklangan ma'lumotlar telefon/kompyuter xotirasida (IndexedDB) saqlanadi.
Keyingi safar CRM ochilganda shu ma'lumot darhol ko'rinadi, yangiliklar esa orqada,
faqat o'zgargan qismi yuklanadi. Birinchi ochilish (yoki chiqib qaytib kirish) oldingidek.
Xavfsizlik: xotira foydalanuvchi va roli bo'yicha ajratiladi, «Chiqish»da o'chadi,
3 kundan eskisi ishlatilmaydi.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-fast. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if 'fastload-v1' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")

A1 = "function loop(){sync().then("
A2 = "if(!started){started=true;loop()}return db}"
A3 = "ver=d.ver;epoch=d.epoch;\n"
A4 = "logout:()=>post('/api/logout',{}),"
for a in (A1, A2, A3, A4):
    if t.count(a) != 1:
        sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")

FAST = r'''/* fastload-v1 */
const IDBN='gilamcrm-fast',pk=()=>(SRV.uid||'')+'|'+(SRV.role||'');let saveT=null,lastSaved=-1;
const idb=()=>new Promise((res,rej)=>{try{const q=indexedDB.open(IDBN,1);q.onupgradeneeded=()=>q.result.createObjectStore('c');q.onsuccess=()=>res(q.result);q.onerror=()=>rej(q.error)}catch(e){rej(e)}});
const idbDo=(mode,fn)=>idb().then(db=>new Promise((res,rej)=>{const tx=db.transaction('c',mode),r=fn(tx.objectStore('c'));tx.oncomplete=()=>{db.close();res(r&&r.result)};tx.onerror=()=>{db.close();rej(tx.error)}}));
async function restore(){
  try{const v=await idbDo('readonly',s=>s.get('cache'));
    if(!v||v.k!==pk()||!v.docs||!v.epoch||Date.now()-v.t>3*864e5)return;
    v.docs.forEach(([p,x])=>cache.set(p,x));ver=v.ver;epoch=v.epoch;lastSaved=v.ver;first=true}catch(e){}
}
function save(){
  if(ver===lastSaved||saveT)return;
  saveT=setTimeout(()=>{saveT=null;if(document.hidden)return;const k=pk(),v=ver,e=epoch;
    idbDo('readwrite',s=>s.put({k:k,t:Date.now(),ver:v,epoch:e,docs:[...cache]},'cache')).then(()=>{lastSaved=v}).catch(()=>{})},4000);
}
const wipe=()=>{try{clearTimeout(saveT);saveT=null;lastSaved=ver}catch(e){}return idbDo('readwrite',s=>s.delete('cache')).catch(()=>{})};
'''
new = t.replace(A1, FAST + A1)
new = new.replace(A2, "if(!started){started=true;await restore();loop()}return db}")
new = new.replace(A3, A3.rstrip('\n') + "save();\n")
new = new.replace(A4, "logout:async()=>{await wipe();return post('/api/logout',{})},")
shutil.copy2(P, P + '.bak-fast')
open(P, 'w', encoding='utf-8', newline='').write(new)
print("Tayyor. Sahifani yangilang (Ctrl+F5). Birinchi ochilish oddiy, keyingilari tez bo'ladi.")
