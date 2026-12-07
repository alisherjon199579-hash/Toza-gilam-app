"""Telegram Bot API bilan ishlash: qayta urinish, tezlik cheklovi, fayl yuborish."""
import json
import logging
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid

log = logging.getLogger("ff.tg")

API = os.getenv("TG_API", "https://api.telegram.org")

# --- IPv6 sekinlashuvini oldini olish: faqat IPv4 va DNS keshi -----------------
_orig_gai = socket.getaddrinfo
_dns = {}


def _gai(host, port, family=0, type=0, proto=0, flags=0):
    if host in ("localhost", "127.0.0.1"):
        return _orig_gai(host, port, family, type, proto, flags)
    key = (host, port)
    hit = _dns.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    res = _orig_gai(host, port, socket.AF_INET, type, proto, flags)
    _dns[key] = (time.time() + 300, res)
    return res


socket.getaddrinfo = _gai


class Rate:
    """Soniyasiga ~25 ta xabar (Telegram chegarasi ~30)."""

    def __init__(self, per_sec=25):
        self.per = per_sec
        self.t = time.monotonic()
        self.tokens = per_sec
        self.lock = threading.Lock()

    def take(self):
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.per, self.tokens + (now - self.t) * self.per)
                self.t = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    return
                wait = (1 - self.tokens) / self.per
            time.sleep(wait)


RATE = Rate()


class TgError(Exception):
    def __init__(self, code, desc, params=None):
        super().__init__("%s: %s" % (code, desc))
        self.code, self.desc, self.params = code, desc, params or {}


class Bot:
    def __init__(self, token):
        self.token = token
        self.base = "%s/bot%s/" % (API, token)
        self.me = None

    # -- past daraja -----------------------------------------------------------
    def _post(self, method, data, files=None, timeout=40):
        if files:
            boundary = uuid.uuid4().hex
            body = b""
            for k, v in data.items():
                if v is None:
                    continue
                if not isinstance(v, (str, int, float)):
                    v = json.dumps(v, ensure_ascii=False)
                body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode()
            for k, (fname, content, ctype) in files.items():
                body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                         % (boundary, k, fname, ctype)).encode() + content + b"\r\n"
            body += ("--%s--\r\n" % boundary).encode()
            req = urllib.request.Request(self.base + method, data=body,
                                         headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
        else:
            payload = {k: (v if isinstance(v, (str, int, float, bool)) else json.dumps(v, ensure_ascii=False))
                       for k, v in data.items() if v is not None}
            req = urllib.request.Request(self.base + method, data=json.dumps(payload, ensure_ascii=False).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode())
            except Exception:
                return {"ok": False, "error_code": e.code, "description": str(e)}

    def call(self, method, retries=3, files=None, **params):
        last = None
        for i in range(retries):
            if method != "getUpdates":
                RATE.take()
            try:
                res = self._post(method, params, files, timeout=70 if method == "getUpdates" else 40)
            except Exception as e:  # tarmoq xatosi
                last = TgError(0, repr(e))
                time.sleep(min(2 ** i, 8))
                continue
            if res.get("ok"):
                return res.get("result")
            code = res.get("error_code", 0)
            desc = res.get("description", "")
            rp = res.get("parameters") or {}
            last = TgError(code, desc, rp)
            if code == 429:
                time.sleep(min(rp.get("retry_after", 1) + 0.5, 30))
                continue
            if code >= 500:
                time.sleep(min(2 ** i, 8))
                continue
            break
        raise last

    def try_call(self, method, **params):
        """Xato bo'lsa None qaytaradi (masalan, foydalanuvchi botni bloklagan)."""
        try:
            return self.call(method, **params)
        except TgError as e:
            if e.code not in (400, 403):
                log.warning("%s xato: %s", method, e)
            return None

    # -- qulay metodlar ----------------------------------------------------------
    def send(self, chat, text, kb=None, **kw):
        return self.try_call("sendMessage", chat_id=chat, text=text, parse_mode="HTML",
                             reply_markup=kb, disable_web_page_preview=True, **kw)

    def edit(self, chat, mid, text, kb=None):
        r = self.try_call("editMessageText", chat_id=chat, message_id=mid, text=text, parse_mode="HTML",
                          reply_markup=kb, disable_web_page_preview=True)
        return r

    def edit_caption(self, chat, mid, text, kb=None):
        return self.try_call("editMessageCaption", chat_id=chat, message_id=mid, caption=text, parse_mode="HTML",
                             reply_markup=kb)

    def edit_kb(self, chat, mid, kb=None):
        return self.try_call("editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup=kb or {"inline_keyboard": []})

    def delete(self, chat, mid):
        return self.try_call("deleteMessage", chat_id=chat, message_id=mid)

    def answer(self, cb_id, text=None, alert=False):
        return self.try_call("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=alert)

    def send_photo(self, chat, photo, caption, kb=None):
        """photo: file_id yoki fayl yo'li. Natija: (message, file_id)."""
        if photo and os.path.isfile(photo):
            with open(photo, "rb") as f:
                content = f.read()
            m = self.try_call_files("sendPhoto", {"chat_id": chat, "caption": caption, "parse_mode": "HTML",
                                                   "reply_markup": kb}, {"photo": (os.path.basename(photo), content, "image/jpeg")})
        else:
            m = self.try_call("sendPhoto", chat_id=chat, photo=photo, caption=caption, parse_mode="HTML", reply_markup=kb)
        fid = None
        if m and m.get("photo"):
            fid = m["photo"][-1]["file_id"]
        return m, fid

    def try_call_files(self, method, data, files):
        try:
            return self.call(method, files=files, **data)
        except TgError as e:
            log.warning("%s xato: %s", method, e)
            return None

    def send_document(self, chat, name, content, caption=""):
        return self.try_call_files("sendDocument", {"chat_id": chat, "caption": caption},
                                   {"document": (name, content, "application/octet-stream")})
