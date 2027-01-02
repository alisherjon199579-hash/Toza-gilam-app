#!/usr/bin/env python3
"""Bildirishnomalar ko'p mijozda ham ishonchli ishlashi (Toza CRM, serverda root bilan). 20 000 mijoz bilan sinovda topilgan kamchiliklar:
 bot.py       - ommaviy xabar (reklama, eslatma) alohida navbatda ketadi: chek va xodim xabarlari kutib qolmaydi;
 app_order.py - ilova push'i tezroq, Google vaqtincha xato bersa qayta uriniladi; «hammaga bonus» serverni qotirmaydi;
 server.py    - xodim brauzeriga push yuborishda bazaga navbat bilan murojaat qilinadi; kuzatuvchi server yonishi bilan ishlaydi.
Ma'lumotlarga tegmaydi, hech kimga xabar yubormaydi. Zaxira olinadi; xato bo'lsa hammasi qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))

BCAST = '''    def bcast(self, tok, job):  # xabar-v1
        """Ommaviy xabar alohida navbatga bo'linadi va fonda ketadi; oxirida rahbarga hisobot keladi."""
        chats, photo, body, admin = job[1], job[2], job[3], job[4]
        camp = {'ok': 0, 'bad': 0, 'left': len(chats), 'admin': admin}
        for c in chats:
            if photo:
                self.bq.put((c, 'sendPhoto', {'chat_id': c, 'photo': photo, 'caption': body[:1024]}, camp))
            else:
                self.bq.put((c, 'sendMessage', {'chat_id': c, 'text': body[:4096]}, camp))

    def say_bulk(self, chat, text, extra=None):
        """Shoshilinch bo'lmagan xabar (oylik va qarz eslatmasi): chek va xodim xabarlarini kuttirmaydi."""
        self.bq.put((chat, 'sendMessage', {'chat_id': chat, 'text': text, **(extra or {})}, None))

    def bulk_loop(self):
        """Sekundiga ko'pi bilan 20 ta (Telegram chegarasi 30 ta, qolgani shoshilinch xabarlarga)."""
        while True:
            chat, method, params, camp = self.bq.get()
            done = False
            try:
                for attempt in range(4):
                    with self.blk:
                        t = max(time.time(), self.bnext)
                        self.bnext = t + 0.05
                    if t > time.time():
                        time.sleep(max(0, t - time.time()))
                    tok = self.token()
                    if not tok:
                        break
                    try:
                        call(tok, method, params)
                        done = True
                        break
                    except TgError as e:
                        if e.code in (400, 403):
                            break
                        if e.code == 429:
                            with self.blk:
                                self.bnext = max(self.bnext, time.time() + min(60, (e.retry or 3) + 1))
                        else:
                            time.sleep(2 * (attempt + 1))
                    except Exception:
                        time.sleep(3 * (attempt + 1))
            except Exception as e:  # noqa
                sys.stderr.write('bot bulk: %r\\n' % (e,))
            if camp:
                with self.blk:
                    camp['ok' if done else 'bad'] += 1
                    camp['left'] -= 1
                    fin = camp['left'] == 0
                if fin:
                    self.say(camp['admin'], "Yuborildi: %d ta mijozga. Yetmadi: %d ta (botni bloklagan bo'lishi mumkin)." % (camp['ok'], camp['bad']))

'''

ONE = '''FCM_LK = threading.Lock()  # xabar-v1
FCM_TL = threading.local()


def fcm_access(sa):
    with FCM_LK:  # bir vaqtda faqat bitta oqim Google'dan ruxsat so'raydi
        return _fcm_access(sa)


def _fcm_post(path, body, hd):
    """Ochiq ulanishdan qayta foydalanadi (har xabarga yangi ulanish ochilmaydi). Qaytaradi: (kod, matn)."""
    import http.client
    u = urllib.parse.urlsplit(FCM_BASE)
    for n in (0, 1):
        c, old = getattr(FCM_TL, 'c', None), True
        if c is None:
            c, old = (http.client.HTTPSConnection if u.scheme == 'https' else http.client.HTTPConnection)(u.netloc, timeout=15), False
        try:
            FCM_TL.c = c
            c.request('POST', path, body, hd)
            r = c.getresponse()
            raw = r.read().decode('utf-8', 'replace')
            if r.will_close:
                c.close()
                FCM_TL.c = None
            return r.status, raw
        except Exception:
            try:
                c.close()
            finally:
                FCM_TL.c = None
            if not old or n:
                raise


