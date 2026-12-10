from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, ErrorEvent

from bot.config import load_config
from bot.db import Database
from bot.handlers import admin, user
from bot.services.cryptobot import CryptoBot
from bot.services.platega import Platega
from bot.services.seller import Seller
from bot.services.stars import build_source
from bot.ui import PremiumFallbackMiddleware


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    source = build_source(cfg)  # fails fast on a half-configured Fragment setup
    db = Database(cfg.db_path)
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(PremiumFallbackMiddleware())
    platega = Platega(cfg.platega_base, cfg.platega_merchant_id, cfg.platega_secret) if cfg.platega_enabled else None
    crypto = CryptoBot(cfg.cryptobot_token, cfg.cryptobot_testnet, cfg.cryptobot_assets) if cfg.cryptobot_token else None
    tasks: list[asyncio.Task] = []
    try:
        await db.connect()
        me = await bot.get_me()
        seller = Seller(bot, db, cfg, source, platega, crypto)
        dp = Dispatcher(storage=MemoryStorage())
        dp["db"], dp["cfg"], dp["seller"] = db, cfg, seller
        dp.include_routers(admin.router, user.router)

        @dp.errors()
        async def on_error(event: ErrorEvent) -> bool:
            logging.exception("Unhandled error on update %s", event.update.update_id, exc_info=event.exception)
            call = event.update.callback_query
            if call:
                with contextlib.suppress(Exception):
                    await call.answer("Что-то пошло не так, попробуй ещё раз", show_alert=True)
            return True

        await bot.set_my_commands([BotCommand(command="start", description="Купить звёзды"),
                                   BotCommand(command="admin", description="Админ-панель")])
        logging.info("Stars source: %s · SBP: %s · CryptoBot: %s", source.name,
                     "Platega" if platega else ("demo" if cfg.demo_payments else "off"),
                     ("testnet" if cfg.cryptobot_testnet else "on") if crypto else ("demo" if cfg.demo_payments else "off"))
        if cfg.demo_payments:
            logging.warning("DEMO_PAYMENTS=1: the 'demo payment' button is ON. Never use this in production!")
        tasks = [asyncio.create_task(seller.run_delivery()), asyncio.create_task(seller.run_payments())]
        logging.info("Bot @%s started", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for t in tasks:
            t.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await t
        for c in (platega, crypto, source):
            if c:
                await c.close()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
