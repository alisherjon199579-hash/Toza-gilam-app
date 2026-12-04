#!/usr/bin/env python3
"""Minimal order-intake server for the Toza Gilam website.
Receives POST /api/buyurtma with JSON {ism, telefon, manzil, izoh}
and forwards it as a Telegram message via the existing bot.
No third-party dependencies: uses only the Python standard library.
"""
import json
import os
import urllib.request
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
PORT = int(os.environ.get("PORT", "8091"))


def send_telegram(text: str) -> bool:
    if not BOT_TOKEN or not CHAT_ID:
        print("BOT_TOKEN yoki CHAT_ID sozlanmagan")
        return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    try:
        with urllib.request.urlopen(url, data=data, timeout=10) as resp:
            return resp.status == 200
    except Exception as e:
        print("Telegramga yuborishda xato:", e)
        return False


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/buyurtma":
            self.send_response(404)
            self._cors()
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}

        ism = str(payload.get("ism", "")).strip()[:200]
        telefon = str(payload.get("telefon", "")).strip()[:50]
        manzil = str(payload.get("manzil", "")).strip()[:300]
        izoh = str(payload.get("izoh", "")).strip()[:500]

        if not ism or not telefon:
            self.send_response(400)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": False, "error": "ism va telefon kerak"}).encode())
            return

        text = (
            "\U0001F6CE Saytdan yangi buyurtma!\n\n"
            f"Ism: {ism}\n"
            f"Telefon: {telefon}\n"
            f"Manzil: {manzil or '-'}\n"
            f"Izoh: {izoh or '-'}"
        )
        ok = send_telegram(text)

        self.send_response(200 if ok else 502)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": ok}).encode())

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Buyurtma serveri {PORT}-portda ishga tushdi")
    server.serve_forever()
