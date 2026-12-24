#!/usr/bin/env python3
"""CRM: kompyuter (keng ekran) uchun ko'rinish: chiroyli va tartibli.

Faqat kompyuter (kenglik 900 px dan ortiq) ko'rinishiga ta'sir qiladi. Telefon ko'rinishi o'zgarmaydi.
Nima qiladi:
  - Logotip chap menyuning tepasiga joylashadi, menyu ixcham va chiroyli.
  - AI va chat tugmalari matn ustiga chiqmaydi: chap menyuning pastida turadi.
  - Bosh sahifa: raqamlar (bugungi zakazlar, summa...) eng tepada, qolgani 2 ustunda.
  - Zakazlar: «Kartalar» va «Jadval» ko'rinishi (jadvalda hamma narsa bir qarashda, tanlov eslab qolinadi).
  - Moliya: bo'limlar 2 ustunli kartalarda.
  - Tugmalar, belgilar (checkbox), fayl tanlash va aylantirish chizig'i bir xil rangda.
  - Zakaz oynasi kengroq. Klaviatura: «/» qidiruv, «N» yangi zakaz.
Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Zaxira: index.html.bak-desk. Server qayta ishga tushirilmaydi. Sahifani yangilash kifoya.
"""
import os, shutil, sys

P = os.path.join(os.environ.get('CRM_DIR', os.environ.get('GILAM_DIR', '/opt/gilam-crm')), 'index.html')
t = open(P, encoding='utf-8', newline='').read()
if 'id="desk2"' in t:
    sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
if t.count('</body>') < 1 or 'function renderBody(' not in t or 'function ordersHtml0(' not in t:
    sys.exit("Mos kelmadi (CRM kodi boshqacha) - hech narsa o'zgarmadi.")

