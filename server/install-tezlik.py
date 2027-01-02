#!/usr/bin/env python3
"""Katta baza uchun tezlik (Toza CRM, serverda root bilan): 20 000 mijoz / 45 000 zakaz bilan sinovda topilgan sekinliklar tuzatiladi.
 server.py    - CRM yuklanayotganda server boshqalarni kuttirmaydi, ma'lumot siqib (gzip) yuboriladi;
 app_order.py - bonus va daraja hisobi har safar hamma zakazni o'qimaydi, faqat o'zgarganini oladi;
 bot.py       - har kungi eslatma har bir mijoz uchun hamma zakazni qayta o'qimaydi;
 index.html   - bosh sahifa tez ochiladi, ro'yxatlar 60 tadan chiqadi («Yana ko'rsatish»), saqlash yengillashadi.
Ma'lumotlar bazasiga tegmaydi. Zaxira olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, py_compile, shutil, subprocess, sys, time, urllib.error, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))

SYNC = '''    def _sync_fast(self, u):  # tezlik-v1
        """Yozuvlar qulf ostida faqat o'qiladi; yig'ish, siqish va yuborish qulfsiz (sekin internetli telefon boshqalarni kuttirmaydi)."""
        with LOCK:
            me, s = self.auth()
            if not me:
                out = None
            else:
                q = parse_qs(u.query)
                since = int((q.get('since') or ['0'])[0])
                epoch, ver = meta('epoch'), int(meta('ver', 0))
                if (q.get('epoch') or [''])[0] != epoch or since > ver:
                    since = 0
                role = s.get('role')
                colls = READ.get(role, ())
                if role != 'admin' and 'clients' not in colls and _perm_val(me, role, 'client_edit'):
                    colls = colls + ('clients',)
                ph = ','.join('?' * len(colls))
                out = DB.execute('SELECT path,data FROM docs WHERE ver>? AND coll IN (%s)' % ph, (since, *colls)).fetchall()
                dels = [r[0] for r in DB.execute('SELECT path FROM tomb WHERE ver>? AND coll IN (%s)' % ph, (since, *colls))] if since else []
        if out is None:
            return self.send(401, {'error': 'login'})
        docs = []
        for p, d in out:
            if role != 'admin' and p.startswith(('shift/', 'fuel/', 'complaint/', 'staff/')):
                x = json.loads(d)
                if p.startswith(('shift/', 'fuel/')) and x.get('sid') != me:
                    continue
                if p.startswith('complaint/') and x.get('byId') != me:
                    continue
                if p.startswith('staff/'):
                    x.pop('passHash', None)
                    d = json.dumps(x, ensure_ascii=False, separators=(',', ':'))
            docs.append('[%s,%s]' % (json.dumps(p, ensure_ascii=False), d))
        head = json.dumps({'epoch': epoch, 'ver': ver, 'reset': since == 0, 'del': dels, 'uid': me, 'role': role}, ensure_ascii=False, separators=(',', ':'))
        body = (head[:-1] + ',"docs":[' + ','.join(docs) + ']}').encode()
        extra = []
        if len(body) > 2048 and 'gzip' in (self.headers.get('Accept-Encoding') or '').lower():
            import gzip
            body = gzip.compress(body, 1)
            extra = [('Content-Encoding', 'gzip'), ('Vary', 'Accept-Encoding'), ('Cache-Control', 'no-store')]
        return self.send(200, body, extra=extra)

    def do_GET(self):
'''

INC = '''INC = {'epoch': None, 'v': 0, 'p': {}, 'bon': {}, 'cnt': {}}  # tezlik-v1


def _inc_drop(path):
    old = INC['p'].pop(path, None)
    if old:
        ph, hasb, dl = old
        if hasb and ph in INC['bon']:
            INC['bon'][ph].pop(path, None)
            if not INC['bon'][ph]:
                del INC['bon'][ph]
        if dl and ph in INC['cnt']:
            INC['cnt'][ph] -= 1
            if INC['cnt'][ph] <= 0:
                del INC['cnt'][ph]


def inc(srv):
    """Bonusli zakazlar va yetkazilganlar soni xotirada turadi; har safar faqat oxirgi marta ko'rilgandan keyin o'zgargan zakazlar o'qiladi."""
    with srv.LOCK:
        ep, ver = srv.meta('epoch'), int(srv.meta('ver', 0) or 0)
        if INC['epoch'] != ep or ver < INC['v']:
            INC.update(epoch=ep, v=0, p={}, bon={}, cnt={})
        if ver == INC['v']:
            return INC
        since = INC['v']
        if since:
            for (p,) in srv.DB.execute("SELECT path FROM tomb WHERE ver>? AND coll IN ('orders','borders')", (since,)).fetchall():
                _inc_drop(p)
        for p, x in srv.DB.execute("SELECT path,data FROM docs WHERE ver>? AND coll IN ('orders','borders')", (since,)):
            o = json.loads(x)
            _inc_drop(p)
            b, dl = bool(o.get('bonusSum')), o.get('status') == 'delivered'
            if not b and not dl:
                continue
            ph = okey(o)
            INC['p'][p] = (ph, b, dl and bool(ph))
            if b:
                INC['bon'].setdefault(ph, {})[p] = o
            if dl and ph:
                INC['cnt'][ph] = INC['cnt'].get(ph, 0) + 1
        INC['v'] = ver
        return INC


