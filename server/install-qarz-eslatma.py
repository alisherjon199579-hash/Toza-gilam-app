#!/usr/bin/env python3
"""Qarzdorlarga avtomatik eslatma yaxshilanishi (Toza CRM, serverda root bilan). Faqat bot.py (+ AI bilim matni) o'zgaradi.
 Avval: yetkazilganiga 3 kun o'tgach faqat bir marta, faqat Telegramga, zakazning to'liq summasi bilan.
 Endi:  - qolgan qarz summasi (qisman to'langan bo'lsa ham to'g'ri) yoziladi;
        - Telegramga ham, mijozlar ilovasiga (push) ham boradi;
        - 3 kundan keyin, so'ng har 7 kunda, ko'pi bilan 3 marta; to'lasa to'xtaydi;
        - /qarzdorlar ro'yxatida ham qolgan summa ko'rinadi.
SMS yo'q (SMS xizmati ulanmagan). Zaxira olinadi; xato bo'lsa qaytariladi.
Ishga tushirish:  curl -fsSL <raw manzil> | python3 -"""
import os, re, shutil, subprocess, sys, time, urllib.request
D = os.environ.get('GILAM_DIR', '/opt/gilam-crm'); PORT = os.environ.get('GILAM_PORT', '8087'); TEST = bool(os.environ.get('GILAM_TEST'))
BP = os.path.join(D, 'bot.py'); KP = os.path.join(D, 'ai_know.txt')
NEW = '''    def debt_remind(self, now=None, force=False):
        """To'lanmagan yetkazilgan zakaz egasiga qolgan qarz haqida muloyim eslatma: 3 kundan keyin, so'ng har 7 kunda, ko'pi bilan 3 marta (force: hammaga qayta). Telegram va ilova push."""
        now, n = (now or time.time()) * 1000, 0
        for p, o, dt in self.debtors():
            left = (o.get('total') or 0) - (o.get('paidSum') or 0)
            if left <= 0:
                continue
            cnt = o.get('debtN') or (1 if o.get('debtMsg') else 0)
            last = o.get('debtMsg') or 0
            if not force and (cnt >= 3 or now - dt < 3 * DAY * 1000 or (last and now - last < 7 * DAY * 1000)):
                continue
            chat = self.chat_for(o.get('phone')) or o.get('tgChat')
            sent = False
            if chat:
                self.say(chat, "Assalomu alaykum, %s! №%s zakazingiz bo'yicha %s to'lov qolgan. Imkon topib to'lab qo'ysangiz, minnatdor bo'lamiz.\\n\\n%s" % (o.get('name') or 'hurmatli mijoz', o.get('no'), money(left), CONTACT))
                sent = True
            try:
                import app_order
                if app_order.fcm_on(self.s):
                    app_order.push_t(self.s, app_order.okey(o), ('To\\'lov eslatmasi', '№%s zakaz bo\\'yicha %s to\\'lov qolgan. Imkon topib to\\'lab qo\\'ysangiz, minnatdor bo\\'lamiz.' % (o.get('no'), money(left)),
                                                                'Напоминание об оплате', 'По заказу №%s остался долг %s. Будем благодарны за оплату.' % (o.get('no'), money(left)),
                                                                'Payment reminder', 'Order #%s has %s left to pay. Thank you!' % (o.get('no'), money(left))))
                    sent = True
            except Exception as e:
                print('debt push xato', repr(e), flush=True)
            if not sent:
                continue
            with self.s.LOCK:
                cur = self.s.get_doc(p)
                if cur:
                    cur['debtMsg'] = int(now)
                    cur['debtN'] = cnt + 1
                    self.s.put_doc(p, cur)
            n += 1
        return n

'''
T_OLD = [("Qarzdorlar: %d ta, jami %s\" % (len(ds), money(sum(o.get('total') or 0 for _, o, _ in ds)))", "Qarzdorlar: %d ta, jami %s\" % (len(ds), money(sum((o.get('total') or 0) - (o.get('paidSum') or 0) for _, o, _ in ds)))"),
         ("money(o.get('total')), max(0, int((now - dt) // (DAY * 1000)))))", "money((o.get('total') or 0) - (o.get('paidSum') or 0)), max(0, int((now - dt) // (DAY * 1000)))))")]
b = open(BP, encoding='utf-8').read()
if 'debtN' in b: sys.exit("Allaqachon o'rnatilgan - hech narsa o'zgarmadi.")
i = b.find('    def debt_remind(self, now=None, force=False):'); j = b.find('    def bcast(self, tok, job):')
if i < 0 or j < i or b.count('    def debt_remind(') != 1 or b.count('    def bcast(') != 1: sys.exit("Mos kelmadi - hech narsa o'zgarmadi.")
for o, _ in T_OLD:
    if b.count(o) != 1: sys.exit("Mos kelmadi (ro'yxat) - hech narsa o'zgarmadi.")
b = b[:i] + NEW + b[j:]
for o, n in T_OLD: b = b.replace(o, n)
st = time.strftime('%Y%m%d%H%M%S'); shutil.copy2(BP, BP + '.bak-qe-' + st)
open(BP, 'w', encoding='utf-8').write(b)
try:
    import py_compile; py_compile.compile(BP, doraise=True)
except Exception as e:
    shutil.copy2(BP + '.bak-qe-' + st, BP); sys.exit('Kod xato, qaytarildi: %s' % e)
if os.path.exists(KP):
    k = open(KP, encoding='utf-8').read()
    k = k.replace("kunlik kassa yopish, avtomatik qarz eslatmasi SMS, QR yorliq", "kunlik kassa yopish, SMS orqali eslatma (SMS xizmati ulanmagan), QR yorliq")
    if 'debtN' not in k:
        k += "\n- Qarz eslatmasi avtomatik: yetkazilganiga 3 kun o'tgan to'lanmagan zakaz egasiga har kuni soat 10 dan keyin tekshirilib, Telegram botga (ulangan bo'lsa) va mijozlar ilovasiga (push) qolgan qarz summasi bilan muloyim eslatma boradi; keyin har 7 kunda, ko'pi bilan 3 marta (zakazda debtN va debtMsg). SMS ketmaydi. Rahbar /qarz_eslatma bilan hammaga qo'lda yuborishi mumkin.\n"
    open(KP, 'w', encoding='utf-8').write(k)
if TEST: print('TEST: yozildi.'); sys.exit()
subprocess.run(['systemctl', 'restart', 'gilam-crm'])
ok = False
for _ in range(12):
    time.sleep(1)
    try:
        if urllib.request.urlopen('http://127.0.0.1:%s/api/me' % PORT, timeout=5).status == 200: ok = True; break
    except Exception: pass
if ok: print("Tayyor. Qarz eslatmasi endi qolgan summa bilan, Telegram va ilovaga boradi.")
else:
    shutil.copy2(BP + '.bak-qe-' + st, BP); subprocess.run(['systemctl', 'restart', 'gilam-crm'])
    sys.exit("Ishlamadi - eski holatga qaytarildi.")
