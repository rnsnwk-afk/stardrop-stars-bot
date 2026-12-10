"""Live end-to-end test in demo mode: buyer = second test account, admin = owner account.

    ./run_e2e.sh
"""
from __future__ import annotations

import asyncio
import os
import re

from telethon import TelegramClient

BOT = os.environ["BOT_USERNAME"]
STEP = float(os.getenv("STEP", "2.5"))


def ok(cond: bool, what: str) -> None:
    if not cond:
        raise AssertionError(what)
    print(f"  ✓ {what}")


class U:
    def __init__(self, c: TelegramClient) -> None:
        self.c = c

    async def last(self, n: int = 1):
        msgs = await self.c.get_messages(BOT, limit=n)
        return msgs if n > 1 else msgs[0]

    async def send(self, text: str):
        await self.c.send_message(BOT, text)
        await asyncio.sleep(STEP)
        return await self.last()

    async def tap(self, data: str, alert: bool = False):
        m = await self.last()
        for row in m.buttons or []:
            for b in row:
                if (b.data or b"").decode() == data:
                    r = await b.click()
                    await asyncio.sleep(STEP)
                    return r if alert else await self.last()
        raise AssertionError(f"no button {data}: {[(b.text, b.data) for row in (m.buttons or []) for b in row]}")

    async def wait_for(self, needle: str, timeout: int = 20):
        for _ in range(timeout):
            for m in await self.last(3):
                if needle in m.raw_text:
                    return m
            await asyncio.sleep(1)
        return None


async def main() -> None:
    admin_c = TelegramClient(os.environ["ADMIN_SESSION"], int(os.environ["API_ID"]), os.environ["API_HASH"])
    buyer_c = TelegramClient(os.environ["BUYER_SESSION"], int(os.environ["BUYER_API_ID"]), os.environ["BUYER_API_HASH"])
    await admin_c.connect()
    await buyer_c.connect()
    admin, buyer = U(admin_c), U(buyer_c)
    try:
        me = await buyer_c.get_me()
        admin_me = await admin_c.get_me()
        print("0. Админ: курс 1.6 ₽, продажи включены")
        m = await admin.send("/admin")
        ok("Админ-панель" in m.raw_text and "демо" in m.raw_text, "админ-панель, режим демо")
        if "Продажи: выкл" in m.raw_text:
            m = await admin.tap("a:sales")
        await admin.tap("a:price")
        m = await admin.send("1.6")
        ok("1.60 ₽" in m.raw_text, "курс установлен")

        print("1. Покупка себе, 100 звёзд, CryptoBot (демо)")
        m = await buyer.send("/start")
        ok("1.60 ₽" in m.raw_text, "приветствие с курсом")
        m = await buyer.tap("buy")
        ok(f"@{me.username}" in "".join(b.text for row in m.buttons for b in row), "кнопка «Себе (@username)»")
        m = await buyer.tap("to:me")
        ok(f"@{me.username}" in m.raw_text and "Сколько звёзд" in m.raw_text, "выбор количества")
        m = await buyer.tap("amt:100")
        ok("160 ₽" in m.raw_text, "100 ⭐ = 160 ₽")
        m = await buyer.tap("pay:crypto")
        oid = int(re.search(r"Заказ #(\d+)", m.raw_text)[1])
        ok("CryptoBot" in m.raw_text and "Демо-режим" in m.raw_text, f"счёт #{oid} создан")
        r = await buyer.tap(f"demo:{oid}", alert=True)
        ok("подтверждена" in (r.message or ""), "демо-оплата")
        done = await buyer.wait_for("Готово!")
        ok(done is not None and "100 ⭐" in done.raw_text and f"@{me.username}" in done.raw_text,
           "звёзды «отправлены» автоматически")
        sale = await admin.wait_for(f"Продажа #{oid}")
        ok(sale is not None, "админу пришло уведомление о продаже")

        print("2. Подарок другу: проверка username и количества")
        m = await buyer.send("/start")
        await buyer.tap("buy")
        await buyer.tap("to:other")
        m = await buyer.send("@ab")
        ok("не найден" in m.raw_text, "короткий/неверный username отклонён")
        m = await buyer.send("@some_shop_bot")
        ok("не найден" in m.raw_text, "бот как получатель отклонён")
        m = await buyer.send(f"https://t.me/{admin_me.username}")
        ok(f"@{admin_me.username}" in m.raw_text, "ссылка t.me/username принята")
        await buyer.tap("amt:custom")
        m = await buyer.send("10")
        ok("от 50" in m.raw_text, "меньше минимума — отказ")
        m = await buyer.send("75")
        ok("120 ₽" in m.raw_text, "75 ⭐ = 120 ₽")
        m = await buyer.tap("pay:sbp")
        oid2 = int(re.search(r"Заказ #(\d+)", m.raw_text)[1])
        ok("СБП" in m.raw_text, f"счёт по СБП #{oid2}")
        await buyer.tap(f"demo:{oid2}", alert=True)
        done = await buyer.wait_for(f"Заказ #{oid2}")
        ok(done is not None and f"@{admin_me.username}" in done.raw_text, "подарок отправлен другу")

        print("3. Повторная оплата и отмена")
        m = await buyer.send("/start")
        await buyer.tap("buy")
        await buyer.tap("to:me")
        await buyer.tap("amt:50")
        m = await buyer.tap("pay:crypto")
        oid3 = int(re.search(r"Заказ #(\d+)", m.raw_text)[1])
        r = await buyer.tap(f"ocancel:{oid3}", alert=True)
        ok("отменён" in (r.message or ""), "неоплаченный заказ отменён")

        print("4. Мои заказы")
        m = await buyer.send("/start")
        m = await buyer.tap("orders")
        ok(f"#{oid}" in m.raw_text and f"#{oid2}" in m.raw_text and "звёзды отправлены" in m.raw_text,
           "оба заказа в истории")
        ok(f"#{oid3}" not in m.raw_text, "отменённый заказ не засоряет историю")

        print("5. Админ: курс и стоп-кран")
        m = await admin.send("/admin")
        ok("За 24 часа" in m.raw_text and "175 ⭐" in m.raw_text.replace(" ", " "), "статистика: 175 ⭐ продано")
        await admin.tap("a:price")
        m = await admin.send("1.5")
        m = await buyer.send("/start")
        ok("1.50 ₽" in m.raw_text, "покупатель видит новый курс")
        m = await admin.send("/admin")
        await admin.tap("a:sales")
        await buyer.send("/start")
        r = await buyer.tap("buy", alert=True)
        ok("приостановлены" in (r.message or ""), "при выключенных продажах купить нельзя")
        await admin.send("/admin")
        await admin.tap("a:sales")
        await admin.tap("a:price")
        await admin.send("1.6")
        m = await admin.send("/admin")
        await admin.tap("a:list:recent")
        m = await admin.last()
        ok(f"#{oid}" in "".join(b.text for row in m.buttons for b in row), "заказ в списке у админа")
        print("\nE2E OK")
    finally:
        await admin_c.disconnect()
        await buyer_c.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
