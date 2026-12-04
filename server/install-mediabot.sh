#!/bin/bash
set -e

BASE="https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/7a86e0fbaf9a631409ec1d6030460325d82875da"
ENVFILE="/etc/mediabot/mediabot.env"
APPDIR="/opt/mediabot"

mkdir -p /etc/mediabot "$APPDIR"

if [ ! -f "$ENVFILE" ]; then
  echo "Yangi botning tokenini kiriting (@BotFather'dan olingan, ekranda ko'rinmaydi):"
  read -rs BOT_TOKEN
  echo ""
  cat > "$ENVFILE" <<EOF
BOT_TOKEN=$BOT_TOKEN
EOF
  chmod 600 "$ENVFILE"
else
  echo "$ENVFILE allaqachon mavjud, qayta so'ralmaydi."
fi

echo "Kerakli dasturlar o'rnatilmoqda (ffmpeg, python kutubxonalari)..."
apt-get update -y
apt-get install -y ffmpeg python3-pip python3-venv

python3 -m venv "$APPDIR/venv"
"$APPDIR/venv/bin/pip" install --upgrade pip
"$APPDIR/venv/bin/pip" install yt-dlp requests

curl -fsSL "$BASE/mediabot/bot.py" -o "$APPDIR/bot.py"
SIZE=$(stat -c%s "$APPDIR/bot.py")
if [ "$SIZE" -lt 2000 ]; then
  echo "XATO: bot.py to'liq yuklanmadi"
  exit 1
fi

cat > /etc/systemd/system/mediabot.service <<UNIT
[Unit]
Description=Instagram/YouTube video+mp3 yuklovchi bot
After=network.target

[Service]
EnvironmentFile=$ENVFILE
ExecStart=$APPDIR/venv/bin/python3 $APPDIR/bot.py
Restart=always
RestartSec=5
User=root
WorkingDirectory=$APPDIR

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now mediabot

echo ""
echo "TAYYOR. Bot ishga tushdi. Telegram'da botga istalgan Instagram/YouTube havolasini yuboring."
