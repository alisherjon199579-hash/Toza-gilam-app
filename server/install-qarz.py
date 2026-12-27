#!/usr/bin/env python3
"""Qarz (nasiya) tizimi (Toza CRM, serverda root bilan):
 - Yetkazishda to'lov oynasida «📒 Qarzga» tugmasi va «qachon beradi» izohi (zakazda qarz yozuvi saqlanadi).
 - Mijoz oynasida qarz bloki (qaysi zakaz, qancha, izoh) va «Qarzni qabul qilish» (naqd/karta, eng eski zakazdan boshlab yopiladi).
 - Rahbar bosh sahifasida «Qarzdorlar» kartasi: bosilsa mijozlar > Qarzdorlar ro'yxati ochiladi.
Faqat index.html o'zgaradi; zaxira olinadi; mos kelmasa hech narsa o'zgarmaydi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, sys, time
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html')
JS = r'''<script id="qarz-js">
/* qarz-v1 */
function debtOrders(key){return S.orders.filter(o=>o.status!=='cancelled'&&!o.paid&&(o.total>0)&&(o.phoneKey||phoneKey(o.phone))===key).sort((a,b)=>(a.createdAt||0)-(b.createdAt||0))}
function debtBlock(c){const L=debtOrders(c.key);if(!L.length)return '';
  return `<div class="card stack" style="border-color:var(--bad);margin:8px 0"><div class="row"><b class="grow neg">Qarz</b><b class="sum neg">${money(L.reduce((x,o)=>x+due(o),0))}</b></div>`
   +L.map(o=>`<div class="meta">№${esc(o.no)} · ${money(due(o))}${o.debt&&o.debt.t?' · '+when(o.debt.t):''}${o.debt&&o.debt.note?' · «'+esc(o.debt.note)+'»':''}</div>`).join('')+`</div>`}
function openDebtPay(key){const L=debtOrders(key),d=L.reduce((x,o)=>x+due(o),0);if(!d)return;F={key,dk:1};
  showSheet('debtpay','Qarzni qabul qilish',`<div class="meta">Mijoz qarzi: <b>${money(d)}</b>. Pul eng eski zakazdan boshlab yopiladi.</div>
   <div class="row" style="gap:8px;margin:10px 0"><button class="btn grow" data-act="dpq" data-m="cash">Hammasi naqd</button><button class="btn grow" data-act="dpq" data-m="card">Hammasi karta</button></div>
   <label class="f">Naqd olindi, so'm<input id="dp-cash" inputmode="numeric" value="${d}"></label>
   <label class="f">Karta orqali olindi, so'm<input id="dp-card" inputmode="numeric" value=""></label><div class="err" id="dp-err"></div>`,
   `<button class="btn pri wide" data-act="dpsave">Qabul qilindi</button>`)}
document.addEventListener('click',async e=>{
  const b=e.target.closest&&e.target.closest('[data-act="debtopen"],[data-act="dpq"],[data-act="dpsave"],[data-act="debtdash"]');if(!b)return;
  const a=b.dataset.act;
  if(a==='debtdash'){S.tab='clients';S.fin.v=null;S.cv='debt';S.area=null;S.cq='';resolveChrome();renderTab();scrollTo(0,0);return}
  if(a==='debtopen'){openDebtPay(F.key);return}
  if(a==='dpq'){const L=debtOrders(F.key),d=L.reduce((x,o)=>x+due(o),0);$('#dp-cash').value=b.dataset.m==='cash'?d:'';$('#dp-card').value=b.dataset.m==='card'?d:'';return}
  if(a==='dpsave'){const L=debtOrders(F.key),d=L.reduce((x,o)=>x+due(o),0),ca=amt('#dp-cash'),ka=amt('#dp-card'),err=$('#dp-err');
    if(ca<0||ka<0||ca+ka<=0){err.textContent="Summani kiriting.";return}
    if(ca+ka>d){err.textContent="Kiritilgan summa qarzdan ("+money(d)+") ko'p.";return}
    b.disabled=true;let rc=ca,rk=ka;const t=Date.now(),ups=[];
    for(const o of L){if(rc+rk<=0)break;const dn=due(o),tk=Math.min(dn,rc+rk),c1=Math.min(rc,tk),k1=tk-c1;rc-=c1;rk-=k1;
      const p={...(o.pays||{})};p.cash=(+p.cash||0)+c1;p.card=(+p.card||0)+k1;const sum=(+o.paidSum||0)+tk;
      ups.push(db.doc('orders/'+o.id).update({pays:p,paidSum:sum,paid:sum>=(o.total||0),paidAt:t,kassa:c1&&k1?(c1>=k1?'cash':'card'):(k1?'card':'cash'),debtPaidAt:t,debtPaidBy:S.me.name}))}
    if(await save(Promise.all(ups),'Qarz qabul qilindi'))closeSheet();else b.disabled=false}
});
const _dhQ=dashHtml;dashHtml=function(){const h=_dhQ();if(!isAdmin())return h;const L=clientRows().filter(c=>c.debt>0);if(!L.length)return h;
  return `<button class="card" data-act="debtdash" style="margin-bottom:12px;border-color:var(--bad)"><div class="row"><b class="grow neg">Qarzdorlar</b><b class="sum neg">${money(L.reduce((x,c)=>x+c.debt,0))}</b></div><div class="meta">${L.length} ta mijoz qarzdor. Ko'rish uchun bosing.</div></button>`+h};
</script>'''
P = [
 ('data-act="payq" data-m="card">Hammasi karta</button></div>',
  'data-act="payq" data-m="card">Hammasi karta</button><button class="btn grow" data-act="payq" data-m="debt">📒 Qarzga</button></div>'),
 ('<div class="err" id="py-err"></div>',
  '<label class="f">Qarz bo\'lsa: qachon beradi / izoh<input id="py-note" placeholder="Masalan: 5-yanvarda beradi"></label><div class="err" id="py-err"></div>'),
 ("$('#py-cash').value=d.m==='cash'?(due(o)||''):'';$('#py-card').value=d.m==='card'?(due(o)||''):''}",
  "$('#py-cash').value=d.m==='cash'?(due(o)||''):'';$('#py-card').value=d.m==='card'?(due(o)||''):'';F.debt=d.m==='debt';if(F.debt)toast(\"Qarzga yoziladi. Izoh yozing va «Yetkazildi»ni bosing.\")}"),
 ("if(ca+ka<dn&&b.dataset.ok!=='1'){", "if(ca+ka<dn&&b.dataset.ok!=='1'&&!F.debt){"),
 ("upd={status:'delivered',log};",
  "upd={status:'delivered',log};if(ca+ka<dn)upd.debt={t,by:S.me.name,note:(($('#py-note')||{}).value||'').trim(),amt:dn-ca-ka};"),
 ('<h2 style="margin:4px 0 0">Zakazlar tarixi</h2>', '${debtBlock(c)}<h2 style="margin:4px 0 0">Zakazlar tarixi</h2>'),
 ("`${can('order_new')?`<button class=\"btn pri grow\" data-act=\"orderfor\">",
  "`${c.debt>0&&isAdmin()?`<button class=\"btn pri grow\" data-act=\"debtopen\">Qarzni qabul qilish</button>`:''}${can('order_new')?`<button class=\"btn pri grow\" data-act=\"orderfor\">"),
]
h = open(IP, encoding='utf-8', newline='').read()
if 'qarz-v1' in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
for o, _ in P:
    if h.count(o) != 1: sys.exit("Mos kelmadi - hech narsa o'zgarmadi: " + o[:60])
for o, n in P: h = h.replace(o, n)
i = h.rfind('</body>')
if i < 0: sys.exit("Mos kelmadi (</body>) - hech narsa o'zgarmadi.")
h = h[:i] + JS + '\n' + h[i:]
shutil.copy2(IP, IP + '.bak-qarz-' + time.strftime('%Y%m%d%H%M%S'))
open(IP, 'w', encoding='utf-8', newline='').write(h)
print('TEST: yozildi.' if TEST else "Tayyor. CRM sahifasini yangilang (ilovani yopib qayta oching).")
