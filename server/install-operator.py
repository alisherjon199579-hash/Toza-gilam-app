#!/usr/bin/env python3
"""Operator lavozimi va 25+ xodimga moslash (Toza CRM, serverda root bilan).
 - Yangi lavozim «Operator»: telefon orqali zakaz oladi, mijozlar bazasini ko'radi, zakazni tahrirlaydi, dostavchiga biriktiradi, bekor qiladi.
   Moliya, xodimlar, narxlar va sozlamalarni ko'rmaydi, to'lov qabul qila olmaydi.
 - Ikki xodim bir vaqtda bir xil zakaz raqamini ololmaydi (server tekshiradi va bo'sh raqamni aytadi).
 - Bitta Wi-Fi'dagi xodimlardan biri parolni ko'p xato kiritsa, boshqalar bloklanib qolmaydi.
 - Xodimlar ro'yxati lavozim bo'yicha guruhlanadi, qidiruv va «Ishda» belgisi bor; bir xil ismli xodim qo'shilmaydi.
Ma'lumotlarga tegmaydi. Zaxira olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))


def sub(t, pairs):
    for o, n in pairs:
        if t.count(o) != 1:
            sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % o.strip()[:70])
        t = t.replace(o, n)
    return t


GUARD = '''def _no_guard(op, path, data, old):  # operator-v1
    """Bir xil raqamli ikkita zakaz bo'lmasin (bir nechta xodim bir vaqtda zakaz qo'shsa ham)."""
    if op == 'delete' or not path.startswith('orders/') or not isinstance(data, dict) or data.get('no') in (None, ''):
        return
    no = str(data['no']).strip()
    if not no.isdigit() or (old and str(old.get('no')) == no):
        return

    def band(n):
        return DB.execute("SELECT 1 FROM docs WHERE json_extract(data,'$.no') IN (?,?) AND coll='orders' AND path<>? LIMIT 1", (n, str(n), path)).fetchone()
    try:
        if not band(int(no)):
            return
        n = int(no) + 1
        while band(n):
            n += 1
    except sqlite3.Error:
        return
    raise Err(400, "№%s raqami band: boshqa xodim oldi. Bo'sh raqam: %d" % (no, n))


def _op_guard(role, op, path, data, old):
    """Operator holatni faqat «Bekor qilindi»ga o'tkaza oladi yoki bekor qilinganini qaytaradi (boshqa bosqichlar alohida ruxsat bilan)."""
    if role != 'operator' or op != 'update' or not path.startswith('orders/') or not isinstance(data, dict) or 'status' not in data or not old:
        return
    a, b = old.get('status'), data['status']
    if a == b or (a, b) in PERM_TRANS or (b == 'cancelled' and a != 'delivered') or a == 'cancelled':
        return
    raise Err(403, "Bu bosqichni o'zgartirishga ruxsat yo'q.")


