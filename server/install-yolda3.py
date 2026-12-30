#!/usr/bin/env python3
"""Zakaz rasmini mijozga yuborish (Toza CRM, serverda root bilan):
 - «Rasmlar» ichida «Mijozga ham yuborish» belgisi (zakaz «Yuvildi» yoki «Qadoqlandi» bo'lsa avtomatik belgilangan) va har rasmda «📤 Mijozga» tugmasi.
 - Mijoz Telegram botga ulangan bo'lsa, rasm botga boradi; ilovadan buyurtma bergan bo'lsa, ilovada «tayyor gilam rasmi» bo'lib ko'rinadi va push ketadi.
 - Ulanmagan mijozga ketmaydi va ekranda shunday deyiladi.
Server (server.py, bot.py) va index.html o'zgaradi; zaxira olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', os.environ.get('CRM_DIR', '/opt/gilam-crm'))
PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))
IP = os.path.join(D, 'index.html'); SP = os.path.join(D, 'server.py'); BP = os.path.join(D, 'bot.py')

SEND = r'''def _photo_send(o, raw):
    """Rasmni mijozga: Telegram bot va/yoki ilova. Qaytaradi: ['tg', 'app'] dan qaysilari ketgani."""
    res = []
    try:
        if BOT.chat_for(o.get('phone')) or o.get('tgChat'):
            BOT.send_photo(o.get('phone'), o.get('tgChat'), raw, '№%s: gilamingiz rasmi' % o.get('no'))
            res.append('tg')
    except Exception as e:
        print('photo tg xato', repr(e), flush=True)
    try:
        import app_order
        srv = sys.modules[__name__]
        if o.get('appKey'):
            pid = app_order.pic_save(srv, o['appKey'], raw)
            if o.get('status') in ('washed', 'packed') and app_order.okey(o):
                app_order.push_status(srv, app_order.okey(o), o['status'], o.get('no'), pid)
            res.append('app')
    except Exception as e:
        print('photo app xato', repr(e), flush=True)
    return res


'''
SP_PATCH = [
 ("def _photo_post(h, d):\n", SEND + "def _photo_post(h, d):\n"),
 ("    if d.get('del'):\n        if (s or {}).get('role') != 'admin':\n",
  "    if d.get('sendf'):\n        f = str(d['sendf'])\n        if not re.fullmatch(r'\\d{10,16}\\.jpg', f):\n            raise Err(400, \"Rasm noto'g'ri.\")\n"
  "        try:\n            with open(os.path.join(_photo_dir(oid), f), 'rb') as fh:\n                raw0 = fh.read()\n        except OSError:\n            raise Err(404, 'Rasm topilmadi.')\n"
  "        return h.send(200, {'ok': True, 'sent': _photo_send(o, raw0)})\n"
  "    if d.get('del'):\n        if (s or {}).get('role') != 'admin':\n"),
 ("    o['ph'] = ph + [item]\n    put_doc(path, o)\n    return h.send(200, {'ok': True, 'item': item})",
  "    o['ph'] = ph + [item]\n    put_doc(path, o)\n    sent = _photo_send(o, raw) if d.get('send') else []\n    return h.send(200, {'ok': True, 'item': item, 'sent': sent})"),
]
BP_PATCH = [
 ("    def onway(self, path):\n",
  "    def send_photo(self, phone, tgchat, raw, cap_):\n        chat = self.chat_for(phone) or tgchat\n        if chat and self.token():\n            self.q.put(('photo', chat, raw, cap_))\n\n    def onway(self, path):\n"),
 ("        elif kind == 'onway':\n",
  "        elif kind == 'photo':\n            call(tok, 'sendPhoto', {'chat_id': str(job[1]), 'caption': job[3]}, ('photo', 'gilam.jpg', job[2], 'image/jpeg'))\n        elif kind == 'onway':\n"),
]
HP = [
 ('<div style="margin-top:8px"><input id="ph-note"',
  '<div style="margin-top:8px"><label class="chk"><input type="checkbox" id="ph-send"${[\'washed\',\'packed\'].includes(o.status)?\' checked\':\'\'}> Mijozga ham yuborish (bot yoki ilova)</label><input id="ph-note"'),
 ('${isA?`<button class="btn sm bad" data-act="phdel"',
  '<button class="btn sm" data-act="phsend" data-f="${esc(x.f)}">📤 Mijozga</button>${isA?`<button class="btn sm bad" data-act="phdel"'),
 ("phPost({oid:o.id,img,note:", "phPost({oid:o.id,send:(($('#ph-send')||{}).checked?1:0),img,note:"),
 ("toast('Rasm saqlandi');openOrder(o.id)",
  "toast(j.sent&&j.sent.length?'Rasm saqlandi va mijozga yuborildi':(($('#ph-send')||{}).checked?\"Rasm saqlandi. Mijoz botga ulanmagan, yuborilmadi\":'Rasm saqlandi'));openOrder(o.id)"),
 ('[data-act="onway"],[data-act="phdel"]\')', '[data-act="onway"],[data-act="phdel"],[data-act="phsend"]\')'),
 ("  if(b.dataset.act==='phdel'){",
  "  if(b.dataset.act==='phsend'){try{const j=await phPost({oid:o.id,sendf:b.dataset.f});toast(j.sent&&j.sent.length?'Mijozga yuborildi':\"Mijoz botga ulanmagan, yuborilmadi\")}catch(er){toast(er.message)}return}\n  if(b.dataset.act==='phdel'){"),
]

def main():
    h = open(IP, encoding='utf-8', newline='').read()
    if 'phsend' in h: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    if 'yolda-v1' not in h or 'class="ph-in"' not in h: sys.exit("Avval install-yolda.py va install-yolda2.py kerak - hech narsa o'zgarmadi.")
    s = open(SP, encoding='utf-8').read(); b = open(BP, encoding='utf-8').read()
    for src, P, nm in ((h, HP, 'index.html'), (s, SP_PATCH, 'server.py'), (b, BP_PATCH, 'bot.py')):
        for o, _ in P:
            if src.count(o) != 1: sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi: %s" % (nm, o[:60]))
    for o, n in HP: h = h.replace(o, n)
    for o, n in SP_PATCH: s = s.replace(o, n)
    for o, n in BP_PATCH: b = b.replace(o, n)
    st = time.strftime('%Y%m%d%H%M%S')
    for p in (IP, SP, BP): shutil.copy2(p, p + '.bak-yo3-' + st)
    open(IP, 'w', encoding='utf-8', newline='').write(h)
    open(SP, 'w', encoding='utf-8').write(s); open(BP, 'w', encoding='utf-8').write(b)
    import py_compile
    try:
        for p in (SP, BP): py_compile.compile(p, doraise=True)
    except Exception as e:
        for p in (IP, SP, BP): shutil.copy2(p + '.bak-yo3-' + st, p)
        sys.exit('Kod xato, qaytarildi: %s' % e)
    if TEST: print('TEST: yozildi.'); return
    ok = False
    subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    for _ in range(12):
        time.sleep(1)
        try:
            if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200: ok = True; break
        except Exception: pass
    if ok: print("Tayyor. Rasmlar ichida «Mijozga ham yuborish» paydo bo'ldi. CRM sahifasini yangilang.")
    else:
        for p in (IP, SP, BP): shutil.copy2(p + '.bak-yo3-' + st, p)
        subprocess.run(['systemctl', 'restart', 'gilam-crm'])
        sys.exit("Ishlamadi - eski holatga qaytarildi.")
main()
