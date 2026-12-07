#!/bin/bash
# Fast-food bot o'rnatish (Ubuntu/Debian). Ishga tushirish: sudo bash setup.sh
set -e
[ "$EUID" -eq 0 ] || { echo "sudo bilan ishga tushiring"; exit 1; }
DIR=/opt/fastfood-bot
mkdir -p $DIR /var/lib/fastfood-bot
cp -r "$(dirname "$0")"/ffbot "$(dirname "$0")"/assets $DIR/
command -v python3 >/dev/null || apt-get install -y python3
if [ ! -f $DIR/config.env ]; then
  read -rp "Bot tokeni (@BotFather): " TOKEN
  read -rp "Sizning Telegram ID (admin; @userinfobot yoki botda /id): " ADM
  cat > $DIR/config.env <<EOC
BOT_TOKEN=$TOKEN
ADMIN_IDS=$ADM
KITCHEN_IDS=
COURIER_IDS=
ORDER_GROUP_ID=
PROVIDER_TOKEN=
DB_PATH=/var/lib/fastfood-bot/bot.db
TZ_OFFSET=5
EOC
  chmod 600 $DIR/config.env
fi
cat > /etc/systemd/system/fastfood-bot.service <<EOS
[Unit]
Description=Fast-food Telegram bot
After=network-online.target
[Service]
WorkingDirectory=$DIR
EnvironmentFile=$DIR/config.env
ExecStart=/usr/bin/python3 -m ffbot
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOS
systemctl daemon-reload
systemctl enable --now fastfood-bot
sleep 2
systemctl --no-pager -l status fastfood-bot | head -12
echo "Tayyor. Loglar: journalctl -u fastfood-bot -f"
