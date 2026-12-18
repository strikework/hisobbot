"""Telegram Attendance Bot — kirish nuqtasi."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher

from config import load_settings
from database.db import Database
from handlers import admin, commands, messages
from services.google_sheets import SheetsService
from services.reminder import catch_up_reminders, setup_scheduler
from utils.logger import setup_logging

log = logging.getLogger(__name__)


async def main() -> None:
    settings = load_settings()
    setup_logging(settings.log_file)
    log.info("Bot ishga tushmoqda (vaqt zonasi: %s)", settings.timezone)

    # ===== VAQTINCHALIK TEKSHIRUV (keyin o'chirib tashlang) =====
    env_path = Path(__file__).parent / ".env"
    print("DEBUG .env yo'li:", env_path, "| mavjud:", env_path.exists())
    print("DEBUG UZUNLIK:", len(settings.bot_token))
    print("DEBUG BOSHI:", repr(settings.bot_token[:5]),
          "OXIRI:", repr(settings.bot_token[-3:]))
    # ============================================================

    db = Database(settings.db_path, settings.timezone)
    await db.init()
    sheets = SheetsService(settings)
    bot = Bot(token=settings.bot_token)

    dp = Dispatcher(db=db, sheets=sheets, settings=settings)
    dp.include_router(commands.router)
    dp.include_router(admin.router)
    dp.include_router(messages.router)  # oxirida: buyruqlar avval tekshiriladi

    scheduler = setup_scheduler(bot, db, sheets, settings)
    scheduler.start()
    await catch_up_reminders(bot, db, settings)  # qayta ishga tushganda o'tkazib yuborilganini yuboradi
    sheets.schedule_sync(db)  # oldingi ishga tushishdan qolgan navbatni yuboradi

    try:
        me = await bot.get_me()
        log.info("Bot: @%s", me.username)
        await dp.start_polling(bot, allowed_updates=["message", "edited_message"])
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        await db.close()
        log.info("Bot to'xtatildi")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass