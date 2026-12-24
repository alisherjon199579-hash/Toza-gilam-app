#!/usr/bin/env python3
"""Toza Gilam CRM: xodim ruxsatlari (galochkalar) to'liq ishlasin.

Muammo: rahbar galochka qo'yib «Saqlash»ni bossa, server ruxsatni qabul qilardi, lekin xodimning
ekranida tugmalar lavozimiga qarab chiqardi (galochkaga qaramasdi).
Endi xodim ekrani galochkalarga qarab o'zgaradi:
  - Yuvishni boshlash / Yuvildi / Qadoqlandi / Yetkazildi tugmalari va «Mening navbatim» ro'yxati;
  - «Yangi zakaz» tugmasi (yangi zakaz qo'shish ruxsati bo'lsa);
  - «Olib ketdim» (olinishi kerak zakaz), «Tahrirlash» va «O'chirish» tugmalari;
  - «Mijozlar» bo'limi (mijozni tahrirlash ruxsati bo'lsa), «+ Mijoz» va mijozni o'chirish;
  - Joylashuvini yuborish tugmasi.
Galochka bosilmagan xodimda eski tartib (lavozimiga qarab) o'zgarmaydi. Rahbarga hech narsa o'zgarmaydi.
Server ham yangilanadi: mijozni tahrirlash ruxsati bor xodimga mijozlar ro'yxati yuboriladi;
«Yetkazildi» ruxsati bor xodim (dostavchi bo'lmasa ham) to'lovni yozib zakazni yetkaza oladi.

Ishga tushirish (serverda, root):  curl -fsSL <raw manzil> | python3 -
Avval zaxira oladi (index.html.bak-p2-*, server.py.bak-p2-*). Server ishga tushmasa, eski fayllarni qaytaradi.
"""
import os, py_compile, re, shutil, subprocess, sys, time, urllib.request

D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087')
TEST = bool(os.environ.get('GILAM_TEST'))
MARK = '/* perms-fix v1 */'

CAN = MARK + r'''
const PERM_DEF2={courier:['order_new','order_pickup','deliver','client_add','loc_send'],washer:['wash_start','wash_done'],packer:['pack']};
function can(k){const m=S.me;if(!m)return false;if(m.role==='admin')return true;const p=m.perms;
  if(p&&Object.prototype.hasOwnProperty.call(p,k))return !!p[k];return (PERM_DEF2[m.role]||[]).indexOf(k)>=0}
function nextActions(o){
  const a=[];if(isPick(o))return a;
  if(o.status==='new'&&can('wash_start'))a.push(['washing','Yuvishga olish']);
  if(o.status==='washing'&&can('wash_done'))a.push(['washed','Yuvildi']);
  if(o.status==='washed'&&can('pack'))a.push(['packed','Qadoqlandi']);
  if(o.status==='packed'&&can('deliver'))a.push(['delivered','Yetkazildi']);
  return a;
}
'''

# (eski, yangi) - har biri index.html'da aynan 1 marta
EDITS = [
    ("const queueSt=()=>S.me.role==='washer'?['new','washing']:S.me.role==='courier'?['packed']:['washed'];",
     "const queueSt=()=>{if(S.me.role==='admin')return['washed'];const q=[];if(can('wash_start'))q.push('new');if(can('wash_done'))q.push('washing');if(can('pack'))q.push('washed');if(can('deliver'))q.push('packed');return q};"),
    ("'Yuvilmagan zakazlar · '+S.orders.filter(o=>(o.status==='new'||o.status==='washing')&&!isPick(o)).length",
     "(queueSt().length>2?'Mening navbatim':'Yuvilmagan zakazlar')+' · '+S.orders.filter(o=>queueSt().includes(o.status)&&!isPick(o)).length"),
    ("&&(isAdmin()||S.me.role==='courier'));fab.classList", "&&can('order_new'));fab.classList"),
    ("if(S.me.role!=='washer'||isPick(o))return '';\n  const a=nextActions(o)[0];if(!a)return '';",
     "if(isAdmin()||isPick(o))return '';\n  const a=nextActions(o).filter(x=>x[0]!=='delivered')[0];if(!a)return '';"),
    ("isPick(o)&&(isAdmin()||S.me.role==='courier')?", "isPick(o)&&can('order_pickup')?"),
    ("isAdmin()?`<button class=\"btn\" data-act=\"editorder\">", "can('order_edit')?`<button class=\"btn\" data-act=\"editorder\">"),
    ("isAdmin()?`<button class=\"btn bad\" data-act=\"delorder\"", "can('order_delete')?`<button class=\"btn bad\" data-act=\"delorder\""),
    ("canMeasure=(isAdmin()||S.me.role==='washer')&&", "canMeasure=(isAdmin()||S.me.role==='washer'||can('order_edit'))&&"),
    ("if(ok){await save(db.doc('clients/'+key).set({name,phone,address,updatedAt:t}));",
     "if(ok){if(can('client_add'))await save(db.doc('clients/'+key).set({name,phone,address,updatedAt:t}));"),
    ("function tabsFor(){return isAdmin()?['dash','orders','clients','fin','staff','prices','set']:['orders']}",
     "function tabsFor(){return isAdmin()?['dash','orders','clients','fin','staff','prices','set']:(can('client_edit')?['orders','clients']:['orders'])}"),
    ("<button class=\"btn\" data-act=\"newclient\">+ Mijoz</button>",
     "${can('client_add')?`<button class=\"btn\" data-act=\"newclient\">+ Mijoz</button>`:''}"),
    ("`<button class=\"btn pri grow\" data-act=\"orderfor\">Shu mijozga zakaz</button><button class=\"btn bad\" data-act=\"delclient\" data-sure=\"0\">O'chirish</button>`",
     "`${can('order_new')?`<button class=\"btn pri grow\" data-act=\"orderfor\">Shu mijozga zakaz</button>`:''}${can('client_edit')?`<button class=\"btn bad\" data-act=\"delclient\" data-sure=\"0\">O'chirish</button>`:''}`"),
    ("function allowed(){return role==='courier'}",
     "function allowed(){try{if(S&&S.me&&S.me.role!=='admin'&&typeof can==='function')return can('loc_send')}catch(e){}return role==='courier'}"),
]
NA_RE = re.compile(r"function nextActions\(o\)\{\n.*?\n\}\n", re.S)