def check_write('''


def p_server(t):
    return sub(t, [
        ("FLOW = {'washer'", "READ['operator'] = ('staff', 'services', 'orders', 'clients', 'locs', 'tg', 'cfg', 'shift', 'shiftloc', 'car', 'fuel', 'complaint', 'place', 'bonus')  # operator-v1\nFLOW = {'washer'"),
        ("ORDER_KEYS = {'washer'", "ORDER_KEYS = {'operator': {'msgSt'}, 'washer'"),
        ("    'packer': ('pack',),\n}", "    'packer': ('pack',),\n    'operator': ('order_new', 'order_edit', 'client_add', 'loc_send'),\n}"),
        ("            if old.get('pickup') is True and old.get('status') == 'new' and data.get('status', 'new') == 'new':\n                return 'order_pickup'\n",
         "            if old.get('pickup') is True and old.get('status') == 'new' and data.get('status', 'new') == 'new' and not (role == 'operator' and data.get('pickup', True) is True):\n                return 'order_pickup'\n"),
        ("def check_write(", GUARD),
        ("    if role != 'admin' and path.startswith('orders/') and isinstance(data, dict) and ({'assignedTo'", "    _no_guard(op, path, data, old)\n    _op_guard(role, op, path, data, old)\n    if role not in ('admin', 'operator') and path.startswith('orders/') and isinstance(data, dict) and ({'assignedTo'"),
        ("def too_many(ip):\n", "def too_many(ip, n=10):\n"),
        ("    return len(FAILS[ip]) >= 10\n", "    return len(FAILS[ip]) >= n\n"),
        ("                    if too_many(ip):\n                        raise Err(429, \"Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring.\")\n                    login, pw = str(d.get('login', '')).strip().lower(), str(d.get('pass', ''))\n",
         "                    login, pw = str(d.get('login', '')).strip().lower()[:60], str(d.get('pass', ''))\n                    if too_many(ip + '|' + login) or too_many(ip, 50):\n                        raise Err(429, \"Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring.\")\n"),
        ("                    FAILS.setdefault(ip, []).append(time.time())\n                    raise Err(401, \"Login yoki parol noto'g'ri.\")\n",
         "                    for k in (ip, ip + '|' + login):\n                        FAILS.setdefault(k, []).append(time.time())\n                    raise Err(401, \"Login yoki parol noto'g'ri.\")\n"),
        ("GS_ROLE = {'admin': 'Rahbar',", "GS_ROLE = {'admin': 'Rahbar', 'operator': 'Operator',"),
        ("title, roles = \"Olinishi kerak bo'lgan zakaz\", ('courier', 'admin')", "title, roles = \"Olinishi kerak bo'lgan zakaz\", ('courier', 'operator', 'admin')"),
    ])


def p_bot(t):
    return sub(t, [
        ("ROLE = {'admin': 'Rahbar',", "ROLE = {'admin': 'Rahbar', 'operator': 'Operator',  # operator-v1\n       "),
        ("head, roles = 'OLINISHI KERAK', ('courier', 'admin')", "head, roles = 'OLINISHI KERAK', ('courier', 'operator', 'admin')"),
    ])


STAFF = '''function staffHtml(){/* operator-v1 */
  const q=(S.sq||'').trim().toLowerCase(),on=new Set(S.shift.filter(s=>!s.out).map(s=>s.sid)),all=S.staff.filter(x=>!q||String(x.name||'').toLowerCase().includes(q)||String(x.login||'').toLowerCase().includes(q));
  const act=S.staff.filter(x=>x.active!==false),srt=(a,b)=>(a.active===false)-(b.active===false)||String(a.name).localeCompare(String(b.name));
  return `<button class="btn pri wide" data-act="staff" data-id="">+ Xodim qo'shish</button><div class="card" style="margin:12px 0"><div class="row"><span class="grow">Jami ${act.length} ta faol xodim</span><span class="pill p-yes">Ishda: ${act.filter(x=>on.has(x.id)).length}</span></div></div>`
   +(Object.keys(ROLE).map(r=>{const L=all.filter(x=>x.role===r).sort(srt);return L.length?`<h2>${ROLE[r]} · ${L.length}</h2><div class="stack">${L.map(x=>`<button class="card" data-act="staff" data-id="${esc(x.id)}"><div class="row"><span class="name grow">${esc(x.name)}</span>${on.has(x.id)?'<span class="pill p-yes">Ishda</span>':''}<span class="pill r-${esc(x.role)}">${ROLE[x.role]||''}</span></div><div class="meta">Login: ${esc(x.login)}${x.active===false?' · <b>bloklangan</b>':''}</div></button>`).join('')}</div>`:''}).join('')||'<div class="empty">Xodim topilmadi.</div>');
}
'''
HAND = '''  const R=cs.map(x=>({x,c:courierCash(x.id)})).sort((a,b)=>b.c.total-a.c.total||String(a.x.name).localeCompare(String(b.x.name))),W=R.filter(r=>r.c.total>0),Z=R.filter(r=>!(r.c.total>0));
  return `<h2>Dostavchilar qo'lidagi pul</h2>${W.length>1?`<div class="card row" style="margin-bottom:10px"><span class="grow">Jami · ${W.length} ta dostavchi</span><b class="sum neg">${money(W.reduce((a,r)=>a+r.c.total,0))}</b></div>`:''}<div class="stack">${W.map(({x,c})=>`<div class="card stack"><div class="row"><b class="grow">${esc(x.name)}</b><b class="sum neg">${money(c.total)}</b></div><div class="meta">Naqd: ${money(c.cash)} · Karta: ${money(c.card)} · Oxirgi topshirish: ${c.last?when(c.last):"yo'q"}</div><button class="btn pri" data-act="hand" data-id="${esc(x.id)}">Pulni qabul qilish</button></div>`).join('')}${Z.length?`<div class="card"><div class="meta">Qo'lida pul yo'q (${Z.length} ta): ${Z.map(r=>esc(r.x.name)).join(', ')}</div></div>`:''}</div>`;
}
'''


def cut(t, a, b, new):
    if t.count(a) != 1: sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % a[:60])
    i = t.index(a); j = t.find(b, i + len(a))
    if j < 0: sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % b[:60])
    return t[:i] + new + t[j:]


def p_html(t):
    t = cut(t, "function staffHtml(){\n", "/* dostavka-bugun-v1 */", STAFF)
    t = cut(t, "  return `<h2>Dostavchilar qo'lidagi pul</h2>", "function openHand(id){", HAND)
    DF = "packer:['pack']};"
    if t.count(DF) != 2: sys.exit("Mos kelmadi (ruxsatlar) - hech narsa o'zgarmadi.")
    t = t.replace(DF, "packer:['pack'],operator:['order_new','order_edit','client_add','loc_send']};")
    AS = '${couriers().map(x=>`<option value="${esc(x.id)}"'
    if t.count(AS) != 2: sys.exit("Mos kelmadi (biriktirish) - hech narsa o'zgarmadi.")
    t = t.replace(AS + " ${o.assignedTo===x.id?'selected':''}>${esc(x.name)}</option>`)", "${cLoad().map(x=>`<option value=\"${esc(x.id)}\" ${o.assignedTo===x.id?'selected':''}>${esc(x.name)} · ${x.n} ta zakaz</option>`)")
    t = t.replace(AS + ">${esc(x.name)}</option>`)", "${cLoad().map(x=>`<option value=\"${esc(x.id)}\">${esc(x.name)} · ${x.n} ta zakaz</option>`)")
    return sub(t, [
        ("const ROLE={admin:'Rahbar',courier", "const ROLE={admin:'Rahbar',operator:'Operator',courier"),
        (".r-washer{background:", ".r-operator{background:var(--warn-soft,#fef3c7);color:var(--warn,#92400e)} .r-washer{background:"),
        ("const isAdmin=()=>S.me&&S.me.role==='admin';", "const isAdmin=()=>S.me&&S.me.role==='admin';\nconst isOp=()=>!!S.me&&S.me.role==='operator',isDisp=()=>isAdmin()||isOp();/* operator-v1 */\nconst cLoad=()=>{const m={};S.orders.forEach(o=>{if(o.assignedTo&&o.status!=='delivered'&&o.status!=='cancelled')m[o.assignedTo]=(m[o.assignedTo]||0)+1});return couriers().map(x=>({id:x.id,name:x.name,n:m[x.id]||0})).sort((a,b)=>String(a.name).localeCompare(String(b.name)))};"),
        ("const seesMoney=()=>S.me&&(S.me.role==='admin'||", "const seesMoney=()=>S.me&&(isDisp()||"),
        ("(can('client_edit')?['orders','clients']:['orders'])", "(isOp()||can('client_edit')?['orders','clients']:['orders'])"),
        ("S.filter=isAdmin()?'all':'queue'", "S.filter=isDisp()?'all':'queue'"),
        ("chips.unshift(['pickup','Olinishi kerak'],['route','Marshrut'],['late','Kechikkan']);", "chips.unshift(['pickup','Olinishi kerak'],['route','Marshrut'],['late','Kechikkan']);else if(isOp())chips.unshift(['pickup','Olinishi kerak'],['late','Kechikkan']);"),
        ("  }else if(S.tab==='clients'){\n", "  }else if(S.tab==='staff'&&S.staff.length>8){\n    tools=`<div class=\"tools\"><input id=\"sq\" type=\"search\" placeholder=\"Xodim ismi yoki logini\" value=\"${esc(S.sq||'')}\" aria-label=\"Xodim qidirish\"></div>`;\n  }else if(S.tab==='clients'){\n"),
        ("  else if(t.id==='cq'){S.cq=t.value;renderBody()}", "  else if(t.id==='cq'){S.cq=t.value;renderBody()}\n  else if(t.id==='sq'){S.sq=t.value;renderBody()}"),
        ("canLoc=isAdmin()||S.me.role==='courier',", "canLoc=isDisp()||S.me.role==='courier',"),
        ("${isAdmin()&&o.status!=='cancelled'&&o.status!=='delivered'?`<div class=\"card stack\"", "${isDisp()&&o.status!=='cancelled'&&o.status!=='delivered'?`<div class=\"card stack\""),
        ("    isAdmin()&&o.status==='cancelled'?`", "    (isAdmin()||isOp()&&can('order_edit'))&&o.status==='cancelled'?`"),
        ("    isAdmin()&&o.status!=='cancelled'&&o.status!=='delivered'?`<button class=\"btn bad\"", "    (isAdmin()||isOp()&&can('order_edit'))&&o.status!=='cancelled'&&o.status!=='delivered'?`<button class=\"btn bad\""),
        ("pk:o?!!o.pk:(isAdmin()||", "pk:o?!!o.pk:(isDisp()||"),
        ("const pickBox=!o&&isAdmin()?", "const pickBox=!o&&isDisp()?"),
        ("${isAdmin()&&!o?`<label class=\"f\">Dostavchi (ixtiyoriy)", "${isDisp()&&!o?`<label class=\"f\">Dostavchi (ixtiyoriy)"),
        ("return v&&x&&S.me.role==='admin'?{assignedTo:v", "return v&&x&&isDisp()?{assignedTo:v"),
        ("log:[{t,by:S.me.name,st:'new'}],...(()=>", "log:[{t,by:S.me.name,byId:S.me.id,st:'new'}],...(()=>"),
        ("nextNo=lastO?(+lastO.no||0)+1:'';", "nextNo=lastO?(()=>{const u=new Set(S.orders.map(x=>+x.no));let n=(+lastO.no||0)+1;while(u.has(n))n++;return n})():'';"),
        ("autoChek(eid,{pickup:false,items,total})}else btn.disabled=false;", "autoChek(eid,{pickup:false,items,total})}else{btn.disabled=false;const mm=/Bo'sh raqam: (\\d+)/.exec(($('#toast')||{}).textContent||'');if(mm&&$('#of-no')){$('#of-no').value=mm[1];err.textContent=`№${no} raqamini hozirgina boshqa xodim oldi. Yangi raqam qo'yildi: №${mm[1]}. Yana «Saqlash»ni bosing.`}}"),
        ("  if(!x&&pass.length<4){", "  if(active&&S.staff.some(s=>s.id!==F.id&&s.active!==false&&String(s.name||'').trim().toLowerCase()===name.toLowerCase())){err.textContent=\"Bunday ismli xodim bor. Hisobotda adashmaslik uchun familiyasini ham yozing.\";return}\n  if(!x&&pass.length<4){"),
        ("staffHtml=function(){return rateHtml()+_sh4()};", "staffHtml=function(){return _sh4()+(S.sq?'':'<div style=\"margin-top:20px\">'+rateHtml()+'</div>')};"),
        ("<h2>Xodimlar ro'yxati</h2>", ""),
        ("S.me.role==='admin'||document.getElementById('tayyorBtn'))return;", "S.me.role==='admin'||S.me.role==='operator'||document.getElementById('tayyorBtn'))return;"),
        ("if(p)return r==='courier'||r==='admin'?", "if(p)return r==='courier'||r==='operator'||r==='admin'?"),
        ("colors=['#2563eb','#dc2626','#16a34a','#d97706','#7c3aed'];", "colors=['#2563eb','#dc2626','#16a34a','#d97706','#7c3aed','#0891b2','#be185d','#4d7c0f','#7c2d12','#1e3a8a','#c026d3','#0f766e'];"),
        ("'Qadoqlovchi':'packer'};\n", "'Qadoqlovchi':'packer','Operator':'operator'};\n"),
        ("  function allowed(){try{if(", "  function allowed(){try{if(typeof isOp==='function'&&isOp())return false;if("),
    ])


def main():
    fn = {'server.py': p_server, 'bot.py': p_bot, 'index.html': p_html}
    F = {n: os.path.join(D, n) for n in fn}
    src = {n: open(p, encoding='utf-8', newline='').read() for n, p in F.items()}
    if any('operator-v1' in x for x in src.values()):
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    new = {n: fn[n](src[n]) for n in fn}
    for n in ('server.py', 'bot.py'):
        try: compile(new[n], n, 'exec')
        except SyntaxError as e: sys.exit("Xato (%s) - hech narsa o'zgarmadi." % e)
    st = '.bak-op-' + time.strftime('%Y%m%d%H%M%S')
    for p in F.values(): shutil.copy2(p, p + st)
    def back():
        for p in F.values(): shutil.copy2(p + st, p)
    try:
        for n, p in F.items():
            with open(p, 'w', encoding='utf-8', newline='') as f: f.write(new[n])
    except Exception as e:
        back(); sys.exit("Yozib bo'lmadi, qaytarildi: %r" % (e,))
    if TEST: print('TEST: yozildi.'); return
    subprocess.run(['systemctl', 'restart', 'gilam-crm'], check=False); ok = False
    for _ in range(20):
        time.sleep(1)
        try: ok = urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=3).status == 200
        except Exception: ok = False
        if ok: break
    if not ok:
        back(); subprocess.run(['systemctl', 'restart', 'gilam-crm'], check=False); sys.exit("Server ko'tarilmadi, eski holat qaytarildi.")
    print("Tayyor. CRM'ni yopib qayta oching: Xodimlar > Xodim qo'shish > Operator.")


if __name__ == '__main__':
    main()