def delivered_counts(srv):
    """Telefon -> yetkazilgan zakazlar soni."""
    return inc(srv)['cnt']


'''
BON = '''def bonus_orders(srv, phone):
    """Shu nomerning bonusli zakazlari (xotiradan)."""
    return list(inc(srv)['bon'].get(phone, {}).values())


'''

BOTN = '''    def active_orders(self, p9, chat=None):  # tezlik-v1
        """Shu telefon (yoki chat) zakazlari, yangisi oldin. Telefon/chat ro'yxati xotirada, faqat o'zgargan zakazlar qayta o'qiladi."""
        with self.s.LOCK:
            ix = self.__dict__.setdefault('_oix', {'e': None, 'v': 0, 'p': {}, 'k': {}})
            ep, ver = self.s.meta('epoch'), int(self.s.meta('ver', 0) or 0)
            if ix['e'] != ep or ver < ix['v']:
                ix.update(e=ep, v=0, p={}, k={})

            def drop(p):
                for k in ix['p'].pop(p, ()):
                    ix['k'].get(k, set()).discard(p)
            if ver != ix['v']:
                if ix['v']:
                    for (p,) in self.s.DB.execute("SELECT path FROM tomb WHERE ver>? AND coll='orders'", (ix['v'],)).fetchall():
                        drop(p)
                for p, d in self.s.DB.execute("SELECT path,data FROM docs WHERE ver>? AND coll='orders'", (ix['v'],)):
                    o = json.loads(d)
                    drop(p)
                    ks = [('p', phone9(o.get('phoneKey') or o.get('phone')))] + ([('c', o['tgChat'])] if o.get('tgChat') else [])
                    ix['p'][p] = ks
                    for k in ks:
                        ix['k'].setdefault(k, set()).add(p)
                ix['v'] = ver
            ps = set(ix['k'].get(('p', p9), ()))
            if chat:
                ps |= ix['k'].get(('c', chat), set())
            out = [(p, self.s.get_doc(p)) for p in ps]
        return sorted([x for x in out if x[1]], key=lambda x: -(x[1].get('createdAt') or 0))

