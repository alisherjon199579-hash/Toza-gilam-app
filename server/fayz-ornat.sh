#!/bin/bash
# Fayz CRM ga Toza Gilam qo'shimchalarini o'rnatadi: qaytarish, yetkazish bugun, yuvilgan, smena-auto, chegirma.
# Avval zaxira oladi. Ishlamasa, o'zi eski holatga qaytaradi. Toza Gilam CRM ga TEGMAYDI.
H=fbf7e7f1a65a15c447c78b8f8e791bd65b59c1f7
RAW=https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/$H/server
D=/opt/fayz-crm; DATA=/var/lib/fayz-crm; Z=/root/fayz-zaxira-$(date +%m%d-%H%M)
mkdir -p $Z
tar czf $Z/kod.tgz -C $D --exclude='*.bak-*' --exclude=__pycache__ . && echo "zaxira kod: $Z/kod.tgz"
python3 - <<P
import sqlite3
s=sqlite3.connect('file:$DATA/crm.db?mode=ro',uri=True); d=sqlite3.connect('$Z/crm.db'); s.backup(d); d.close()
P
echo "zaxira baza: $Z/crm.db"
export GILAM_DIR=$D CRM_DATA=$DATA GILAM_TEST=1 GILAM_PORT=8088
for n in qaytarish dostavka-bugun yuvilgan smena-auto chegirma; do
  curl -fsSL $RAW/install-$n.py -o /root/i-fayz.py || { echo "$n: yuklab bo'lmadi"; continue; }
  timeout 90 python3 /root/i-fayz.py </dev/null >/root/i-fayz.log 2>&1 && echo "OK    $n" || echo "XATO  $n: $(tail -1 /root/i-fayz.log | cut -c1-150)"
done
rm -f /root/i-fayz.py
chown --reference=$D/bot.py $D/server.py $D/index.html 2>/dev/null
python3 -m py_compile $D/server.py $D/bot.py && echo "sintaksis OK" || BAD=1
systemctl restart fayz-crm; sleep 6
C=$(curl -s -o /dev/null -m 8 -w '%{http_code}' http://127.0.0.1:8088/)
A=$(systemctl is-active fayz-crm)
echo "xizmat: $A | sahifa: HTTP $C"
if [ -n "$BAD" ] || [ "$A" != active ] || { [ "$C" != 200 ] && [ "$C" != 302 ]; }; then
  echo "!!! XATO. Eski holatga qaytarilmoqda"
  tar xzf $Z/kod.tgz -C $D; systemctl restart fayz-crm; sleep 4; echo "qaytarildi: $(systemctl is-active fayz-crm)"
else echo "HAMMASI TAYYOR. Fayz CRM ni telefonda yangilab (sahifani qayta ochib) ko'ring."; fi
