#!/usr/bin/env python3
"""Instagram / YouTube video+MP3 yuklovchi Telegram bot.
Foydalanuvchi havola yuboradi -> bot "Video" yoki "MP3" tugmasini taklif qiladi ->
yt-dlp bilan yuklaydi -> Telegramga yuboradi -> vaqtinchalik faylni o'chiradi.
Minimal tashqi bog'liqlik: requests, yt-dlp (pip), ffmpeg (apt, mp3 uchun).
"""
import os
import re
import json
import time
import uuid
import shutil
import sqlite3
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import requests
import yt_dlp

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN environment o'zgaruvchisi sozlanmagan")

ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
TMP_ROOT = "/tmp/mediabot"
DB_PATH = "/opt/mediabot/users.db"
MAX_BYTES = 49 * 1024 * 1024  # Telegram bot API fayl yuborish chegarasi atrofida xavfsiz zaxira bilan

db_lock = threading.Lock()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                first_seen INTEGER
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                kind TEXT,
                ts INTEGER
            )"""
        )


def record_user(message):
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    if chat_id is None:
        return
    with db_lock, sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (chat_id, username, first_name, first_seen) VALUES (?, ?, ?, ?)",
            (chat_id, chat.get("username", ""), chat.get("first_name", ""), int(time.time())),
        )


def record_download(chat_id, kind):
    with db_lock, sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO downloads (chat_id, kind, ts) VALUES (?, ?, ?)",
            (chat_id, kind, int(time.time())),
        )


def get_stats():
    with db_lock, sqlite3.connect(DB_PATH) as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_downloads = conn.execute("SELECT COUNT(*) FROM downloads").fetchone()[0]
        today_start = int(time.time()) - 24 * 3600
        today_users = conn.execute(
            "SELECT COUNT(*) FROM users WHERE first_seen >= ?", (today_start,)
        ).fetchone()[0]
    return total_users, total_downloads, today_users

URL_RE = re.compile(
    r"(https?://(?:www\.)?(?:instagram\.com|youtu\.be|(?:m\.|music\.)?youtube\.com)\S+)",
    re.IGNORECASE,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("mediabot")

# so'rov_id -> {"url": str, "chat_id": int}
pending = {}
pending_lock = threading.Lock()

# admin reklama yuborish kutilayotgan chat_id'lar
broadcast_pending = set()
broadcast_lock = threading.Lock()

executor = ThreadPoolExecutor(max_workers=4)


def api(method, **params):
    try:
        r = requests.post(f"{API}/{method}", data=params, timeout=30)
        return r.json()
    except Exception as e:
        log.error("API xato (%s): %s", method, e)
        return {}


def api_file(method, file_field, file_path, **params):
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                f"{API}/{method}",
                data=params,
                files={file_field: f},
                timeout=300,
            )
        return r.json()
    except Exception as e:
        log.error("Fayl yuborishda xato (%s): %s", method, e)
        return {}


def send_message(chat_id, text, reply_markup=None, reply_to=None):
    params = {"chat_id": chat_id, "text": text}
    if reply_markup:
        params["reply_markup"] = json.dumps(reply_markup)
    if reply_to:
        params["reply_to_message_id"] = reply_to
    return api("sendMessage", **params)


def edit_message(chat_id, message_id, text):
    return api("editMessageText", chat_id=chat_id, message_id=message_id, text=text)


def get_all_user_ids(exclude=None):
    with db_lock, sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT chat_id FROM users").fetchall()
    ids = [r[0] for r in rows]
    if exclude is not None:
        ids = [i for i in ids if str(i) != str(exclude)]
    return ids


def broadcast_message(admin_chat_id, message_id):
    user_ids = get_all_user_ids(exclude=admin_chat_id)
    sent = 0
    failed = 0
    for uid in user_ids:
        resp = api("copyMessage", chat_id=uid, from_chat_id=admin_chat_id, message_id=message_id)
        if resp.get("ok"):
            sent += 1
        else:
            failed += 1
        time.sleep(0.05)
    send_message(
        admin_chat_id,
        f"Reklama yuborildi.\nQabul qildi: {sent}\nXato: {failed}",
    )


def handle_message(message):
    chat_id = message["chat"]["id"]
    is_admin = bool(ADMIN_ID) and str(chat_id) == ADMIN_ID

    if is_admin:
        with broadcast_lock:
            awaiting = chat_id in broadcast_pending
        if awaiting:
            with broadcast_lock:
                broadcast_pending.discard(chat_id)
            send_message(chat_id, "Yuborilmoqda, biroz kuting...")
            executor.submit(broadcast_message, chat_id, message["message_id"])
            return

    text = message.get("text", "") or ""
    record_user(message)

    if text.strip() == "/stats":
        if is_admin:
            total_users, total_downloads, today_users = get_stats()
            send_message(
                chat_id,
                f"Jami foydalanuvchilar: {total_users}\n"
                f"Bugun qo'shilganlar: {today_users}\n"
                f"Jami yuklab olishlar: {total_downloads}",
            )
        return

    if text.strip() == "/reklama":
        if is_admin:
            with broadcast_lock:
                broadcast_pending.add(chat_id)
            send_message(
                chat_id,
                "Reklama uchun matn, rasm yoki video yuboring — men uni barcha foydalanuvchilarga yuboraman.",
            )
        return

    if text.strip() in ("/start", "/help"):
        send_message(
            chat_id,
            "Assalomu alaykum! Instagram yoki YouTube havolasini yuboring — video yoki MP3 qilib beraman.",
        )
        return

    if not text:
        # reklama kutilmayotgan holatda matnsiz (rasm/video) xabarlarga e'tibor bermaymiz
        return

    m = URL_RE.search(text)
    if not m:
        send_message(
            chat_id,
            "Instagram yoki YouTube havolasini yuboring — video yoki MP3 qilib beraman.",
        )
        return
    url = m.group(1)
    req_id = uuid.uuid4().hex[:10]
    with pending_lock:
        pending[req_id] = {"url": url, "chat_id": chat_id}

    keyboard = {
        "inline_keyboard": [[
            {"text": "🎥 Video", "callback_data": f"v:{req_id}"},
            {"text": "🎵 MP3", "callback_data": f"a:{req_id}"},
        ]]
    }
    send_message(chat_id, "Qanday shaklda yuklab beray?", reply_markup=keyboard, reply_to=message["message_id"])


def download_video(url, outdir):
    opts = {
        "outtmpl": os.path.join(outdir, "%(title).60s.%(ext)s"),
        "format": "best[filesize<48M][ext=mp4]/best[height<=480]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = ydl.prepare_filename(info)
        if not os.path.exists(path):
            # ba'zida kengaytma merge tufayli o'zgaradi
            base, _ = os.path.splitext(path)
            for ext in (".mp4", ".mkv", ".webm"):
                if os.path.exists(base + ext):
                    path = base + ext
                    break
        return path, info.get("title", "video")


def download_audio(url, outdir):
    opts = {
        "outtmpl": os.path.join(outdir, "%(title).60s.%(ext)s"),
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "128",
        }],
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = ydl.prepare_filename(info)
        base, _ = os.path.splitext(path)
        mp3_path = base + ".mp3"
        if os.path.exists(mp3_path):
            path = mp3_path
        return path, info.get("title", "audio")


def process_request(req_id, kind, chat_id, status_message_id):
    with pending_lock:
        item = pending.pop(req_id, None)
    if not item:
        edit_message(chat_id, status_message_id, "Bu so'rov muddati o'tgan, havolani qayta yuboring.")
        return

    url = item["url"]
    outdir = os.path.join(TMP_ROOT, uuid.uuid4().hex)
    os.makedirs(outdir, exist_ok=True)
    try:
        edit_message(chat_id, status_message_id, "Yuklanmoqda, biroz kuting...")
        if kind == "v":
            path, title = download_video(url, outdir)
        else:
            path, title = download_audio(url, outdir)

        if not os.path.exists(path):
            raise RuntimeError("fayl topilmadi")

        size = os.path.getsize(path)
        if size > MAX_BYTES:
            edit_message(
                chat_id, status_message_id,
                "Fayl hajmi juda katta (Telegram cheklovi ~50MB). Qisqaroq video bilan urinib ko'ring.",
            )
            return

        edit_message(chat_id, status_message_id, "Yuborilmoqda...")
        if kind == "v":
            api_file("sendVideo", "video", path, chat_id=chat_id, caption=title[:1024])
        else:
            api_file("sendAudio", "audio", path, chat_id=chat_id, title=title[:64])

        record_download(chat_id, kind)
        edit_message(chat_id, status_message_id, "Tayyor ✅")
    except Exception as e:
        log.exception("Yuklab olishda xato")
        edit_message(chat_id, status_message_id, f"Xatolik yuz berdi: havola noto'g'ri yoki video yopiq bo'lishi mumkin.")
    finally:
        shutil.rmtree(outdir, ignore_errors=True)


def handle_callback(callback_query):
    data = callback_query.get("data", "")
    chat_id = callback_query["message"]["chat"]["id"]
    message_id = callback_query["message"]["message_id"]
    api("answerCallbackQuery", callback_query_id=callback_query["id"])

    if ":" not in data:
        return
    kind, req_id = data.split(":", 1)
    edit_message(chat_id, message_id, "Qabul qilindi, yuklanmoqda...")
    executor.submit(process_request, req_id, kind, chat_id, message_id)


def set_bot_commands():
    default_commands = [
        {"command": "start", "description": "Botni ishga tushirish"},
        {"command": "help", "description": "Yordam"},
    ]
    api("setMyCommands", commands=json.dumps(default_commands))

    if ADMIN_ID:
        admin_commands = default_commands + [
            {"command": "stats", "description": "Statistika"},
            {"command": "reklama", "description": "Reklama yuborish"},
        ]
        try:
            api(
                "setMyCommands",
                commands=json.dumps(admin_commands),
                scope=json.dumps({"type": "chat", "chat_id": int(ADMIN_ID)}),
            )
        except ValueError:
            log.error("ADMIN_ID noto'g'ri formatda, admin buyruqlari o'rnatilmadi")


def main_loop():
    os.makedirs(TMP_ROOT, exist_ok=True)
    init_db()
    set_bot_commands()
    offset = 0
    log.info("Bot ishga tushdi (uzun so'rov rejimida)")
    while True:
        try:
            resp = api("getUpdates", offset=offset, timeout=30)
            for update in resp.get("result", []):
                offset = update["update_id"] + 1
                if "message" in update:
                    executor.submit(handle_message, update["message"])
                elif "callback_query" in update:
                    executor.submit(handle_callback, update["callback_query"])
        except Exception as e:
            log.error("Asosiy tsiklda xato: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main_loop()