'''

PG = '''/* tezlik-v1: uzun ro'yxat bo'lib-bo'lib chiqadi */
const PGX={k:'',n:60,all:null};
function pgBtn(){const L=PGX.all||[];return L.length>PGX.n?`<button type="button" class="btn wide" style="margin-top:12px" data-pgmore="1">Yana ko'rsatish (qolgani ${L.length-PGX.n} ta)</button>`:''}
function pg(L,f){const k=[S.tab,S.filter,S.q,S.cv,S.area,S.cq,S.fin&&S.fin.v].join('|');if(PGX.k!==k){PGX.k=k;PGX.n=60}PGX.all=L;return L.slice(0,PGX.n).map(f).join('')+pgBtn()}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-pgmore]');if(b){e.preventDefault();PGX.n+=100;renderBody()}});
function ordersHtml(){return courierBox()+ordersHtml0()}'''


def cut(t, a, b, new):
    """a dan b gacha bo'lgan qismni new bilan almashtiradi (b qoladi)."""
    if t.count(a) != 1:
        sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % a[:40])
    i = t.index(a); j = t.find(b, i + len(a))
    if j < 0:
        sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % b[:40])
    return t[:i] + new + t[j:]


def sub(t, pairs):
    for o, n in pairs:
        if t.count(o) != 1:
            sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % o[:60])
        t = t.replace(o, n)
    return t


def p_server(t):
    t = sub(t, [("            if u.path == '/api/geocode':\n", "            if u.path == '/api/sync':\n                return self._sync_fast(u)\n            if u.path == '/api/geocode':\n")])
    return sub(t, [("    def do_GET(self):\n", SYNC)])


def p_app(t):
    t = cut(t, "def delivered_counts(srv):\n", "def lv_idx(", INC)
    t = cut(t, "def bonus_orders(srv, phone):\n", "def used_bonus(", BON)
    return sub(t, [
        ("        brows = [json.loads(x) for (x,) in srv.DB.execute(\"SELECT data FROM docs WHERE json_extract(data,'$.bonusSum')>0 AND coll IN ('orders','borders')\").fetchall()]\n", "        brows = bonus_orders(srv, digits)\n"),
        ("    \"\"\"Bekor qilingan zakazdagi bonus yangisiga o'tadi: eskisi tiklansa ikki marta ayrilmaydi.\"\"\"\n",
         "    \"\"\"Bekor qilingan zakazdagi bonus yangisiga o'tadi: eskisi tiklansa ikki marta ayrilmaydi.\"\"\"\n    if not any(o.get('status') == 'cancelled' for o in bonus_orders(srv, digits)):\n        return\n"),
    ])


def p_bot(t):
    return cut(t, "    def active_orders(self, p9, chat=None):\n", "    def handle(self, m):\n", BOTN)


def p_html(t):
    return sub(t, [
        ("const snap=n=>({metadata:{fromCache:false},docs:[...cache].filter(([k])=>coll(k)===n).map(([k,v])=>({id:k.split('/')[1],data:()=>clone(v)}))});",
         "const CLN=new WeakMap(),cl1=v=>{if(!v||typeof v!=='object')return v;let c=CLN.get(v);if(!c){c=clone(v);CLN.set(v,c)}return c};/* tezlik-v1: faqat o'zgargan yozuv nusxalanadi */\nconst snap=n=>{const a=[],q=n+'/';for(const [k,v] of cache)if(k.startsWith(q))a.push({id:k.slice(q.length),data:()=>cl1(v)});return{metadata:{fromCache:false},docs:a}};"),
        ("docs:[...cache]},'cache')).then(()=>{lastSaved=v}).catch(()=>{})},4000);", "docs:[...cache]},'cache')).then(()=>{lastSaved=v}).catch(()=>{})},lastSaved<0||cache.size<5000?4000:120000);"),
        ("  const locFin=id=>{const o=S.orders.find(x=>x.id===id);return", "  const ordM=new Map(S.orders.map(o=>[o.id,o])),locFin=id=>{const o=ordM.get(id);return"),
        ("  const fin=id=>{const o=S.orders.find(x=>x.id===id);return", "  const ordM=new Map(S.orders.map(o=>[o.id,o])),fin=id=>{const o=ordM.get(id);return"),
        ("function ordersHtml(){return courierBox()+ordersHtml0()}", PG),
        ("return list.length?`<div class=\"stack\">${list.map(orderCard).join('')}</div>`:`<div class=\"empty\">Bu filtr bo'yicha", "return list.length?`<div class=\"stack\">${pg(list,orderCard)}</div>`:`<div class=\"empty\">Bu filtr bo'yicha"),
        ("${list.map(c=>clientCard(c,S.cv)).join('')}", "${pg(list,c=>clientCard(c,S.cv))}"),
        ("<div class=\"stack\">${L.map(x=>`<button class=\"card\" data-act=\"client\" data-id=\"${esc(x.k)}\">", "<div class=\"stack\">${pg(L,x=>`<button class=\"card\" data-act=\"client\" data-id=\"${esc(x.k)}\">"),
        ("ta zakaz to'lanmagan</div></button>`).join('')}", "ta zakaz to'lanmagan</div></button>`)}"),
        ("var sumAll=0,debt=0;\n      var tr=rows.map(function(o){\n        var tot=o.total||0;if(o.status!=='cancelled'){sumAll+=tot;if(!o.paid)debt+=(typeof due==='function'?due(o):tot)}",
         "var sumAll=0,debt=0,allR=PGX.all||rows;allR.forEach(function(o){var tt=o.total||0;if(o.status!=='cancelled'){sumAll+=tt;if(!o.paid)debt+=(typeof due==='function'?due(o):tt)}});\n      var tr=rows.map(function(o){\n        var tot=o.total||0;"),
        ("</tbody></table><div class=\"dk-foot\"><span>'+rows.length+' ta zakaz", "</tbody></table>'+pgBtn()+'<div class=\"dk-foot\"><span>'+allR.length+' ta zakaz"),
    ])


def main():
    F = {n: os.path.join(D, n) for n in ('server.py', 'app_order.py', 'bot.py', 'index.html')}
    src = {n: open(p, encoding='utf-8', newline='').read() for n, p in F.items()}
    if any('tezlik-v1' in x for x in src.values()):
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    new = {'server.py': p_server(src['server.py']), 'app_order.py': p_app(src['app_order.py']), 'bot.py': p_bot(src['bot.py']), 'index.html': p_html(src['index.html'])}
    for n in ('server.py', 'app_order.py', 'bot.py'):
        try: compile(new[n], n, 'exec')
        except SyntaxError as e: sys.exit("Xato (%s) - hech narsa o'zgarmadi." % e)
    st = '.bak-tez-' + time.strftime('%Y%m%d%H%M%S')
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
    print("Tayyor. CRM'ni yopib qayta oching.")


if __name__ == '__main__':
    main()
