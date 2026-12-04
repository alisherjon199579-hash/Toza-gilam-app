#!/bin/bash
set -e

BASE="https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/cecd85931c2db641e16b3a1cabcf5cee402b4642"
ENVFILE="/etc/toza-gilam-sayt/buyurtma.env"
SCRIPTPATH="/opt/toza-gilam-sayt/buyurtma_server.py"
CADDYFILE="/etc/caddy/Caddyfile"

mkdir -p /etc/toza-gilam-sayt /opt/toza-gilam-sayt

if [ ! -f "$ENVFILE" ]; then
  echo "Mavjud Telegram bot tokenini kiriting (ekranda ko'rinmaydi):"
  read -rs BOT_TOKEN
  echo ""
  echo "Buyurtmalar yuboriladigan chat ID (masalan, o'zingizning Telegram ID'ingiz):"
  read -r CHAT_ID
  cat > "$ENVFILE" <<EOF
BOT_TOKEN=$BOT_TOKEN
CHAT_ID=$CHAT_ID
EOF
  chmod 600 "$ENVFILE"
else
  echo "$ENVFILE allaqachon mavjud, qayta so'ralmaydi."
fi

curl -fsSL "$BASE/server/buyurtma_server.py" -o "$SCRIPTPATH"
SIZE=$(stat -c%s "$SCRIPTPATH")
if [ "$SIZE" -lt 500 ]; then
  echo "XATO: buyurtma_server.py to'liq yuklanmadi"
  exit 1
fi

cat > /etc/systemd/system/toza-gilam-buyurtma.service <<UNIT
[Unit]
Description=Toza Gilam sayt buyurtma qabul qiluvchi server
After=network.target

[Service]
EnvironmentFile=$ENVFILE
ExecStart=/usr/bin/python3 $SCRIPTPATH
Restart=always
User=www-data

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now toza-gilam-buyurtma

# Caddyfile'dagi mavjud toza-gilam.uz blokini /api/buyurtma yo'naltirishi bilan almashtirish
python3 - "$CADDYFILE" <<'PYEOF'
import sys
path = sys.argv[1]
with open(path) as f:
    content = f.read()

old = """toza-gilam.uz, www.toza-gilam.uz {
    root * /var/www/toza-gilam-sayt
    file_server
}"""

new = """toza-gilam.uz, www.toza-gilam.uz {
    root * /var/www/toza-gilam-sayt
    handle /api/* {
        reverse_proxy 127.0.0.1:8091
    }
    handle {
        file_server
    }
}"""

if old in content:
    content = content.replace(old, new)
    with open(path, "w") as f:
        f.write(content)
    print("Caddyfile yangilandi.")
elif new in content:
    print("Caddyfile allaqachon yangilangan.")
else:
    print("OGOHLANTIRISH: eski blok topilmadi, Caddyfile'ni qo'lda tekshiring:", path)
PYEOF

caddy validate --config "$CADDYFILE" && systemctl reload caddy

echo ""
echo "TAYYOR. Buyurtma formasi ishga tushdi."
