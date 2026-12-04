#!/bin/bash
set -e

BASE="https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/878b36d315d5792075e87d5a3326e5803bf37517"
DOMAIN="toza-gilam.uz"
WEBROOT="/var/www/toza-gilam-sayt"

echo "Nginx tekshirilmoqda..."
if ! command -v nginx >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y nginx
fi

mkdir -p "$WEBROOT"
curl -fsSL "$BASE/sayt/index.html" -o "$WEBROOT/index.html"
SIZE=$(stat -c%s "$WEBROOT/index.html")
if [ "$SIZE" -lt 5000 ]; then
  echo "XATO: sayt fayli to'liq yuklanmadi (hajmi: $SIZE bayt)"
  exit 1
fi
chown -R www-data:www-data "$WEBROOT"

cat > /etc/nginx/sites-available/toza-gilam-sayt <<NGINX
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN www.$DOMAIN;
    root $WEBROOT;
    index index.html;
    location / {
        try_files \$uri \$uri/ =404;
    }
}
NGINX

ln -sf /etc/nginx/sites-available/toza-gilam-sayt /etc/nginx/sites-enabled/toza-gilam-sayt
nginx -t
systemctl reload nginx

echo ""
echo "TAYYOR. Sayt fayli joylashtirildi: $WEBROOT"
echo "Endi http://$DOMAIN manzilini ochib ko'r (domen A-yozuvi to'g'ri qo'yilgan bo'lsa ishlaydi)."
