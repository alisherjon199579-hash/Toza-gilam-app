#!/bin/bash
set -e
echo "== Davomat serveri o'rnatilmoqda =="

UNIT_FILE=/etc/systemd/system/davomat.service
OLD_PW=""
if [ -f "$UNIT_FILE" ]; then
  OLD_PW=$(grep -oP '^Environment=DAVOMAT_ADMIN_PASSWORD=\K.*' "$UNIT_FILE" || true)
fi
ADMIN_PW="${DAVOMAT_ADMIN_PASSWORD:-${OLD_PW:-$(head -c 9 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 10)}}"

mkdir -p /opt/davomat/selfies
cp /tmp/davomat-install/server.py /opt/davomat/server.py
cp /tmp/davomat-install/admin.html /opt/davomat/admin.html

cat > "$UNIT_FILE" <<UNIT
[Unit]
Description=Davomat - xodimlar davomati serveri
After=network.target

[Service]
Type=simple
Environment=DAVOMAT_DB=/opt/davomat/davomat.db
Environment=DAVOMAT_SELFIE_DIR=/opt/davomat/selfies
Environment=DAVOMAT_ADMIN_HTML=/opt/davomat/admin.html
Environment=DAVOMAT_PORT=8784
Environment=DAVOMAT_ADMIN_PASSWORD=${ADMIN_PW}
ExecStart=/usr/bin/python3 /opt/davomat/server.py
Restart=always
RestartSec=3
User=root

[Install]
WantedBy=multi-user.target
UNIT
chmod 600 "$UNIT_FILE"

systemctl daemon-reload
systemctl enable davomat >/dev/null 2>&1
systemctl restart davomat
sleep 1
systemctl --no-pager status davomat | head -5

CADDYFILE="/etc/caddy/Caddyfile"
if [ -f "$CADDYFILE" ] && ! grep -q "davomat-api" "$CADDYFILE"; then
  cp "$CADDYFILE" "$CADDYFILE.bak-davomat"
  python3 - "$CADDYFILE" <<'PYEOF'
import sys, re
path = sys.argv[1]
s = open(path, encoding="utf-8").read()
block = "\n\thandle_path /davomat-api/* {\n\t\treverse_proxy 127.0.0.1:8784\n\t}\n"
m = re.search(r"(toza-gilam\.uz\s*\{)", s)
if m:
    s = s[:m.end()] + block + s[m.end():]
    open(path, "w", encoding="utf-8").write(s)
    print("Caddyfile yangilandi")
else:
    print("DIQQAT: toza-gilam.uz bloki topilmadi, Caddyfile'ni qo'lda tekshiring")
PYEOF
  if caddy validate --config "$CADDYFILE" >/dev/null 2>&1; then
    systemctl reload caddy || systemctl restart caddy
  else
    echo "Caddyfile xato chiqdi - eski holatiga qaytarildi"
    cp "$CADDYFILE.bak-davomat" "$CADDYFILE"
  fi
else
  echo "Caddyfile allaqachon sozlangan"
fi

echo
echo "== Tekshiruv =="
curl -s http://127.0.0.1:8784/ ; echo
echo
echo "RAHBAR PANELI: https://toza-gilam.uz/davomat-api/admin"
echo "RAHBAR PAROLI: $ADMIN_PW"
echo "(parolni saqlab qo'ying)"
