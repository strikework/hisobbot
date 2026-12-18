# Telegram Attendance Bot

Telegram guruhidagi davomad xabarlarini avtomatik o'qib, ishlangan soatni hisoblaydi va Google Sheets'ga yozadi.

**Stack:** Python 3.11+, aiogram 3, gspread, APScheduler, SQLite, python-dotenv.

## 1. Xabar formati

```
01.12.2026 08:00/20:00 02.12.2026 08:00/17:00 03.12.2026 08:00/12:00 06.12.2026 График
```

- Xabar **sana bilan boshlanishi** kerak (oddiy suhbat xabarlari e'tiborsiz qoldiriladi).
- Har sanadan keyin `HH:MM/HH:MM` yoki `График` (dam olish kuni — jadvalga yozilmaydi) turadi.
- Bir xabarda bir necha kun bo'lishi mumkin; yangi qatordan ham boshlash mumkin.
- Sana ajratuvchisi: `.`, `/` yoki `-`; vaqt orasida `/`, `-`, `–`.
- Xatolik bo'lsa bot sababini yozadi; to'g'ri kunlar baribir saqlanadi.
- Xabar **tahrirlansa** yoki shu sanaga **qayta yuborilsa**, yozuv yangilanadi (takror yaratilmaydi); tahrirda olib tashlangan sanalar o'chiriladi.

### Hisoblash

| Ketish vaqti | Chegirma |
|---|---|
| ≤ 12:00 | 0 soat |
| 12:01 – 16:00 | 0.5 soat |
| 16:01 dan keyin | 1 soat |

`worked_hours = (ketish − kelish) − chegirma` (08:00–17:00 = 8, 08:00–20:00 = 11, 08:00–14:00 = 5.5).
Ketish vaqti kelishdan keyin bo'lmasa yoki chegirmadan keyin soat 0 bo'lsa — xatolik.

## 2. Telegram bot yaratish va guruhga qo'shish

1. Telegram'da **@BotFather** → `/newbot` → nom va username bering → **token**ni oling (`BOT_TOKEN`).
2. **Muhim:** BotFather → `/mybots` → botingiz → *Bot Settings* → *Group Privacy* → **Turn off**.
   (Aks holda bot guruhdagi oddiy xabarlarni ko'rmaydi.) Yoki botni guruhda **administrator** qiling.
3. Botni guruhga qo'shing (Guruh → Add member).
4. Guruhda `/chatid` yuboring — bot chat ID'ni ko'rsatadi (`-100...`). Uni `.env` dagi `GROUP_CHAT_ID` ga yozing.
5. O'z Telegram ID'ingizni @userinfobot dan bilib, `ADMIN_IDS` ga yozing.
6. Admin buyruqlarini (`/users`, `/export`) botga **shaxsiy chatda** yuboring (avval botga `/start` bosing).

## 3. Google Sheets API ulash

1. https://console.cloud.google.com → yangi **Project** yarating.
2. *APIs & Services → Library* → **Google Sheets API** va **Google Drive API** ni *Enable* qiling.
3. *APIs & Services → Credentials → Create credentials → Service account* → nom bering → *Done*.
4. Service account'ni oching → *Keys → Add key → Create new key → JSON* → fayl yuklanadi.
5. Faylni `credentials/service_account.json` nomi bilan loyiha ichiga qo'ying (**GitHub'ga yuklamang** — `.gitignore` himoya qiladi).
6. https://sheets.google.com da yangi bo'sh jadval yarating. URL'dagi `/d/<ID>/edit` qismidagi **ID** ni `GOOGLE_SHEET_ID` ga yozing.
7. Jadvalda **Share** → JSON ichidagi `client_email` manzilini **Editor** huquqi bilan qo'shing (jadval faqat shu manzilga ulashiladi).
8. Bot birinchi ishga tushganda `Attendance` va `Summary` varaqlarini o'zi yaratadi/sarlavhalarini yozadi.

## 4. O'rnatish va ishga tushirish

```bash
cp .env.example .env        # Windows: copy .env.example .env   — keyin .env ni to'ldiring
python -m venv .venv
```

**Linux:**
```bash
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### Linux serverda doimiy ishlatish (systemd)

```bash
sudo cp -r . /opt/attendance_bot && cd /opt/attendance_bot
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
sudo useradd -r botuser; sudo chown -R botuser /opt/attendance_bot
sudo cp deploy/attendance-bot.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now attendance-bot
journalctl -u attendance-bot -f        # jonli loglar
```

### Windows serverda doimiy ishlatish

- **Task Scheduler:** *Create Task* → *Trigger: At startup* → *Action:* `C:\attendance_bot\.venv\Scripts\python.exe`, argument `main.py`, *Start in:* `C:\attendance_bot`; "Run whether user is logged on or not" va "Restart on failure" ni yoqing.
- yoki **NSSM**: `nssm install AttendanceBot` → shu python va `main.py` ni ko'rsating.

## 5. Buyruqlar

| Buyruq | Kim | Vazifa |
|---|---|---|
| `/start`, `/help` | hamma | yo'riqnoma |
| `/report` | guruh a'zolari, adminlar | bugungi davomad |
| `/month [MM.YYYY]` | guruh a'zolari, adminlar | oy hisoboti |
| `/total` | guruh a'zolari, adminlar | umumiy soatlar |
| `/chatid` | hamma | chat ID |
| `/admin` (`/admin sync`) | admin | panel / Sheets'ni majburan sinxronlash |
| `/users` | admin (shaxsiy chat) | xodimlar ro'yxati |
| `/export` | admin (shaxsiy chat) | barcha yozuvlar CSV |

Hisobot buyruqlari ishchi guruhdan tashqarida (adminlardan boshqaga) ishlamaydi.

## 6. Eslatmalar

Har kuni **Asia/Tashkent** vaqti bilan **12:00** va **20:30** da guruhga eslatma yuboriladi (APScheduler). 20:30 eslatmasida bugun ma'lumot yubormaganlar ro'yxati ham bo'ladi.
Bot qayta ishga tushganda cron joblar qayta ro'yxatdan o'tadi; agar eslatma vaqtidan 2 soatdan kam o'tgan va hali yuborilmagan bo'lsa (SQLite jurnali bo'yicha), darhol yuboriladi — ikki marta yuborilmaydi.

## 7. Arxitektura va xatoliklar

```
Telegram → handlers/messages.py → services/parser.py → services/calculator.py
                                   ↓
                         database/db.py (SQLite: dedup + navbat)
                                   ↓  (fon topshiriq + har 2 daqiqada qayta urinish)
                         services/google_sheets.py → Attendance, Summary
```

- **Kalit** `(sana, Telegram_ID)`: har xodim uchun har sana bitta yozuv; bir foydalanuvchi boshqasining yozuviga tegolmaydi. Username bo'lmasa ustun bo'sh qoladi, bog'lash ID orqali.
- **Google Sheets ishlamasa:** yozuvlar SQLite navbatida qoladi, har 2 daqiqada qayta uriniladi; botni qayta ishga tushirganda ham yuboriladi. `/report`, `/month`, `/total` mahalliy nusxadan o'qiydi, shuning uchun Sheets o'chiq paytda ham ishlaydi.
- **Bir vaqtda ko'p xabar:** SQLite lock + upsert + versiya tekshiruvi (sinxron paytida o'zgargan yozuv yo'qolmaydi).
- **Summary** varag'i har sinxronlashda SQLite asosida qayta yoziladi (jami soat, kunlar, joriy oy). Attendance varag'idagi qo'lda o'zgartirishlar SQLite'ga qaytmaydi — o'zgartirishni Telegram orqali (xabarni tahrirlab) kiriting.
- **Anonim administrator** (guruhni "anonim" yuborish) nomidan kelgan xabar jo'natuvchisini aniqlab bo'lmaydi — e'tiborsiz qoldiriladi.
- **Xavfsizlik:** token `.env` da; `credentials/`, `.env`, `data/`, `logs/` `.gitignore` da; admin Telegram ID orqali aniqlanadi; muhim amallar (`logs/bot.log`) ga yoziladi.

## 8. Testlar

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

`tests/test_calculator.py` — hisoblash va chegaralar (12:00, 12:01, 16:00, 16:01);
`tests/test_parser.py` — namunaviy va noto'g'ri xabarlar (sana/vaqt formati, kelish/ketish tartibi, bo'sh vaqt, takroriy sana);
`tests/test_database.py` — takrorlanmaslik, foydalanuvchilar izolyatsiyasi, tahrir, sinxron navbati;
`tests/test_sheets_logic.py` — Sheets'ga yozish mantiqi (soxta varaq bilan);
`tests/test_handler_flow.py` — xabar → DB oqimi (username'siz foydalanuvchi, xato javobi, tahrir).
