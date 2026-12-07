"""Xabarlarni ko'rsatish yordamchilari (matn/rasm almashtirish)."""
import os

from . import core, db
from .tg import TgError

BOT = None


def set_bot(b):
    global BOT
    BOT = b


def photo_ref(p):
    """Mahsulot rasmi: avval Telegram file_id, bo'lmasa fayl yo'li."""
    if p["photo_id"]:
        return p["photo_id"]
    if p["photo"] and os.path.isfile(p["photo"]):
        return p["photo"]
    return None


def remember_photo(pid, fid):
    if fid:
        db.x("UPDATE products SET photo_id=? WHERE id=?", (fid, pid))


def show(msg, text, kb=None, photo=None, pid=None):
    """Callback bosilgan xabarni (msg) yangi matn yoki rasm bilan almashtiradi."""
    chat, mid = msg["chat"]["id"], msg["message_id"]
    is_photo = bool(msg.get("photo"))
    if photo:
        if is_photo and not os.path.isfile(str(photo)):
            r = BOT.try_call("editMessageMedia", chat_id=chat, message_id=mid,
                             media={"type": "photo", "media": photo, "caption": text, "parse_mode": "HTML"}, reply_markup=kb)
            if r:
                return
        BOT.delete(chat, mid)
        m, fid = BOT.send_photo(chat, photo, text, kb)
        if pid:
            remember_photo(pid, fid)
        return
    if is_photo:
        BOT.delete(chat, mid)
        BOT.send(chat, text, kb)
        return
    BOT.edit(chat, mid, text, kb)
