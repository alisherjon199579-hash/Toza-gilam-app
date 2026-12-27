#!/usr/bin/env python3
"""Srochni (shoshilinch) narxlar va «biz olib ketamiz» qo'shimchasi (Toza CRM, serverda root bilan):
 - Zakaz formasida «⚡ Srochni» va «🚚 Biz olib ketamiz» belgilari; narx o'zi hisoblanadi
   (gilam: oddiy 12 000, srochni 14 000, olib ketsak yana +2 000; boshqa xizmatlar srochniga +10 000).
 - «Narxlar» bo'limida har bir xizmat uchun srochni narx va olib ketish qo'shimchasini o'zgartirish mumkin.
 - Zakaz kartasida «⚡ Srochni» belgisi. Mijozlar ilovasidan kelgan srochni zakaz belgisi bilan keladi.
Faqat index.html va app_order.py o'zgaradi; zaxira nusxa olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request

D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html'); AP = os.path.join(D, 'app_order.py')

JS = r'''<script id="srochni-js">
/* srochni-v1 */
const isM2=s=>s.unit==='m2';
const fastOf=s=>s.fast>0?s.fast:s.price+(isM2(s)?2000:10000);
const pkOf=s=>(s.pk!=null&&s.pk!=='')?+s.pk:(isM2(s)?2000:0);
const ePr=s=>(F&&F.fast?fastOf(s):s.price)+(F&&F.pk?pkOf(s):0);
function smeta(s){const p=ePr(s),tag=(F&&F.fast?'srochni':'')+(F&&F.fast&&F.pk?' + ':'')+(F&&F.pk?'olib ketish':'');
  return (isM2(s)?money(p)+" / m² · sonini yozing, o'lchami sexda kiritiladi":money(p))+(tag?` <b style="color:var(--accent,#0a7)">(${tag})</b>`:'')}
function optBoxes(o){const st='display:flex;gap:10px;align-items:center;font-weight:600';
  return `<label style="${st}"><input type="checkbox" id="of-fast" ${F.fast?'checked':''} style="width:24px;height:24px;min-height:0;flex:none;padding:0"> ⚡ Srochni (2 kunda tayyor)</label>`
   +`<label style="${st}"><input type="checkbox" id="of-pk" ${F.pk?'checked':''} style="width:24px;height:24px;min-height:0;flex:none;padding:0"> 🚚 Kuryer uydan yig'ishtirib olib, yuvib qaytib tashlab bersin (gilamga qo'shimcha)</label>`}
function srRefresh(){try{for(const s of svcSorted()){const e=document.getElementById('sm-'+s.id);if(e)e.innerHTML=smeta(s)}updTotal()}catch(e){}}
document.addEventListener('change',e=>{const t=e.target;if(!t||!t.id||typeof F==='undefined'||!F)return;
  if(t.id==='of-fast'){F.fast=t.checked;srRefresh()}
  else if(t.id==='of-pk'){F.pk=t.checked;srRefresh()}
  else if(t.id==='of-pick'){F.pk=t.checked;const k=document.getElementById('of-pk');if(k)k.checked=t.checked;srRefresh()}},true);
</script>'''

PATCHES = [
 # 1) hisob-kitob
 ("const area=r2(sz.reduce((a,r)=>a+r[0]*r[1],0));items.push({sid:s.id,name:s.name,unit:'m2',price:s.price,count:c,qty:area,sizes:sz,sum:Math.round(area*s.price)})}",
  "const area=r2(sz.reduce((a,r)=>a+r[0]*r[1],0)),pr=ePr(s);items.push({sid:s.id,name:s.name,unit:'m2',price:pr,count:c,qty:area,sizes:sz,sum:Math.round(area*pr)})}"),
 ("else{const q=F.qty[s.id]|0;if(q>0)items.push({sid:s.id,name:s.name,unit:'dona',price:s.price,qty:q,sum:q*s.price})}",
  "else{const q=F.qty[s.id]|0,pr=ePr(s);if(q>0)items.push({sid:s.id,name:s.name,unit:'dona',price:pr,qty:q,sum:q*pr})}"),
 # 2) forma holati
 ("F={id:o?o.id:null,qty:{},keep:{},pick:isPick(o)};",
  "F={id:o?o.id:null,qty:{},keep:{},pick:isPick(o),fast:!!(o&&o.fast),pk:o?!!o.pk:(isAdmin()||S.me.role==='courier')};"),
 # 3) xizmat satri narxi
 ("""<div class="meta">${s.unit==='m2'?money(s.price)+" / m² · sonini yozing, o'lchami sexda kiritiladi":money(s.price)}</div>""",
  """<div class="meta" id="sm-${esc(s.id)}">${smeta(s)}</div>"""),
 # 4) belgilar
 ("${lastNote}${pickBox}", "${lastNote}${pickBox}${optBoxes(o)}"),
 # 5) saqlash
 ("items,total,...(F.pick?{pickup:false", "items,total,fast:!!F.fast,pk:!!F.pk,...(F.pick?{pickup:false"),
 ("items,total,...(dpc?{disc:dpc", "items,total,fast:!!F.fast,pk:!!F.pk,...(dpc?{disc:dpc"),
 # 6) belgi
 ("""${isPick(o)?'<span class="pill p-wait">Olinishi kerak</span>':''}${pend(o)""",
  """${o.fast?'<span class="pill p-wait">⚡ Srochni</span>':''}${isPick(o)?'<span class="pill p-wait">Olinishi kerak</span>':''}${pend(o)"""),
 ("showSheet('order',`Zakaz №${esc(o.no)}`,body,foot);", "showSheet('order',`Zakaz №${esc(o.no)}${o.fast?' ⚡ SROCHNI':''}`,body,foot);"),
 # 7) Narxlar bo'limi
 ("""<span class="sum">${money(s.price)}${s.unit==='m2'?' / m²':''}</span></div></button>""",
  """<span class="sum">${money(s.price)}${s.unit==='m2'?' / m²':''}</span></div><div class="meta">⚡ Srochni ${money(fastOf(s))}${pkOf(s)?' · olib ketsak +'+money(pkOf(s)):''}</div></button>"""),
 ("""<label class="f">Narxi, so'm<input id="pf-price" inputmode="numeric" value="${esc(s?s.price:'')}"></label>""",
  """<label class="f">Narxi, so'm<input id="pf-price" inputmode="numeric" value="${esc(s?s.price:'')}"></label><label class="f">⚡ Srochni narxi, so'm<input id="pf-fast" inputmode="numeric" value="${esc(s?fastOf(s):'')}"></label><label class="f">🚚 Biz olib ketsak qo'shimcha, so'm (gilamga 1 m² uchun)<input id="pf-pk" inputmode="numeric" value="${esc(s?pkOf(s):'')}"></label>"""),
 ("ref.set({name,price,unit,order:s?s.order||0:",
  "ref.set({name,price,unit,fast:Math.round(num(($('#pf-fast').value||'').replace(/\\s/g,'')))||0,pk:Math.round(num(($('#pf-pk').value||'').replace(/\\s/g,'')))||0,order:s?s.order||0:"),
]

