
"""Telegram Attendance Bot — kirish nuqtasi."""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from aiohttp import web
from aiogram import Bot, Dispatcher

from config import load_settings
from database.db import Database
from handlers import admin, commands, messages
from services.google_sheets import SheetsService
from services.reminder import catch_up_reminders, setup_scheduler
from utils.logger import setup_logging

log = logging.getLogger(__name__)


async def health(request):
    return web.Response(text="Bot ishlayapti!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    log.info("HTTP server %s-portda ishga tushdi", port)
    return runner


async def main() -> None:
    settings = load_settings()
    setup_logging(settings.log_file)
    log.info("Bot ishga tushmoqda (vaqt zonasi: %s)", settings.timezone)

    db = Database(settings.db_path, settings.timezone)
    await db.init()

    sheets = SheetsService(settings)
    bot = Bot(token=settings.bot_token)

    dp = Dispatcher(db=db, sheets=sheets, settings=settings)
    dp.include_router(commands.router)
    dp.include_router(admin.router)
    dp.include_router(messages.router)

    scheduler = setup_scheduler(bot, db, sheets, settings)
    scheduler.start()

    web_runner = None

    try:
        web_runner = await start_web_server()

        await catch_up_reminders(bot, db, settings)
        sheets.schedule_sync(db)

        me = await bot.get_me()
        log.info("Bot: @%s", me.username)

        await dp.start_polling(
            bot,
            allowed_updates=["message", "edited_message"]
        )

    finally:
        if web_runner:
            await web_runner.cleanup()

        scheduler.shutdown(wait=False)
        await bot.session.close()
        await db.close()
        log.info("Bot to'xtatildi")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
