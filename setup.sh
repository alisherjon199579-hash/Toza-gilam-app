#!/bin/bash
# Toza Gilam Instagram boti o'rnatish. Ishga tushirish: sudo bash setup.sh
set -e
[ "$EUID" -eq 0 ] || { echo "sudo bilan ishga tushiring"; exit 1; }
D=/opt/igbot; mkdir -p $D /var/lib/igbot
cp "$(dirname "$0")"/igbot.py $D/
[ -f $D/replies.json ] || cp "$(dirname "$0")"/replies.json $D/
if [ ! -f $D/config.env ]; then
  VT=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  cat > $D/config.env <<EOC
IG_TOKEN=
APP_SECRET=
VERIFY_TOKEN=$VT
TG_TOKEN=
TG_CHAT=282155346
PORT=8099
DB_PATH=/var/lib/igbot/ig.db
EOC
  chmod 600 $D/config.env
fi
cat > /etc/systemd/system/igbot.service <<EOS
[Unit]
Description=Toza Gilam Instagram bot
After=network-online.target
[Service]
WorkingDirectory=$D
EnvironmentFile=$D/config.env
ExecStart=/usr/bin/python3 $D/igbot.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOS
systemctl daemon-reload
# --- Caddy: toza-gilam.uz/ig/* -> 127.0.0.1:8099
CF=/etc/caddy/Caddyfile
if [ -f $CF ] && ! grep -q "127.0.0.1:8099" $CF; then
  cp $CF $CF.bak-ig
  python3 - <<'PY'
import re
p="/etc/caddy/Caddyfile"; s=open(p).read()
m=re.search(r"^(\S*toza-gilam\.uz\S*(?:\s*,\s*\S+)*)\s*\{\s*$", s, re.M)
if not m:
    print("!! Caddyfile'da toza-gilam.uz bloki topilmadi. Qo'lda qo'shing:\n   handle /ig/* { reverse_proxy 127.0.0.1:8099 }")
else:
    i=m.end()
    s=s[:i]+"\n\thandle /ig/* {\n\t\treverse_proxy 127.0.0.1:8099\n\t}"+s[i:]
    open(p,"w").write(s); print("Caddyfile yangilandi")
PY
  if caddy validate --config $CF >/dev/null 2>&1; then systemctl reload caddy && echo "Caddy: OK"
  else cp $CF.bak-ig $CF; echo "!! Caddy sozlamasi xato — o'zgarish bekor qilindi"; fi
fi
echo
echo "VERIFY_TOKEN (Meta'ga kiritiladi): $(grep ^VERIFY_TOKEN $D/config.env | cut -d= -f2)"
echo "Webhook URL: https://toza-gilam.uz/ig/webhook"
echo "Endi $D/config.env ichiga IG_TOKEN, APP_SECRET, TG_TOKEN ni yozing (nano $D/config.env),"
echo "so'ng:  sudo systemctl enable --now igbot"
