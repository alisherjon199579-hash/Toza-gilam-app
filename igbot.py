#!/usr/bin/env python3
"""Toza Gilam — Instagram avto-javob boti (DM + izohlar). Tashqi kutubxonasiz."""
import hashlib, hmac, json, logging, os, re, sqlite3, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
IG_TOKEN = os.getenv("IG_TOKEN", "")
APP_SECRET = os.getenv("APP_SECRET", "")
VERIFY = os.getenv("VERIFY_TOKEN", "")
TG_TOKEN = os.getenv("TG_TOKEN", "")
TG_CHAT = os.getenv("TG_CHAT", "")
PORT = int(os.getenv("PORT", "8099"))
DB = os.getenv("DB_PATH", "/var/lib/igbot/ig.db")
GRAPH = os.getenv("IG_API", "https://graph.instagram.com/v21.0")
TG_API = os.getenv("TG_API", "https://api.telegram.org")
CFG = os.getenv("REPLIES", os.path.join(HERE, "replies.json"))
log = logging.getLogger("igbot")
_l = threading.local()


def db():
    c = getattr(_l, "c", None)
    if c is None:
        os.makedirs(os.path.dirname(DB), exist_ok=True)
        c = _l.c = sqlite3.connect(DB, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY, ts REAL);
          CREATE TABLE IF NOT EXISTS st(uid TEXT PRIMARY KEY, step TEXT, data TEXT, ts REAL);
          CREATE TABLE IF NOT EXISTS hand(uid TEXT PRIMARY KEY, ts REAL);
          CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT, name TEXT, phone TEXT, addr TEXT, note TEXT, ts TEXT);""")
    return c


def cfg():
    with open(CFG, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- tarmoq
def http(url, data=None, headers=None, method=None):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, body, headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")
    except Exception as e:
        log.warning("HTTP xato %s: %s", url.split("?")[0], getattr(e, "read", lambda: b"")()[:200] or e)
        return None


def ig_send(uid=None, text="", comment_id=None):
    rec = {"comment_id": comment_id} if comment_id else {"id": uid}
    return http(GRAPH + "/me/messages", json.dumps({"recipient": rec, "message": {"text": text[:1000]}}).encode(),
                {"Content-Type": "application/json", "Authorization": "Bearer " + IG_TOKEN})


def ig_comment_reply(cid, text):
    return http(GRAPH + "/%s/replies" % cid, {"message": text}, {"Authorization": "Bearer " + IG_TOKEN})


def tg(text):
    if TG_TOKEN and TG_CHAT:
        http("%s/bot%s/sendMessage" % (TG_API, TG_TOKEN),
             json.dumps({"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}).encode(),
             {"Content-Type": "application/json"})


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- matn tahlili
def norm(t):
    t = (t or "").lower()
    t = t.replace("ʻ", "'").replace("’", "'").replace("`", "'").replace("ё", "е")
    return t


def intent(text):
    t = norm(text)
    for name, words in cfg()["intents"].items():
        for w in words:
            if (re.search(r"(?<!\w)%s(?!\w)" % re.escape(w), t) if len(w) <= 3 else w in t):
                return name
    return None


def phone(text):
    d = re.sub(r"\D", "", text or "")
    if len(d) == 9:
        d = "998" + d
    return "+" + d if len(d) == 12 and d.startswith("998") else None


# ---------------------------------------------------------------- suhbat
def state(uid):
    r = db().execute("SELECT step,data FROM st WHERE uid=?", (uid,)).fetchone()
    return (r["step"], json.loads(r["data"])) if r else (None, {})


def set_state(uid, step, data=None):
    if step is None:
        db().execute("DELETE FROM st WHERE uid=?", (uid,))
    else:
        db().execute("INSERT OR REPLACE INTO st VALUES(?,?,?,?)", (uid, step, json.dumps(data or {}, ensure_ascii=False), time.time()))
    db().commit()


def handoff_notify(uid, name, text, why):
    r = db().execute("SELECT ts FROM hand WHERE uid=?", (uid,)).fetchone()
    if r and time.time() - r["ts"] < 6 * 3600:
        return False
    db().execute("INSERT OR REPLACE INTO hand VALUES(?,?)", (uid, time.time()))
    db().commit()
    tg("📷 <b>Instagram: %s</b>\n👤 %s\n💬 %s\n\nInstagram ilovasida javob bering." % (why, esc(name or uid), esc(text)))
    return True


def on_dm(uid, text, name=""):
    c = cfg()
    step, data = state(uid)
    t = norm(text)
    if t.strip() in ("bekor", "отмена", "cancel", "stop", "0"):
        set_state(uid, None)
        return ig_send(uid, c["texts"]["cancel"])
    # --- buyurtma jarayoni
    if step == "name":
        data["name"] = (text or "").strip()[:60]
        set_state(uid, "phone", data)
        return ig_send(uid, c["texts"]["ask_phone"])
    if step == "phone":
        p = phone(text)
        if not p:
            return ig_send(uid, c["texts"]["bad_phone"])
        data["phone"] = p
        set_state(uid, "addr", data)
        return ig_send(uid, c["texts"]["ask_addr"])
    if step == "addr":
        data["addr"] = (text or "").strip()[:150]
        db().execute("INSERT INTO leads(uid,name,phone,addr,note,ts) VALUES(?,?,?,?,?,datetime('now','+5 hours'))",
                     (uid, data.get("name"), data["phone"], data["addr"], "instagram"))
        db().commit()
        set_state(uid, None)
        tg("🆕 <b>Instagram buyurtma</b>\n👤 %s\n📞 %s\n📍 %s\n\nMijozga qo'ng'iroq qilib, buyurtmani CRM'ga kiriting." %
           (esc(data.get("name")), esc(data["phone"]), esc(data["addr"])))
        return ig_send(uid, c["texts"]["order_done"])
    # --- oddiy savollar
    it = intent(text)
    if it == "order":
        set_state(uid, "name", {})
        return ig_send(uid, c["texts"]["ask_name"])
    if it == "operator":
        handoff_notify(uid, name, text, "operator so'radi")
        return ig_send(uid, c["texts"]["operator"])
    if it:
        return ig_send(uid, c["answers"][it])
    # tushunilmadi
    handoff_notify(uid, name, text, "savol (bot javob bera olmadi)")
    return ig_send(uid, c["texts"]["fallback"])


def on_comment(cid, text, from_id, own_id):
    if from_id and str(from_id) == str(own_id):
        return
    c = cfg()
    it = intent(text)
    if it in c["comment_intents"]:
        ig_comment_reply(cid, c["texts"]["comment_reply"])
        ig_send(comment_id=cid, text=c["answers"][it] + "\n\n" + c["texts"]["more"])


# ---------------------------------------------------------------- webhook
def seen(key):
    try:
        db().execute("INSERT INTO seen VALUES(?,?)", (key, time.time()))
        db().commit()
        return False
    except sqlite3.IntegrityError:
        return True


def process(payload):
    for entry in payload.get("entry", []):
        own = entry.get("id")
        for m in entry.get("messaging", []):
            msg = m.get("message") or {}
            if msg.get("is_echo") or not msg.get("text"):
                continue
            sender = (m.get("sender") or {}).get("id")
            if not sender or str(sender) == str(own) or seen("m" + str(msg.get("mid"))):
                continue
            try:
                on_dm(sender, msg["text"])
            except Exception:
                log.exception("DM xatosi")
        for ch in entry.get("changes", []):
            if ch.get("field") != "comments":
                continue
            v = ch.get("value", {})
            cid = v.get("id")
            if not cid or seen("c" + str(cid)) or v.get("parent_id"):
                continue
            try:
                on_comment(cid, v.get("text", ""), (v.get("from") or {}).get("id"), own)
            except Exception:
                log.exception("izoh xatosi")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body=b"ok", ct="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else body.encode())

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path.endswith("/webhook") and q.get("hub.verify_token", [""])[0] == VERIFY and VERIFY:
            return self.reply(200, q.get("hub.challenge", [""])[0])
        if u.path.endswith("/health"):
            return self.reply(200, "ok")
        self.reply(403, "forbidden")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(min(n, 1 << 20))
        sig = self.headers.get("X-Hub-Signature-256", "")
        good = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        if not APP_SECRET or not hmac.compare_digest(sig, good):
            return self.reply(403, "bad signature")
        self.reply(200)  # Meta uchun tez javob
        try:
            threading.Thread(target=process, args=(json.loads(raw),), daemon=True).start()
        except ValueError:
            pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for k in ("IG_TOKEN", "APP_SECRET", "VERIFY_TOKEN"):
        if not os.getenv(k):
            sys.exit("%s topilmadi (config.env)" % k)
    cfg()
    log.info("Instagram bot %d portda ishga tushdi", PORT)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
