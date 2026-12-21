#!/bin/bash
# Fayz CRM ga Toza Gilam qo'shimchalarini NUSXADA sinab ko'radi. Haqiqiy Fayz CRM ga TEGMAYDI.
# Natija: qaysi qo'shimcha Fayz kodiga joylasha oladi (OK) va qaysi biri joylasha olmaydi (XATO).
H=fbf7e7f1a65a15c447c78b8f8e791bd65b59c1f7
RAW=https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/$H/server
T=/root/fayz-sinov
rm -rf $T; mkdir -p $T/app $T/data
cp -r /opt/fayz-crm/. $T/app/ 2>/dev/null
rm -f $T/app/*.bak-* 
python3 - <<'P'
import sqlite3
s=sqlite3.connect('file:/var/lib/fayz-crm/crm.db?mode=ro',uri=True); d=sqlite3.connect('/root/fayz-sinov/data/crm.db'); s.backup(d); d.close()
P
echo "nusxa tayyor: $(ls $T/app | wc -l) fayl"
export GILAM_DIR=$T/app CRM_DATA=$T/data GILAM_TEST=1 GILAM_PORT=18088
for n in qaytarish dostavka-bugun yuvilgan smena-auto chegirma chat app crm-ai; do
  curl -fsSL $RAW/install-$n.py -o $T/i.py || { echo "$n: yuklab bo'lmadi"; continue; }
  out=$(timeout 90 python3 $T/i.py </dev/null 2>&1); rc=$?
  if [ $rc -eq 0 ]; then echo "OK    $n"; else echo "XATO  $n  -> $(echo "$out" | tail -2 | tr '\n' ' ' | cut -c1-200)"; fi
done
echo; python3 -m py_compile $T/app/server.py && echo "server.py nusxada: sintaksis OK" || echo "server.py nusxada: XATO"
echo "(haqiqiy Fayz CRM o'zgarmadi)"
