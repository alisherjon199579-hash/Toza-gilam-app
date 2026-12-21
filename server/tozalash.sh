#!/bin/bash
# Toza Gilam serverini tozalash: davomat, kundalik, mediabot o'chiriladi; jurnallar va keshlar tozalanadi; fail2ban o'rnatiladi.
# Toza Gilam CRM, Fayz CRM, taom, uykassa, chek va buyurtma boti TEGILMAYDI.
set -u
[ "$(id -u)" = 0 ] || { echo "root bilan ishga tushiring"; exit 1; }
echo "Boshlanishdan oldin: $(df -h / | tail -1 | awk '{print $3" ishlatilgan, "$4" bo'"'"'sh"}')"
ZAX=/root/ochirilgan-zaxira-$(date +%Y%m%d).tgz
LIST=""
rmsvc() {
  s="$1"
  u=$(systemctl show -p FragmentPath --value "$s.service" 2>/dev/null)
  wd=$(systemctl show -p WorkingDirectory --value "$s.service" 2>/dev/null)
  [ -z "$u" ] && [ -z "$wd" ] && { echo "- $s: topilmadi (allaqachon yo'q)"; return; }
  echo "- $s: to'xtatilmoqda"
  systemctl stop "$s" 2>/dev/null; systemctl disable "$s" 2>/dev/null
  for d in "$wd" "/opt/$s" "/var/lib/$s"; do
    case "$d" in
      /opt/gilam-crm*|/opt/fayz-crm*|/var/lib/gilam-crm*|/var/lib/fayz-crm*) continue;;
      /opt/?*|/var/lib/?*|/root/?*|/srv/?*|/home/?*/?*) [ -d "$d" ] && LIST="$LIST $d";;
    esac
  done
  [ -n "$u" ] && [ -f "$u" ] && rm -f "$u"
  rm -f "/etc/systemd/system/$s.service" "/etc/systemd/system/$s.timer"
}
for s in davomat kundalik mediabot; do rmsvc "$s"; done
systemctl daemon-reload
if [ -n "$LIST" ]; then
  echo "Kichik zaxira (venv va keshsiz): $ZAX"
  tar czf "$ZAX" --exclude=venv --exclude=node_modules --exclude=__pycache__ --exclude='*.mp4' --exclude='*.mp3' $LIST 2>/dev/null
  for d in $LIST; do echo "  o'chirilmoqda: $d"; rm -rf "$d"; done
fi
echo "- fail2ban o'rnatilmoqda"
DEBIAN_FRONTEND=noninteractive apt-get install -y fail2ban >/dev/null 2>&1 && systemctl enable --now fail2ban >/dev/null 2>&1 && echo "  fail2ban ishlayapti" || echo "  fail2ban o'rnatilmadi (keyin yana urinib ko'ramiz)"
echo "- jurnallar, btmp, apt keshi tozalanmoqda"
journalctl --vacuum-size=100M >/dev/null 2>&1
: > /var/log/btmp; : > /var/log/btmp.1 2>/dev/null; rm -f /var/log/btmp.1
apt-get clean; rm -rf /var/lib/apt/lists/*
rm -f /var/lib/gilam-crm/crm.db.bak-1123-054741
echo
echo "Tekshirish (hamma yashil bo'lishi kerak):"
for s in gilam-crm gilam-chek toza-gilam-buyurtma fayz-crm taom-api uykassa-sync caddy; do
  printf "  %-22s %s\n" "$s" "$(systemctl is-active $s 2>/dev/null)"
done
for s in davomat kundalik mediabot; do printf "  %-22s %s\n" "$s" "$(systemctl is-active $s 2>/dev/null) (o'chirilgan bo'lishi kerak)"; done
curl -s -o /dev/null -w "  ilova serveri: HTTP %{http_code}\n" http://127.0.0.1:8087/ilova-privacy
echo
echo "Keyin: $(df -h / | tail -1 | awk '{print $3" ishlatilgan, "$4" bo'"'"'sh"}')"
