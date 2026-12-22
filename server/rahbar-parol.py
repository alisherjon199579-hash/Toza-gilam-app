#!/usr/bin/env python3
"""CRM xodimlari ro'yxati (login, rol) va kerak bo'lsa parolni yangilash. Parollar bazada shifrlangan, ularni ko'rib bo'lmaydi.
Ro'yxat:   CRM=fayz python3 rahbar-parol.py        (yoki CRM=toza)
Yangilash: CRM=fayz LOGIN=ali NEWPASS=yangi123 python3 rahbar-parol.py
"""
import json, os, sqlite3, sys
CRM = (os.environ.get('CRM') or 'fayz').lower()
D, DATA = ('/opt/fayz-crm', '/var/lib/fayz-crm') if CRM.startswith('f') else ('/opt/gilam-crm', '/var/lib/gilam-crm')
login, new = (os.environ.get('LOGIN') or '').strip().lower(), os.environ.get('NEWPASS') or ''
db = sqlite3.connect(DATA + '/crm.db', timeout=30)
rows = [(p, json.loads(x)) for p, x in db.execute("SELECT path,data FROM docs WHERE coll='staff'")]
print('=== %s CRM xodimlari ===' % CRM.upper())
for p, o in rows:
    print('login: %-14s rol: %-8s ism: %-16s %s' % (o.get('login'), o.get('role'), o.get('name'), 'faol' if o.get('active', True) else "O'CHIRILGAN"))
if login and new:
    if len(new) < 6:
        sys.exit('Parol kamida 6 belgi bo\'lsin.')
    hit = [(p, o) for p, o in rows if (o.get('login') or '').strip().lower() == login]
    if not hit:
        sys.exit('Bunday login topilmadi.')
    sys.path.insert(0, D)
    os.environ['CRM_DATA'] = DATA
    import server
    p, o = hit[0]
    o['passHash'] = server.pass_hash(login, new)
    v = int(db.execute("SELECT v FROM meta WHERE k='ver'").fetchone()[0]) + 1
    db.execute("UPDATE meta SET v=? WHERE k='ver'", (str(v),))
    db.execute('UPDATE docs SET data=?, ver=? WHERE path=?', (json.dumps(o, ensure_ascii=False, separators=(',', ':')), v, p))
    db.execute('DELETE FROM sessions WHERE sid=?', (p.split('/')[1],))
    db.commit()
    print("\nTayyor: '%s' uchun parol yangilandi. Eski kirishlar chiqarildi, yangi parol bilan kiring." % login)
else:
    print("\nParol bazada shifrlangan, uni ko'rib bo'lmaydi. Yangilash uchun LOGIN va NEWPASS bering.")
