#!/usr/bin/env python3
"""Onlayn kundalik xizmatini VPS'ga o'rnatish/yangilash.

Ishlatish (serverda, root sifatida):
    curl -fsSL https://raw.githubusercontent.com/alisherjon199579-hash/Toza-gilam-app/<COMMIT_SHA>/server/install-kundalik.py | python3 -

Muhit o'zgaruvchilari (ixtiyoriy, override uchun):
    KUNDALIK_DIR   - dastur fayllari joylashadigan katalog (standart: /opt/kundalik)
    KUNDALIK_DATA  - ma'lumotlar bazasi joylashadigan katalog (standart: /var/lib/kundalik)
    KUNDALIK_PORT  - port (standart: 8092)
    SRC            - mahalliy sinov uchun: GitHub'dan yuklab olish o'rniga shu katalogdagi
                      kundalik.py va index.html fayllaridan nusxa olinadi
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.request

RAW_BASE = "https://raw.githubusercontent.com/alisherjon199579-hash/toza-gilam-app/8997063ee2659c4d9792bc594970bc568a2c8de3/server"

INSTALL_DIR = os.environ.get("KUNDALIK_DIR", "/opt/kundalik")
DATA_DIR = os.environ.get("KUNDALIK_DATA", "/var/lib/kundalik")
PORT = os.environ.get("KUNDALIK_PORT", "8092")
SRC = os.environ.get("SRC")
SERVICE = "kundalik"
UNIT_PATH = "/etc/systemd/system/%s.service" % SERVICE


def need_root():
    if os.geteuid() != 0:
        sys.exit("Bu skriptni root sifatida ishga tushiring: sudo python3 install-kundalik.py")


def backup(path):
    if os.path.exists(path):
        ts = time.strftime("%Y%m%d-%H%M%S")
        dst = path + ".bak-" + ts
        shutil.copy2(path, dst)
        print("  zaxira: %s" % dst)
        return dst
    return None


def fetch(name, dest):
    if SRC:
        shutil.copy2(os.path.join(SRC, name), dest)
    else:
        url = "%s/%s" % (RAW_BASE, name)
        with urllib.request.urlopen(url, timeout=20) as r:
            data = r.read()
        with open(dest, "wb") as f:
            f.write(data)


def ufw_allow(port):
    try:
        status = subprocess.run(["ufw", "status"], capture_output=True, text=True, timeout=10)
        if "Status: active" in status.stdout:
            subprocess.run(["ufw", "allow", "%s/tcp" % port], check=False, timeout=10)
            print("  ufw: %s/tcp porti ochildi" % port)
    except FileNotFoundError:
        pass
    except Exception as e:
        print("  ufw bilan ishlashda ogohlantirish: %s" % e)


def health_check(port, tries=12):
    for _ in range(tries):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%s/ping" % port, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def caddy_add(port, path="/etc/caddy/Caddyfile"):
    """kundalik.* https manzilini Caddy'ga qo'shadi; xato bo'lsa eski fayl qaytadi."""
    host = "kundalik.162-250-122-181.sslip.io"
    if not os.path.exists(path):
        return
    text = open(path, encoding="utf-8").read()
    if host in text:
        return
    bak = backup(path)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n%s {\n    reverse_proxy 127.0.0.1:%s\n}\n" % (host, port))
    ok = subprocess.run(["caddy", "validate", "--config", path, "--adapter", "caddyfile"],
                        capture_output=True).returncode == 0
    if ok:
        ok = subprocess.run(["systemctl", "reload", "caddy"]).returncode == 0
    if not ok:
        shutil.copy2(bak, path)
        subprocess.run(["systemctl", "reload", "caddy"])
        print("  Ogohlantirish: https manzil qo'shilmadi, Caddy eski holida qoldi.")


def server_ip():
    try:
        out = subprocess.run(["curl", "-s", "--max-time", "4", "https://api.ipify.org"],
                              capture_output=True, text=True, timeout=6)
        ip = out.stdout.strip()
        if ip:
            return ip
    except Exception:
        pass
    return "<SERVER_IP>"