def fcm_one(sa, tok, data):
    """Bitta qurilmaga. Qaytaradi: 'ok' | 'gone' (belgi eskirgan) | xato matni."""
    at, err = fcm_access(sa)
    if not at:
        return err or 'oauth'
    body = {'message': {'token': tok, 'data': {k: str(v) for k, v in data.items()}, 'android': {'priority': 'HIGH', 'ttl': '86400s'}, 'webpush': {'headers': {'Urgency': 'high', 'TTL': '86400'}}}}
    try:
        code, raw = _fcm_post('/v1/projects/%s/messages:send' % sa['project_id'], json.dumps(body).encode(),
                              {'Authorization': 'Bearer ' + at, 'Content-Type': 'application/json; charset=UTF-8'})
    except Exception as e:
        return 'Tarmoq: %s' % str(e)[:60]
    if code == 200:
        return 'ok'
    if code == 404 or 'UNREGISTERED' in raw:
        return 'gone'
    if code == 401:
        FCM_TOK['exp'] = 0
    return 'FCM xatosi (%s) %s' % (code, raw[:100])


'''

BMANY = '''def bonus_txt(lg, bal):
    s = '{:,}'.format(bal).replace(',', ' ')
    t = {'uz': ("Sizga bonus qo'shildi!", 'Bonusingiz: %s so\\'m' % s), 'ru': ('Вам начислен бонус!', 'Ваш бонус: %s сум' % s),
         'en': ('You got a bonus!', 'Your bonus: %s UZS' % s)}
    if lg == 'uzc':
        return {'title': cyr(t['uz'][0]), 'text': 'Бонусингиз: %s сўм' % s, 'bonus': bal}
    a = t.get(lg) or t['uz']
    return {'title': a[0], 'text': a[1], 'bonus': bal}


def push_bonus_many(srv, bals):
    """Ko'p mijozga o'z bonusi haqida: hammasi bitta yuborishda."""
    if not fcm_on(srv):
        return
    rows = srv.DB.execute('SELECT tok,lang,phone FROM app_fcm').fetchall()
    fcm_send(srv, [(t, (lg or 'uz', bals[p])) for t, lg, p in rows if bals.get(p, 0) > 0], lambda k: bonus_txt(*k))


def push_bonus('''


def die(x):
    sys.exit("Mos kelmadi (%s) - hech narsa o'zgarmadi." % x.strip()[:60])


def cut(t, a, b, new):
    if t.count(a) != 1: die(a)
    i = t.index(a); j = t.find(b, i + len(a))
    if j < 0: die(b)
    return t[:i] + new + t[j:]


def sub(t, pairs):
    for o, n in pairs:
        if t.count(o) != 1: die(o)
        t = t.replace(o, n)
    return t


def p_bot(t):
    t = cut(t, "    def bcast(self, tok, job):\n", "    def send_clients(self, chat):\n", BCAST)
    t = sub(t, [
        ("        self.q = queue.Queue()\n", "        self.q = queue.Queue()\n        self.bq, self.blk, self.bnext = queue.Queue(), threading.Lock(), 0.0  # ommaviy xabarlar navbati\n"),
        ("        for f in (self.poll_loop, self.send_loop, self.sched_loop):\n", "        for f in (self.poll_loop, self.send_loop, self.sched_loop) + (self.bulk_loop,) * 4:\n"),
        ("self.say(chat, self.bonus_msg(REMIND %", "self.say_bulk(chat, self.bonus_msg(REMIND %"),
    ])
    i = t.find("    def debt_remind("); j = t.find("    def bcast(", i)
    return t[:i] + t[i:j].replace("self.say(chat,", "self.say_bulk(chat,") + t[j:] if 0 <= i < j else t


def p_app(t):
    t = cut(t, "def fcm_one(sa, tok, data):\n", "def fcm_send(", ONE)
    return sub(t, [
        ("def fcm_access(sa):\n    \"\"\"", "def _fcm_access(sa):\n    \"\"\""),
        ("        def one(t):\n            return t[0], fcm_one(sa, t[0], cache[t[1]])\n",
         "        row = [0]  # ketma-ket xatolar: Google butunlay ishlamasa, behuda urinilmaydi\n\n"
         "        def one(t):\n            r = 'Google javob bermayapti'\n            for w in (0, 1, 3, 8):\n                if row[0] > 200:\n                    break\n                if w:\n                    time.sleep(w)\n"
         "                r = fcm_one(sa, t[0], cache[t[1]])\n                if r in ('ok', 'gone'):\n                    row[0] = 0\n                    break\n                if r.startswith(('FCM xatosi (400)', 'FCM xatosi (403)')):\n                    break\n                row[0] += 1\n            return t[0], r\n"),
        ("        with ThreadPoolExecutor(8) as ex:\n", "        with ThreadPoolExecutor(min(24, len(targets))) as ex:\n"),
        ("def push_bonus(", BMANY),
        ("                rows = all_orders(srv)\n                now = int(time.time())\n                if d.get('all'):\n", "                now = int(time.time())\n                if d.get('all'):\n                    bals = {}\n                    srv.DB.execute('BEGIN')\n"),
        ("                    for (p,) in srv.DB.execute('SELECT DISTINCT phone FROM app_users').fetchall():\n                        have = balance(srv, p, rows)\n                        srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, have + add + used_bonus(rows, p), now))\n                        if add > 0:\n                            push_bonus(srv, p, have + add)\n",
         "                    try:\n                        for (p,) in srv.DB.execute('SELECT DISTINCT phone FROM app_users').fetchall():\n                            rows = bonus_orders(srv, p)\n                            have = balance(srv, p, rows)\n                            srv.DB.execute('INSERT OR REPLACE INTO app_bonus(phone,sum,ts) VALUES(?,?,?)', (p, have + add + used_bonus(rows, p), now))\n                            bals[p] = have + add\n                    except Exception:\n                        srv.DB.execute('ROLLBACK')\n                        raise\n                    srv.DB.execute('COMMIT')\n                    if add > 0:\n                        push_bonus_many(srv, bals)\n"),
        ("                        return h.send(400, {'error': 'phone'})\n                    have = balance(srv, p, rows)\n", "                        return h.send(400, {'error': 'phone'})\n                    rows = bonus_orders(srv, p)\n                    have = balance(srv, p, rows)\n"),
        ("        for ph in phones:\n            if bon:\n                add_bonus(srv, ph, bon)\n", "        if bon:\n            srv.DB.execute('BEGIN')\n            try:\n                for ph in phones:\n                    add_bonus(srv, ph, bon)\n            finally:\n                srv.DB.execute('COMMIT')\n"),
    ])


def p_server(t):
    return sub(t, [
        ("        pub = meta('vapid_pub')\n        for ep in eps:\n", "        with LOCK:  # xabar-v1\n            pub = meta('vapid_pub')\n        for ep in eps:\n"),
        ("    BOT.start()\n", "    BOT.start()\n    try:  # ilova bildirishnomalari server yonishi bilan kuzatiladi\n        import app_order\n        app_order.watch_start(sys.modules[__name__])\n    except Exception as e:  # noqa\n        sys.stderr.write('watch_start: %r\\n' % (e,))\n"),
    ])


def main():
    fn = {'server.py': p_server, 'app_order.py': p_app, 'bot.py': p_bot}
    F = {n: os.path.join(D, n) for n in fn}
    src = {n: open(p, encoding='utf-8', newline='').read() for n, p in F.items()}
    if any('xabar-v1' in x for x in src.values()):
        sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
    new = {n: fn[n](src[n]) for n in fn}
    for n in new:
        try: compile(new[n], n, 'exec')
        except SyntaxError as e: sys.exit("Xato (%s) - hech narsa o'zgarmadi." % e)
    st = '.bak-xab-' + time.strftime('%Y%m%d%H%M%S')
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
    print("Tayyor. Bildirishnomalar yangilandi.")


if __name__ == '__main__':
    main()