SRV_OLD = "colls = READ.get(role, ())\n"
SRV_NEW = ("colls = READ.get(role, ())\n"
           "                    if role != 'admin' and 'clients' not in colls and _perm_val(me, role, 'client_edit'):\n"
           "                        colls = colls + ('clients',)\n")
PAY_OLD = "if (role != 'courier' or op != 'update' or old is None or old.get('status') != 'packed'"
PAY_NEW = "if ((role != 'courier' and not _perm_val(me, role, 'deliver')) or op != 'update' or old is None or old.get('status') != 'packed'"


def main():
    hp = os.path.join(D, 'index.html')
    sp = os.path.join(D, 'server.py')
    h = open(hp, encoding='utf-8', newline='').read()
    s = open(sp, encoding='utf-8', newline='').read()
    if MARK in h:
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    if 'def _perm_val(' not in s:
        sys.exit("Mos kelmadi (serverda ruxsatlar bloki yo'q) - hech narsa o'zgarmadi.")
    new_h = h
    for old, new in EDITS:
        n = new_h.count(old)
        if n != 1:
            sys.exit("Mos kelmadi (%r: %d ta) - hech narsa o'zgarmadi." % (old[:60], n))
        new_h = new_h.replace(old, new)
    if len(NA_RE.findall(new_h)) != 1:
        sys.exit("Mos kelmadi (nextActions) - hech narsa o'zgarmadi.")
    new_h = NA_RE.sub(lambda m: CAN, new_h, count=1)
    if s.count(SRV_OLD) != 1:
        sys.exit("Mos kelmadi (server sync) - hech narsa o'zgarmadi.")
    new_s = s.replace(SRV_OLD, SRV_NEW)
    if new_s.count(PAY_OLD) != 1:
        sys.exit("Mos kelmadi (to'lov tekshiruvi) - hech narsa o'zgarmadi.")
    new_s = new_s.replace(PAY_OLD, PAY_NEW)
    tmp = sp + '.p2tmp.py'
    open(tmp, 'w', encoding='utf-8', newline='').write(new_s)
    try:
        py_compile.compile(tmp, doraise=True)
    except Exception as e:
        os.remove(tmp)
        sys.exit("Server kodi tekshiruvdan o'tmadi (%s) - hech narsa o'zgarmadi." % e)
    os.remove(tmp)

    stamp = time.strftime('%m%d-%H%M%S')
    shutil.copy2(hp, hp + '.bak-p2-' + stamp)
    shutil.copy2(sp, sp + '.bak-p2-' + stamp)
    open(hp, 'w', encoding='utf-8', newline='').write(new_h)
    open(sp, 'w', encoding='utf-8', newline='').write(new_s)
    if TEST:
        print('TEST: fayllar yozildi.')
        return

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
        print("Tayyor: ruxsatlar endi xodim ekranida ishlaydi. CRM sahifasini yangilang (Ctrl+F5).")
    else:
        shutil.copy2(hp + '.bak-p2-' + stamp, hp)
        shutil.copy2(sp + '.bak-p2-' + stamp, sp)
        healthy()
        print("Xato: yangi versiya ishga tushmadi, eski fayllar qaytarildi.")


main()