CSS = r'''<style id="desk2">
input[type=checkbox],input[type=radio]{accent-color:var(--accent)}
@media(min-width:900px){
*{scrollbar-width:thin;scrollbar-color:#b4c4c8 transparent}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-thumb{background:#b4c4c8;border-radius:10px;border:2px solid transparent;background-clip:content-box}
input[type=file]{padding:8px!important;cursor:pointer}
input[type=file]::file-selector-button{background:var(--accent);color:var(--accent-ink);border:0;border-radius:9px;padding:8px 14px;margin-right:12px;font:600 13.5px var(--body);cursor:pointer}
input[type=file]::file-selector-button:hover{filter:brightness(1.08)}
/* chap menyu */
nav.tabs{background:var(--surface);box-shadow:1px 0 0 var(--line),6px 0 24px rgba(16,37,43,.04)}
nav.tabs button{transition:background .15s,color .15s;font-weight:600}
nav.tabs button:hover{background:var(--sunk)}
nav.tabs button[aria-current="page"]{background:var(--accent-soft);color:var(--accent);box-shadow:inset 3px 0 0 var(--accent)}
body:has(nav.tabs:not([hidden])) header.top .brand{position:fixed;left:0;top:0;width:208px;height:56px;display:flex;align-items:center;gap:10px;padding:0 20px;z-index:12;font-size:19px;letter-spacing:-.01em}
body:has(nav.tabs:not([hidden])) header.top{background:var(--surface)}
/* suzuvchi tugmalar chap menyu pastiga */
body:has(nav.tabs:not([hidden])) #crmai-btn{left:16px!important;right:auto!important;bottom:16px!important;top:auto!important;z-index:13}
body:has(nav.tabs:not([hidden])) #appchat-btn{left:80px!important;right:auto!important;bottom:16px!important;top:auto!important;z-index:13}
body:has(nav.tabs:not([hidden])) #appcard-btn{left:144px!important;right:auto!important;bottom:16px!important;top:auto!important;z-index:13}
/* kartalar */
.card{transition:box-shadow .15s,border-color .15s,transform .15s}
button.card:hover,a.card:hover{box-shadow:var(--shadow);border-color:#9ec6ca}
.sheet{max-width:760px;width:100%}
.otile{transition:box-shadow .15s}
.otile:hover{box-shadow:var(--shadow)}
/* moliya bo'limlari */
.fmenu{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;background:transparent!important;box-shadow:none!important;border:0!important;padding:0!important}
.fmenu .frow{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 16px;transition:box-shadow .15s,border-color .15s}
.fmenu .frow:hover{box-shadow:var(--shadow);border-color:#9ec6ca}
/* bosh sahifa */
.dk-al{column-count:2;column-gap:12px;margin:12px 0 0}
.dk-al>*{break-inside:avoid;margin:0 0 12px!important;display:block;width:100%}
.dk-al>a{display:flex;align-items:center;justify-content:center;min-height:48px}
.dk-top+*{margin-top:12px}
.card.row{display:flex;align-items:center;gap:12px}
.card.row .grow{flex:1}
.dk-cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 18px;align-items:start}
.dk-cols>div{min-width:0}
.dk-top .tiles{margin:0 0 4px}
.dk-top .tile{padding:16px 18px}
.dk-top .tile b{font-size:26px}
/* zakazlar: kartalar/jadval */
.dk-bar{display:flex;align-items:center;gap:10px;margin:0 0 12px}
.dk-bar .grow{flex:1}
.dk-seg{display:inline-flex;background:var(--sunk);border-radius:11px;padding:3px}
.dk-seg button{border:0;background:transparent;padding:7px 14px;border-radius:9px;font:600 13.5px var(--body);color:var(--muted);cursor:pointer}
.dk-seg button[aria-pressed="true"]{background:var(--surface);color:var(--accent);box-shadow:0 1px 3px rgba(16,37,43,.12)}
.dk-wrap{background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow)}
.dk-tbl thead th:first-child{border-top-left-radius:13px}.dk-tbl thead th:last-child{border-top-right-radius:13px}
.dk-foot{border-radius:0 0 13px 13px}
table.dk-tbl{width:100%;border-collapse:collapse;font-size:14px}
.dk-tbl th{position:sticky;top:56px;background:#f6f9fa;text-align:left;font:600 12px var(--body);text-transform:uppercase;letter-spacing:.04em;color:var(--muted);padding:11px 14px;border-bottom:1px solid var(--line);white-space:nowrap}
.dk-tbl td{padding:11px 14px;border-bottom:1px solid #e8eef0;vertical-align:middle}
.dk-tbl tr.dk-row{cursor:pointer;transition:background .12s}
.dk-tbl tr.dk-row:hover{background:#f1f8f9}
.dk-tbl tr:last-child td{border-bottom:0}
.dk-tbl .num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}
.dk-tbl .no{font-weight:700;white-space:nowrap}
.dk-tbl small{display:block;color:var(--muted);font-size:12.5px}
.dk-tbl .addr{max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--muted)}
.dk-foot{display:flex;justify-content:space-between;padding:11px 14px;background:#f6f9fa;border-top:1px solid var(--line);font-size:13.5px;color:var(--muted)}
.dk-foot b{color:var(--ink)}
.dk-hint{font-size:12px;color:var(--muted);margin-left:6px}
.dk-hint kbd{background:var(--sunk);border:1px solid var(--line);border-bottom-width:2px;border-radius:5px;padding:0 5px;font:600 11px var(--body)}
}
</style>'''