SRV_OLD = "        if pct:\n            extra.update(disc=pct, discM=1)\n        key = secrets.token_urlsafe(18)\n"
SRV_NEW = ("        if pct:\n            extra.update(disc=pct, discM=1)\n"
           "        if d.get('fast'):\n            extra['fast'] = True\n            note += '. SROCHNI (2 kunda tayyor)'\n"
           "        extra['pk'] = bool(d.get('pk', 1))\n"
           "        key = secrets.token_urlsafe(18)\n")

def main():
    h = open(IP, encoding='utf-8', newline='').read()
    if 'srochni-v1' in h:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    for old, _ in PATCHES:
        if h.count(old) != (2 if 'Olinishi kerak' in old else 1):
            sys.exit("Mos kelmadi (index.html) - hech narsa o'zgarmadi: " + old[:50])
    a = open(AP, encoding='utf-8').read() if os.path.exists(AP) else ''
    srv = SRV_OLD in a and a.count(SRV_OLD) == 1
    if not srv and 'extra[\'pk\']' not in a and not TEST:
        sys.exit("Mos kelmadi (app_order.py) - hech narsa o'zgarmadi.")
    for old, new in PATCHES:
        h = h.replace(old, new)
    i = h.rfind('</body>')
    if i < 0:
        sys.exit("Mos kelmadi (</body>) - hech narsa o'zgarmadi.")
    h = h[:i] + JS + '\n' + h[i:]
    st = time.strftime('%Y%m%d%H%M%S')
    shutil.copy2(IP, IP + '.bak-sr-' + st)
    if srv:
        shutil.copy2(AP, AP + '.bak-sr-' + st)
    open(IP, 'w', encoding='utf-8', newline='').write(h)
    if srv:
        open(AP, 'w', encoding='utf-8').write(a.replace(SRV_OLD, SRV_NEW))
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
        print("Tayyor. CRM sahifasini yangilang (telefonda ilovani yopib qayta oching).")
        print("«Narxlar» bo'limida har bir xizmatda srochni narx va olib ketish qo'shimchasi ko'rinadi, o'zgartirish mumkin.")
    else:
        shutil.copy2(IP + '.bak-sr-' + st, IP)
        if srv: shutil.copy2(AP + '.bak-sr-' + st, AP)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        print("Xato: CRM ishga tushmadi, eski fayllar qaytarildi.")

main()
