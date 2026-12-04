#!/usr/bin/env python3
"""Instagram / YouTube video+MP3 yuklovchi Telegram bot.
Foydalanuvchi havola yuboradi -> bot "Video" yoki "MP3" tugmasini taklif qiladi ->
yt-dlp bilan yuklaydi -> Telegramga yuboradi -> vaqtinchalik faylni o'chiradi.
Minimal tashqi bog'liqlik: requests, yt-dlp (pip), ffmpeg (apt, mp3 uchun).
"""
import os
import re
import time
import uuid
import shutil
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import requests
import yt_dlp

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN environment o'zgaruvchisi sozlanmagan")

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
TMP_ROOT = "/tmp/mediabot"
MAX_BYTES = 49 * 1024 * 1024  # Telegram bot API fayl yuborish chegarasi atrofida xavfsiz zaxira bilan

URL_RE = re.compile(
    r"(https?://(?:www\.)?(?:instagram\.com|youtu\.be|(?:m\.|music\.)?youtube\.com)\S+)",
    re.IGNORECASE,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("mediabot")

# so'rov_id -> {"url": str, "chat_id": int}
pending = {}
pending_lock = threading.Lock()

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
        import json
        params["reply_markup"] = json.dumps(reply_markup)
    if reply_to:
        params["reply_to_message_id"] = reply_to
    return api("sendMessage", **params)


def edit_message(chat_id, message_id, text):
    return api("editMessageText", chat_id=chat_id, message_id=message_id, text=text)


def handle_text(message):
    chat_id = message["chat"]["id"]
    text = message.get("text", "") or ""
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


def main_loop():
    os.makedirs(TMP_ROOT, exist_ok=True)
    offset = 0
    log.info("Bot ishga tushdi (uzun so'rov rejimida)")
    while True:
        try:
            resp = api("getUpdates", offset=offset, timeout=30)
            for update in resp.get("result", []):
                offset = update["update_id"] + 1
                if "message" in update and "text" in update.get("message", {}):
                    executor.submit(handle_text, update["message"])
                elif "callback_query" in update:
                    executor.submit(handle_callback, update["callback_query"])
        except Exception as e:
            log.error("Asosiy tsiklda xato: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main_loop()
