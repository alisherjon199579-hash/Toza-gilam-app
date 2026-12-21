#!/bin/bash
# Bildirishnoma (push) holatini FAQAT O'QIB ko'rsatadi. Kalit va tokenlar yashiriladi.
DB=/var/lib/gilam-crm/crm.db
echo "=== XIZMAT ==="; systemctl is-active gilam-crm; date
echo; echo "=== FCM SOZLAMASI (kalitsiz) ==="
python3 - "$DB" <<'PY'
import sqlite3,sys,json,time
c=sqlite3.connect('file:%s?mode=ro'%sys.argv[1],uri=True)
def m(k):
    r=c.execute("select v from meta where k=?",(k,)).fetchone(); return r[0] if r else None
f=json.loads(m('app_fcm') or '{}')
print('yoqilgan:',f.get('on'),'| xizmat hisobi bor:',bool(f.get('sa')),'| sinov:',f.get('tested'))
print('yuborildi:',f.get('sent'),'| muvaffaqiyatsiz:',f.get('fail'),'| oxirgi xato:',str(f.get('err'))[:300])
print('ilova qurilmalari (token):',c.execute("select count(*) from app_fcm where tok<>''").fetchone()[0],
      '| tokensiz:',c.execute("select count(*) from app_fcm where tok='' or tok is null").fetchone()[0])
print('Chrome (rahbar) tokenlari:',c.execute("select count(*) from app_fcmw").fetchone()[0])
r=c.execute("select max(ts) from app_fcm").fetchone()[0]
print('oxirgi token yozilgan:',time.strftime('%Y-%m-%d %H:%M',time.gmtime((r or 0)+5*3600)) if r else '-')
try:
    try:
        print('CRM web-push obunalari (qurilma):',c.execute("select count(*) from push_sub").fetchone()[0],'| xodim:',c.execute("select count(distinct sid) from push_sub").fetchone()[0])
        for r in c.execute("select sid,count(*),max(ts) from push_sub group by sid"):
            import time as _t
            print('  xodim',str(r[0])[:12],'qurilma',r[1],'oxirgi',_t.strftime('%m-%d %H:%M',_t.localtime(r[2])) if r[2] else '-')
        print('push navbat (oxirgi 24 soat):',c.execute("select count(*) from push_q").fetchone()[0])
    except Exception as e: print('push_sub xato',e)
except Exception as e: print(e)
PY
echo; echo "=== OXIRGI XATOLAR (push, fcm, google) ==="
journalctl -u gilam-crm --since "-2 days" --no-pager 2>/dev/null | grep -iE "fcm|push|google|oauth|token|webpush|vapid" | tail -15 | cut -c1-220
echo; echo "=== SOAT / TARMOQ ==="
timedatectl 2>/dev/null | grep -E "System clock synchronized|Time zone"
curl -s -o /dev/null -m 8 -w "oauth2.googleapis.com: HTTP %{http_code}\n" https://oauth2.googleapis.com/token -X POST
curl -s -o /dev/null -m 8 -w "fcm.googleapis.com: HTTP %{http_code}\n" https://fcm.googleapis.com/
