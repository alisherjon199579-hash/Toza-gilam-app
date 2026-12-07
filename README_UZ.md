# Fast-food Telegram bot (professional versiya 2.0)

Hech qanday tashqi kutubxona kerak emas — faqat Python 3.8+.

## O'rnatish (VPS'da)
```
unzip fastfood-bot.zip && cd fastfood-bot
sudo bash setup.sh
```
Token va admin ID so'raladi (token chatga emas, serverga kiritiladi).
Loglar: `journalctl -u fastfood-bot -f`  •  Qayta ishga tushirish: `systemctl restart fastfood-bot`

## Imkoniyatlar
**Mijoz:** menyu (kategoriya, rasm, ➖➕), ommabop taomlar, savatcha, promokod, yetkazish/olib ketish, telefon va manzil (lokatsiya, saqlangan manzillar), naqd/karta/onlayn to'lov, keshbek bonus, buyurtmalar tarixi, qayta buyurtma, bekor qilish, baho va fikr, sevimlilar, aksiyalar.
**Oshxona:** yangi buyurtma kartasi (guruhga yoki shaxsiyga), qabul → tayyorlash → tayyor, sabab bilan bekor qilish.
**Kuryer:** «Men olaman» (faqat bitta kuryer oladi), lokatsiya, yo'lga chiqdim, yetkazildi.
**Admin (🛠 Admin panel):** statistika (kun/hafta/oy, eng ko'p sotilgan), buyurtmalar, menyu (taom/kategoriya qo'shish, narx, rasm, qoldiq, yashirish), promokodlar, aksiyalar, xabar yuborish, xodimlar, sozlamalar (ish vaqti, narxlar, keshbek, to'lov usullari), CSV hisobot, baza zaxirasi, kunlik avto-hisobot, do'konni ochish/yopish.

## Sozlamalar (config.env)
- `ADMIN_IDS`, `KITCHEN_IDS`, `COURIER_IDS` — vergul bilan ID lar (keyin bot ichidan ham qo'shish mumkin)
- `ORDER_GROUP_ID` — oshxona guruhi (botni guruhga qo'shing; ID manfiy son)
- `PROVIDER_TOKEN` — Click/Payme (BotFather → Payments), bo'sh bo'lsa onlayn to'lov o'chiq
- `TZ_OFFSET` — vaqt mintaqasi (Toshkent = 5)

Xodim ID sini bilish uchun u botga `/id` yozadi.
Eslatma: bot ichidagi barcha narxlar va matnlar admin paneldan o'zgartiriladi.
