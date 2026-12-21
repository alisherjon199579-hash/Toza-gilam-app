#!/bin/bash
# Fayz CRM holatini FAQAT O'QIB ko'rsatadi (hech narsani o'zgartirmaydi).
echo "=== XIZMAT ==="
systemctl show -p FragmentPath -p ExecStart -p WorkingDirectory -p User fayz-crm 2>/dev/null | cut -c1-220
systemctl cat fayz-crm 2>/dev/null | grep -E "Environment|EnvironmentFile" | sed 's/\(TOKEN\|KEY\|SECRET\|PASS\)[^ ]*=[^ ]*/\1=***/Ig'
echo; echo "=== PAPKALAR ==="
D=/opt/fayz-crm; ls $D 2>/dev/null | head -40
echo; echo "=== DASTUR VERSIYASI (belgilar) ==="
for f in server.py bot.py index.html app.js; do
  [ -f $D/$f ] && echo "$f: $(wc -c < $D/$f) bayt, qatorlar $(wc -l < $D/$f)"
done
echo "-- imkoniyatlar (bor=1, yo'q=0):"
chk(){ n=$(grep -l -- "$2" $D/*.py $D/*.html $D/*.js 2>/dev/null | wc -l); printf "  %-26s %s\n" "$1" "$([ $n -gt 0 ] && echo 1 || echo 0)"; }
chk "smena (Keldim)" "smena"
chk "smena avto-yopish" "smena-auto"
chk "qaytarish tugmasi" "Qaytarish"
chk "chegirma" "chegirma"
chk "yetkazish bugun" "dostavka-bugun\|yetkazish bugun"
chk "chat (xodimlar)" "chat"
chk "to'lov naqd/karta" "naqd"
chk "Sozlamalar" "Sozlamalar"
chk "yuvilgan bildirish" "yuvilgan"
chk "push (web)" "vapid"
chk "Google Sheets" "sheets"
chk "AI yordamchi" "crm_ai"
chk "ilova zakazi (app-admin)" "app-admin"
echo; echo "=== BAZA ==="
DB=$(ls /var/lib/fayz-crm/*.db 2>/dev/null | head -1); echo "$DB"
[ -n "$DB" ] && python3 - "$DB" <<'PY'
import sqlite3,sys,json
c=sqlite3.connect('file:%s?mode=ro'%sys.argv[1],uri=True)
print('hujjatlar:',dict(c.execute("select coll,count(*) from docs group by coll").fetchall()))
print('jadvallar:',[r[0] for r in c.execute("select name from sqlite_master where type='table'")])
r=c.execute("select data from docs where coll='orders' order by rowid desc limit 1").fetchone()
if r:
    o=json.loads(r[0]); print('oxirgi zakaz maydonlari:',sorted(o.keys()))
PY
echo; echo "=== PORT va MANZIL ==="
ss -ltnp 2>/dev/null | grep -E "fayz|python" | awk '{print $4, $NF}' | head
grep -n -i -B1 -A6 "fayz" /etc/caddy/Caddyfile /etc/caddy/sites/*.caddy 2>/dev/null | head -20
echo; echo "=== BOT ==="
systemctl list-units --type=service --no-legend 2>/dev/null | grep -i fayz | awk '{print $1, $3}'
