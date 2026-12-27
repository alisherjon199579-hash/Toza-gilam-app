#!/usr/bin/env python3
"""Zakazga rasm (shikast/dog' dalili) va «Yo'lga chiqdim» (mijozga xabar) + qarz tuzatishi (Toza CRM, serverda root bilan):
 - Zakaz oynasida «📷 Rasmlar»: telefon kamerasidan rasm qo'shiladi (rahbar o'chira oladi). Rasmlar faylda saqlanadi, baza og'irlashmaydi.
 - Dostavchi «🚚 Yo'lga chiqdim» bosadi: mijoz Telegram botga ulangan bo'lsa, unga xabar ketadi; zakazda «Yo'lda» belgisi ko'rinadi.
 - Tuzatish: dostavchi qarzga yetkazganda server qarz yozuvini rad etardi, endi qabul qiladi.
Server (server.py, bot.py) va index.html o'zgaradi; zaxira olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html'); SP = os.path.join(D, 'server.py'); BP = os.path.join(D, 'bot.py')

SRV_FUNCS = r'''# ---- yolda-v1: zakaz rasmlari ----
def _photo_dir(oid):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_~:@+-]{1,80}', oid or ''):
        raise Err(400, "Zakaz noto'g'ri.")
    return os.path.join(DATA, 'photos', oid)


def _photo_post(h, d):
    import base64, re
    me, s = h.auth()
    if not me:
        raise Err(401, 'Tizimga kiring.')
    oid = str(d.get('oid') or '')
    path = 'orders/' + oid
    _photo_dir(oid)
    o = get_doc(path)
    if not o:
        raise Err(404, 'Zakaz topilmadi.')
    ph = list(o.get('ph') or [])
    if d.get('del'):
        if (s or {}).get('role') != 'admin':
            raise Err(403, "Ruxsat yo'q.")
        f = str(d['del'])
        if not re.fullmatch(r'\d{10,16}\.jpg', f):
            raise Err(400, "Rasm noto'g'ri.")
        new = [x for x in ph if x.get('f') != f]
        if len(new) != len(ph):
            try:
                os.remove(os.path.join(_photo_dir(oid), f))
            except OSError:
                pass
            o['ph'] = new
            put_doc(path, o)
        return h.send(200, {'ok': True})
    if len(ph) >= 8:
        raise Err(400, "Bitta zakazga 8 tadan ko'p rasm qo'shib bo'lmaydi.")
    m = re.match(r'data:image/jpeg;base64,([A-Za-z0-9+/=]+)$', str(d.get('img') or ''))
    if not m:
        raise Err(400, "Rasm noto'g'ri.")
    raw = base64.b64decode(m.group(1))
    if len(raw) > 900 * 1024 or raw[:3] != b'\xff\xd8\xff':
        raise Err(400, "Rasm noto'g'ri yoki juda katta.")
    dd = _photo_dir(oid)
    os.makedirs(dd, exist_ok=True)
    now = int(time.time() * 1000)
    f = '%d.jpg' % now
    with open(os.path.join(dd, f), 'wb') as fh:
        fh.write(raw)
    item = {'f': f, 't': now, 'by': (s or {}).get('name') or '', 'note': str(d.get('note') or '')[:120]}
    o['ph'] = ph + [item]
    put_doc(path, o)
    return h.send(200, {'ok': True, 'item': item})


def _photo_get(h, u):
    import re
    from urllib.parse import parse_qs
    with LOCK:
        me, s = h.auth()
    if not me:
        return h.send(401, {'error': 'Tizimga kiring.'})
    q = parse_qs(u.query)
    f = (q.get('f') or [''])[0]
    try:
        p = os.path.join(_photo_dir((q.get('o') or [''])[0]), f)
    except Err:
        return h.send(400, {'error': "Noto'g'ri."})
    if not re.fullmatch(r'\d{10,16}\.jpg', f) or not os.path.isfile(p):
        return h.send(404, {'error': 'Topilmadi.'})
    with open(p, 'rb') as fh:
        return h.send(200, fh.read(), 'image/jpeg', [('Cache-Control', 'private, max-age=86400')])


'''
SP_PATCH = [
 ("PAY_KEYS = {'pays', 'col', 'paid', 'paidAt', 'paidSum', 'kassa', 'collectedBy', 'collectedByName'}",
  "PAY_KEYS = {'pays', 'col', 'paid', 'paidAt', 'paidSum', 'kassa', 'collectedBy', 'collectedByName', 'debt'}"),
 ("'courier': {'status', 'log', 'msgSt'}}", "'courier': {'status', 'log', 'msgSt', 'onway'}}"),
 ("# ---- ilova: dostavchik joylashuvi (app-loc) ----", SRV_FUNCS + "# ---- ilova: dostavchik joylashuvi (app-loc) ----"),
 ("            with LOCK:\n                if u.path == '/api/app/loc':\n",
  "            if u.path == '/api/photo':\n                return _photo_get(self, u)\n            with LOCK:\n                if u.path == '/api/app/loc':\n"),
 ("            with LOCK:\n                if u.path == '/api/login':\n",
  "            with LOCK:\n                if u.path == '/api/photo':\n                    return _photo_post(self, d)\n                if u.path == '/api/login':\n"),
 ("                    if seg[0] == 'orders' and op != 'delete':\n                        push_event(old, new, me)\n",
  "                    if seg[0] == 'orders' and op == 'update' and data.get('onway') and not (old or {}).get('onway'):\n                        BOT.onway(path)\n                    if seg[0] == 'orders' and op != 'delete':\n                        push_event(old, new, me)\n"),
]
BP_PATCH = [
 ("    def complaint(self, c):",
  "    def onway(self, path):\n        if self.token():\n            self.q.put(('onway', path, None))\n\n    def complaint(self, c):"),
 ("        elif kind == 'text':\n",
  "        elif kind == 'onway':\n"
  "            with self.s.LOCK:\n                o = self.s.get_doc(job[1])\n"
  "            if not o or o.get('status') in ('delivered', 'cancelled'):\n                return\n"
  "            chat = self.chat_for(o.get('phone')) or o.get('tgChat')\n"
  "            if not chat:\n                return\n"
  "            nm = (o.get('onway') or {}).get('name') or 'Dostavchimiz'\n"
  "            if o.get('pickup') is True:\n"
  "                txt = \"🚚 №%s: %s gilamingizni olib ketgani yo'lga chiqdi. Tez orada yetib boradi. Iltimos, telefoningiz yoningizda bo'lsin.\" % (o.get('no'), nm)\n"
  "            else:\n"
  "                txt = \"🚚 №%s: %s zakazingizni yetkazib berish uchun yo'lga chiqdi. Tez orada yetib boradi. Iltimos, telefoningiz yoningizda bo'lsin.\" % (o.get('no'), nm)\n"
  "            call(tok, 'sendMessage', {'chat_id': chat, 'text': txt})\n"
  "        elif kind == 'text':\n"),
]
JS = r'''<script id="yolda-js">
/* yolda-v1 */
const _sbY=srBanner;srBanner=function(o){return _sbY(o)+(o.onway&&o.status!=='delivered'&&o.status!=='cancelled'?`<div class="pill p-yes" style="display:block;margin:6px 0;font-weight:700">🚚 Yo'lda: ${esc(o.onway.name||'')} · ${when(o.onway.t)}</div>`:'')};
function phBox(o){const L=o.ph||[],isA=isAdmin();
  return `<details class="card" style="margin:8px 0"${L.length?' open':''}><summary><b>📷 Rasmlar (${L.length})</b> <span class="meta">shikast, dog' va h.k.</span></summary>
   ${L.length?`<div class="row" style="flex-wrap:wrap;gap:8px;margin-top:8px">${L.map(x=>`<div style="width:30%;min-width:90px"><a href="/api/photo?o=${encodeURIComponent(o.id)}&f=${esc(x.f)}" target="_blank" rel="noopener"><img src="/api/photo?o=${encodeURIComponent(o.id)}&f=${esc(x.f)}" alt="" style="width:100%;border-radius:10px;display:block"></a><div class="meta">${esc(x.by||'')} · ${when(x.t)}${x.note?' · '+esc(x.note):''}</div>${isA?`<button class="btn sm bad" data-act="phdel" data-f="${esc(x.f)}">O'chirish</button>`:''}</div>`).join('')}</div>`:''}
   ${L.length<8?`<div style="margin-top:8px"><input id="ph-note" placeholder="Izoh (masalan: chap burchakda dog')" style="margin-bottom:6px"><label class="btn pri" style="display:block;text-align:center">📷 Rasm qo'shish<input type="file" id="ph-in" accept="image/*" capture="environment" hidden></label></div>`:''}</details>`}
function phShrink(file){return new Promise((ok,no)=>{const rd=new FileReader();rd.onerror=no;rd.onload=()=>{const im=new Image();im.onerror=no;im.onload=()=>{const m=1000,k=Math.min(1,m/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=Math.max(1,Math.round(im.width*k));c.height=Math.max(1,Math.round(im.height*k));c.getContext('2d').drawImage(im,0,0,c.width,c.height);ok(c.toDataURL('image/jpeg',0.6))};im.src=rd.result};rd.readAsDataURL(file)})}
async function phPost(body){const r=await fetch('/api/photo',{method:'POST',headers:{'X-CRM':'1','Content-Type':'application/json'},body:JSON.stringify(body)});let j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||"Saqlab bo'lmadi");return j}
document.addEventListener('change',async e=>{const t=e.target;if(!t||t.id!=='ph-in'||!t.files||!t.files[0])return;
  const o=S.orders.find(x=>x.id===F.id);if(!o)return;toast('Rasm yuklanmoqda...',4000);
  try{const img=await phShrink(t.files[0]);const j=await phPost({oid:o.id,img,note:(($('#ph-note')||{}).value||'').trim()});o.ph=[...(o.ph||[]),j.item];toast('Rasm saqlandi');openOrder(o.id)}catch(er){toast(er.message||"Rasm yuklanmadi")}});
document.addEventListener('click',async e=>{const b=e.target.closest&&e.target.closest('[data-act="onway"],[data-act="phdel"]');if(!b)return;
  const o=S.orders.find(x=>x.id===F.id);if(!o)return;
  if(b.dataset.act==='phdel'){if(!confirm("Rasm o'chirilsinmi?"))return;try{await phPost({oid:o.id,del:b.dataset.f});o.ph=(o.ph||[]).filter(x=>x.f!==b.dataset.f);openOrder(o.id)}catch(er){toast(er.message)}return}
  b.disabled=true;const on={t:Date.now(),by:S.me.id,name:S.me.name};
  if(await save(db.doc('orders/'+o.id).update({onway:on}),botCfg()&&linked(o)?"Mijozga Telegramdan xabar ketdi":"Yo'lda deb belgilandi. Mijoz botga ulanmagan, qo'ng'iroq qiling.")){o.onway=on;openOrder(o.id)}else b.disabled=false});
</script>'''
HP = [
 ('const body=`${srBanner(o)}<div class="row"><span class="pill st-${esc(o.status)}">', 'const body=`${srBanner(o)}${phBox(o)}<div class="row"><span class="pill st-${esc(o.status)}">'),
 ("const foot=[isPick(o)&&can('order_pickup')?",
  "const foot=[(o.status==='packed'||isPick(o))&&!o.onway&&o.status!=='cancelled'&&(can('deliver')||can('order_pickup'))?`<button class=\"btn grow\" data-act=\"onway\">🚚 Yo'lga chiqdim (mijozga xabar)</button>`:'',isPick(o)&&can('order_pickup')?"),
]

def main():
    h = open(IP, encoding='utf-8', newline='').read()
    if 'yolda-v1' in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    if 'srochni-v3' not in h: sys.exit("Avval install-srochni3.py kerak - hech narsa o'zgarmadi.")
    s = open(SP, encoding='utf-8').read(); b = open(BP, encoding='utf-8').read()
    for src, P, nm in ((h, HP, 'index.html'), (s, SP_PATCH, 'server.py'), (b, BP_PATCH, 'bot.py')):
        for o, _ in P:
            if src.count(o) != 1: sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi: %s" % (nm, o[:60]))
    for o, n in HP: h = h.replace(o, n)
    for o, n in SP_PATCH: s = s.replace(o, n)
    for o, n in BP_PATCH: b = b.replace(o, n)
    i = h.rfind('</body>')
    if i < 0: sys.exit("Mos kelmadi (</body>) - hech narsa o'zgarmadi.")
    h = h[:i] + JS + '\n' + h[i:]
    st = time.strftime('%Y%m%d%H%M%S')
    for p in (IP, SP, BP): shutil.copy2(p, p + '.bak-yo-' + st)
    open(IP, 'w', encoding='utf-8', newline='').write(h)
    open(SP, 'w', encoding='utf-8').write(s); open(BP, 'w', encoding='utf-8').write(b)
    if TEST:
        for p in (SP, BP):
            import py_compile; py_compile.compile(p, doraise=True)
        print('TEST: yozildi.'); return
    try:
        import py_compile
        for p in (SP, BP): py_compile.compile(p, doraise=True)
        ok = False
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        for _ in range(12):
            time.sleep(1)
            try:
                if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200: ok = True; break
            except Exception: pass
    except Exception as e:
        ok = False; print('Xato:', e)
    if ok:
        print("Tayyor. CRM sahifasini yangilang (ilovani yopib qayta oching).")
        print("Zakaz oynasida «📷 Rasmlar» va dostavchida «🚚 Yo'lga chiqdim» tugmasi paydo bo'ladi.")
    else:
        for p in (IP, SP, BP): shutil.copy2(p + '.bak-yo-' + st, p)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        sys.exit("Ishlamadi - eski holatga qaytarildi.")
main()