def main():
    need_root()
    print("Onlayn kundalik o'rnatilmoqda...")
    os.makedirs(INSTALL_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    py_path = os.path.join(INSTALL_DIR, "kundalik.py")
    html_path = os.path.join(INSTALL_DIR, "index.html")
    bak_py = backup(py_path)
    bak_html = backup(html_path)

    print("Fayllar olinmoqda...")
    try:
        fetch("kundalik.py", py_path)
        fetch("kundalik-index.html", html_path)
    except Exception as e:
        sys.exit("Fayllarni olishda xato: %s" % e)

    try:
        compile(open(py_path, encoding="utf-8").read(), py_path, "exec")
    except SyntaxError as e:
        if bak_py:
            shutil.copy2(bak_py, py_path)
        sys.exit("kundalik.py sintaksis xatosi bilan keldi, o'rnatish bekor qilindi: %s" % e)

    env_path = os.path.join(INSTALL_DIR, ".env")
    if not os.path.exists(env_path):
        with open(env_path, "w") as f:
            f.write("KUNDALIK_PORT=%s\nKUNDALIK_DATA=%s\n" % (PORT, DATA_DIR))
        os.chmod(env_path, 0o600)

    is_first_run = not os.path.exists(os.path.join(DATA_DIR, "kundalik.db"))
    admin_pin = None
    if is_first_run:
        print("Birinchi marta o'rnatish - boshqaruvchi hisobi yaratilmoqda...")
        probe = (
            "import os, sys\n"
            "sys.path.insert(0, %r)\n"
            "os.environ['KUNDALIK_DATA'] = %r\n"
            "import kundalik\n"
            "pin = kundalik.create_admin_if_missing()\n"
            "print(pin or '')\n"
        ) % (INSTALL_DIR, DATA_DIR)
        r = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
        out = (r.stdout or "").strip().splitlines()
        admin_pin = out[-1] if out else None
        if r.returncode != 0:
            print("  Ogohlantirish: boshlang'ich hisob yaratilmadi, xizmat ishga tushganda avtomatik yaratiladi.")
            print("  " + (r.stderr or "")[-400:])
            admin_pin = None

    unit = """[Unit]
Description=Onlayn kundalik
After=network.target

[Service]
Type=simple
WorkingDirectory=%s
EnvironmentFile=%s
ExecStart=%s %s
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
""" % (INSTALL_DIR, env_path, sys.executable, py_path)

    with open(UNIT_PATH, "w") as f:
        f.write(unit)

    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "enable", SERVICE], check=True)
    subprocess.run(["systemctl", "restart", SERVICE], check=True)

    ufw_allow(PORT)

    print("Tekshirilmoqda...")
    if not health_check(PORT):
        print("XIZMAT ISHGA TUSHMADI. Qaytarilmoqda...")
        subprocess.run(["systemctl", "stop", SERVICE], check=False)
        if bak_py:
            shutil.copy2(bak_py, py_path)
        if bak_html:
            shutil.copy2(bak_html, html_path)
        sys.exit("O'rnatish muvaffaqiyatsiz tugadi. Jurnalni ko'ring: journalctl -u %s -n 50 --no-pager" % SERVICE)

    caddy_add(PORT)
    ip = server_ip()
    print("")
    print("=== Tayyor ===")
    print("Manzil: https://kundalik.162-250-122-181.sslip.io")
    print("Zaxira manzil: http://%s:%s" % (ip, PORT))
    if admin_pin:
        print("Boshqaruvchi hisobi:")
        print("  Login: admin")
        print("  PIN:   %s" % admin_pin)
        print("Bu ma'lumotni saqlab qo'ying.")
    elif is_first_run:
        print("Boshqaruvchi login/PIN uchun qarang: journalctl -u %s -n 30 --no-pager" % SERVICE)
    else:
        print("Xizmat yangilandi (ma'lumotlar bazasi saqlanib qoldi).")


if __name__ == "__main__":
    main()