JS = r'''<script id="desk2-js">
(function(){
  var DESK=function(){return window.innerWidth>=900};
  function ok(){return typeof S!=='undefined'&&typeof renderBody==='function'&&typeof ordersHtml0==='function'}
  if(!ok())return;
  var esc2=function(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})};
  var mode=function(){try{return localStorage.getItem('crm_ov')==='table'?'table':'cards'}catch(e){return 'cards'}};
  var setMode=function(m){try{localStorage.setItem('crm_ov',m)}catch(e){}};
  /* ---- zakazlar: kartalar / jadval ---- */
  var _o0=ordersHtml0;
  ordersHtml0=function(){
    var h=_o0.apply(this,arguments);
    try{
      if(!DESK()||typeof h!=='string'||h.indexOf('class="stack"')<0||h.indexOf('data-act="order"')<0)return h;
      var bar='<div class="dk-bar"><div class="dk-seg" role="group" aria-label="Ko\'rinish"><button type="button" data-dk="cards" aria-pressed="'+(mode()==='cards')+'">▦ Kartalar</button><button type="button" data-dk="table" aria-pressed="'+(mode()==='table')+'">☰ Jadval</button></div><span class="grow"></span><span class="dk-hint"><kbd>/</kbd> qidiruv · <kbd>N</kbd> yangi zakaz</span></div>';
      if(mode()==='cards')return bar+h;
      var ids=[],re=/data-act="order" data-id="([^"]*)"/g,m;
      while((m=re.exec(h)))ids.push(m[1].replace(/&quot;/g,'"').replace(/&amp;/g,'&'));
      var byId={};S.orders.forEach(function(o){byId[o.id]=o});
      var rows=ids.map(function(id){return byId[id]}).filter(Boolean);
      if(!rows.length)return bar+h;
      var money2=typeof money==='function'?money:function(n){return String(n)};
      var when2=typeof when==='function'?when:function(t){return new Date(t).toLocaleDateString()};
      var sumAll=0,debt=0;
      var tr=rows.map(function(o){
        var tot=o.total||0;if(o.status!=='cancelled'){sumAll+=tot;if(!o.paid)debt+=(typeof due==='function'?due(o):tot)}
        var pay=o.status==='cancelled'?'':(o.paid?'<span class="pill p-yes">To\'langan</span>':'<span class="pill p-no">To\'lanmagan</span>');
        var pk=(typeof isPick==='function'&&isPick(o))?' <span class="pill p-wait">Olinishi kerak</span>':'';
        var loc=(typeof locPt==='function'&&locPt(o))?' 📍':'';
        return '<tr class="dk-row" data-act="order" data-id="'+esc2(o.id)+'"><td class="no">№'+esc2(o.no)+'</td><td>'+esc2(when2(o.createdAt))+'</td><td><b>'+esc2(o.name)+'</b><small>'+esc2(o.phone)+'</small></td><td class="addr" title="'+esc2(o.address)+'">'+esc2(o.address||'')+loc+'</td><td><span class="pill st-'+esc2(o.status)+'">'+esc2((typeof ST!=='undefined'&&ST[o.status])||o.status)+'</span>'+pk+'</td><td>'+(o.assignedName&&o.status!=='delivered'?esc2(o.assignedName):'')+'</td><td class="num">'+esc2(money2(tot))+'</td><td>'+pay+'</td></tr>';
      }).join('');
      return bar+'<div class="dk-wrap"><table class="dk-tbl"><thead><tr><th>№</th><th>Sana</th><th>Mijoz</th><th>Manzil</th><th>Holat</th><th>Dostavchi</th><th style="text-align:right">Summa</th><th>To\'lov</th></tr></thead><tbody>'+tr+'</tbody></table><div class="dk-foot"><span>'+rows.length+' ta zakaz</span><span>Jami: <b>'+esc2(money2(sumAll))+'</b>'+(debt>0?' · To\'lanmagan: <b>'+esc2(money2(debt))+'</b>':'')+'</span></div></div>';
    }catch(e){return h}
  };
  /* ---- tugmalar va klaviatura ---- */
  document.addEventListener('click',function(e){
    var b=e.target.closest&&e.target.closest('[data-dk]');if(!b)return;
    e.preventDefault();e.stopPropagation();setMode(b.getAttribute('data-dk'));try{renderBody()}catch(x){}
  },true);
  document.addEventListener('keydown',function(e){
    try{
      if(!DESK()||e.ctrlKey||e.metaKey||e.altKey)return;
      var t=e.target,tag=t&&t.tagName;if(tag==='INPUT'||tag==='TEXTAREA'||tag==='SELECT'||(t&&t.isContentEditable))return;
      if(document.getElementById('sheet')&&document.getElementById('sheet').classList.contains('open'))return;
      if(e.key==='/'){var q=document.getElementById('oq')||document.getElementById('cq');if(q){e.preventDefault();q.focus();q.select()}}
      else if((e.key==='n'||e.key==='N')&&S.tab==='orders'){var f=document.getElementById('fab');if(f&&!f.hidden){e.preventDefault();f.click()}}
    }catch(x){}
  });
  /* ---- bosh sahifa: raqamlar tepada, qolgani 2 ustunda ---- */
  function dash(){
    var b=document.getElementById('body');if(!b)return;
    var kids=[].slice.call(b.children);var tiles=kids.filter(function(k){return k.classList&&k.classList.contains('tiles')})[0];
    if(!tiles)return;
    var rest=kids.filter(function(k){return k!==tiles});
    var alerts=[],map=null,secs=[],cur=null,seenH=false;
    rest.forEach(function(k){
      if(k.tagName==='H2'){seenH=true;cur={h:k,items:[]};secs.push(cur);return}
      if(seenH){cur.items.push(k);return}
      var isCard=(k.tagName==='A'||(k.classList&&k.classList.contains('card')));
      if(!isCard&&!map&&k.querySelector&&(k.querySelector('canvas,.leaflet-container,[id*="map"]')||/xarita/i.test(k.textContent||'')))map=k;
      else alerts.push(k);
    });
    var top=document.createElement('div');top.className='dk-top';top.appendChild(tiles);
    var al=null;if(alerts.length){al=document.createElement('div');al.className='dk-al';alerts.forEach(function(a){al.appendChild(a)})}
    var cols=document.createElement('div');cols.className='dk-cols';var c1=document.createElement('div'),c2=document.createElement('div');cols.appendChild(c1);cols.appendChild(c2);
    var w=[0,0];
    secs.forEach(function(s){
      var tgt=w[0]<=w[1]?0:1;var box=tgt?c2:c1;box.appendChild(s.h);s.items.forEach(function(i){box.appendChild(i)});
      w[tgt]+=1+s.items.reduce(function(a,i){return a+Math.max(1,Math.round((i.textContent||'').length/120))},0);
    });
    b.appendChild(top);if(map)b.appendChild(map);if(al)b.appendChild(al);b.appendChild(cols);
  }
  var obs=null;
  function watchBody(){
    var b=document.getElementById('body');if(!b||b.__dkw===1)return;b.__dkw=1;
    try{new MutationObserver(function(){
      if(S.tab!=='dash'||!DESK())return;
      var top=b.querySelector(':scope>.dk-top');if(!top)return;
      [].slice.call(b.children).forEach(function(k){
        var c=String(k.className||'');if(/dk-top|dk-al|dk-cols/.test(c))return;
        if(k.previousElementSibling!==top)b.insertBefore(k,top.nextSibling);
      });
    }).observe(b,{childList:true})}catch(e){}
  }
  var _rb=renderBody;
  renderBody=function(){
    var r=_rb.apply(this,arguments);
    try{if(DESK()&&S.tab==='dash'){dash();watchBody()}}catch(e){}
    return r;
  };
  if(typeof S!=='undefined'&&S.shown==='app'){try{renderBody()}catch(e){}}
})();
</script>'''

i = t.rfind('</body>')
new = t[:i] + CSS + '\n' + JS + '\n' + t[i:]
shutil.copy2(P, P + '.bak-desk')
open(P, 'w', encoding='utf-8', newline='').write(new)
print("Tayyor: kompyuter ko'rinishi yangilandi. Brauzerda sahifani yangilang (Ctrl+F5). Telefon ko'rinishi o'zgarmadi.")
