"""Order lifecycle: quote -> invoice (SBP / CryptoBot / demo) -> paid -> stars sent.

Money safety:
* a payment is accepted only after the provider's API says so, with matching
  amount and order reference (callbacks/redirects are never trusted alone);
* `mark_paid` and `claim_for_sending` are conditional updates: one payment,
  one delivery, even with duplicate notifications or two workers;
* the signed TON transfer is saved before it is sent; if the bot dies mid-send,
  the order goes to manual review instead of being paid twice;
* only "nothing was paid" errors are retried automatically.
"""
from __future__ import annotations

import asyncio
import logging
import math
from decimal import Decimal

from aiogram import Bot

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database, now
from bot.services.cryptobot import CryptoBot, CryptoBotError
from bot.services.platega import Platega, PlategaError
from bot.services.stars import (DemoStars, FragmentStars, RecipientNotFound, SendFailed, SendOK, SendRetry,
                                SendUnknown, SourceUnavailable)
from bot.services.tg import tg_call

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


def quote(stars: int, rate: Decimal) -> int:
    """Price in whole rubles, rounded up."""
    return max(1, math.ceil(Decimal(stars) * rate))


class SellError(Exception):
    """Shown to the user as is."""


class Seller:
    def __init__(self, bot: Bot, db: Database, cfg: Config, source: DemoStars | FragmentStars,
                 platega: Platega | None, crypto: CryptoBot | None) -> None:
        self.bot, self.db, self.cfg = bot, db, cfg
        self.source, self.platega, self.crypto = source, platega, crypto
        self._locks: dict[int, asyncio.Lock] = {}
        self.wake = asyncio.Event()

    # ---- pricing & settings --------------------------------------------------------
    async def price(self) -> Decimal:
        """Rate per star in rubles. Decimal, never float: 0.56 * 2500 in float is 1400.0000000000002 → ceil 1401."""
        return Decimal(await self.db.get_setting("price", str(self.cfg.star_price_rub)))

    async def quote(self, stars: int) -> int:
        return quote(stars, await self.price())

    async def sales_on(self) -> bool:
        return await self.db.get_setting("sales", "1") == "1"

    def methods(self) -> list[str]:
        out = []
        if self.platega or self.cfg.demo_payments:
            out.append("sbp")
        if self.crypto or self.cfg.demo_payments:
            out.append("crypto")
        return out

    def check_amount(self, stars: int) -> None:
        if not self.cfg.min_stars <= stars <= self.cfg.max_stars:
            raise SellError(texts.bad_amount(self.cfg.min_stars, self.cfg.max_stars))

    async def check_recipient(self, raw: str) -> str:
        try:
            return await self.source.check_recipient(raw)
        except RecipientNotFound as e:
            raise SellError(texts.RECIPIENT_NOT_FOUND) from e
        except SourceUnavailable as e:
            log.error("recipient check failed: %s", e)
            raise SellError(texts.SOURCE_DOWN) from e

    # ---- checkout ---------------------------------------------------------------------
    async def checkout(self, user_id: int, recipient: str, stars: int, method: str):
        """Create the order and its invoice. Returns the order row."""
        async with self._locks.setdefault(user_id, asyncio.Lock()):
            if not await self.sales_on():
                raise SellError(texts.SALES_OFF)
            self.check_amount(stars)
            if method not in self.methods():
                raise SellError(texts.METHOD_OFF)
            if await self.db.orders_last_hour(user_id) >= self.cfg.orders_per_hour:
                raise SellError(texts.TOO_MANY)
            price = await self.quote(stars)
            oid = await self.db.create_order(user_id, recipient, stars, price, method, self.cfg.order_ttl_min * 60)
            order = await self.db.get_order(oid)
            ref = f"o:{oid}:{order['token']}"
            try:
                if method == "sbp" and self.platega:
                    me = await self.bot.me()
                    pay = await self.platega.create_sbp(
                        amount_rub=price, description=texts.pay_description(self.cfg.shop_name, oid, stars),
                        order_ref=ref, user_id=user_id, username=None,
                        return_url=self.cfg.platega_return_url or f"https://t.me/{me.username}")
                    await self.db.set_payment(oid, pay.id, pay.url)
                elif method == "crypto" and self.crypto:
                    inv = await self.crypto.create_invoice(price, texts.pay_description(self.cfg.shop_name, oid, stars),
                                                           ref, self.cfg.order_ttl_min * 60)
                    await self.db.set_payment(oid, str(inv.id), inv.url)
            except (PlategaError, CryptoBotError) as e:
                log.error("invoice for order %s failed: %s", oid, e)
                await self.db.cancel(oid)
                raise SellError(texts.PAY_ERROR) from e
            return await self.db.get_order(oid)

    # ---- payment confirmation -------------------------------------------------------------
    async def check_payment(self, order) -> bool:
        """Ask the payment provider; mark paid if it really is. Returns True if paid now or before."""
        if order["status"] not in ("pending", "expired", "cancelled"):
            return order["status"] in ("paid", "sending", "retry", "done", "review")
        ref = f"o:{order['id']}:{order['token']}"
        try:
            if order["method"] == "sbp" and self.platega and order["external_id"]:
                st = await self.platega.status(order["external_id"])
                ok = (st["status"] == "CONFIRMED" and st["amount"] is not None
                      and Decimal(str(st["amount"])) == Decimal(order["price_rub"]))
                if st["status"] == "CONFIRMED" and not ok:
                    await self.alert(texts.admin_mismatch(order, st))
                if st["status"] in ("CANCELED", "CHARGEBACKED") and order["status"] == "pending":
                    await self.db.cancel(order["id"])
            elif order["method"] == "crypto" and self.crypto and order["external_id"]:
                inv = await self.crypto.get_invoice(int(order["external_id"]))
                ok = bool(inv and inv.status == "paid" and inv.payload == ref
                          and (inv.fiat or "RUB") == "RUB" and Decimal(str(inv.amount)) == Decimal(order["price_rub"]))
                if inv and inv.status == "paid" and not ok:
                    await self.alert(texts.admin_mismatch(order, {"amount": inv.amount, "currency": inv.fiat}))
            else:
                return False
        except (PlategaError, CryptoBotError) as e:
            log.warning("payment check for order %s failed: %s", order["id"], e)
            return False
        if ok:
            await self.paid(order["id"], order["external_id"])
        return ok

    async def demo_pay(self, oid: int, user_id: int) -> None:
        order = await self.db.get_order(oid)
        if not self.cfg.demo_payments:
            raise SellError(texts.DEMO_OFF)
        if not order or order["user_id"] != user_id:
            raise SellError(texts.NOT_FOUND)
        if not await self.paid(oid, f"demo-{oid}"):
            raise SellError(texts.ALREADY_PAID)

    async def paid(self, oid: int, charge_id: str) -> bool:
        if not await self.db.mark_paid(oid, charge_id):
            return False
        order = await self.db.get_order(oid)
        log.info("Order %s paid (%s)", oid, charge_id)
        await tg_call(lambda: self.bot.send_message(order["user_id"], texts.paid(order)), "paid notice")
        self.wake.set()
        return True

    # ---- delivery ------------------------------------------------------------------------
    async def deliver_next(self) -> bool:
        order = await self.db.claim_for_sending()
        if not order:
            return False
        oid = order["id"]

        async def save(intent: dict) -> None:
            await self.db.save_intent(oid, intent)

        res = await self.source.send(order["recipient"], order["stars"], save)
        if isinstance(res, SendOK):
            await self.db.finish(oid, "done", tx=res.tx)
            order = await self.db.get_order(oid)
            await tg_call(lambda: self.bot.send_message(order["user_id"], texts.delivered(order, self.source.name),
                                                        reply_markup=kb.after_delivery(), disable_web_page_preview=True),
                          "delivered")
            await self.alert(texts.admin_sale(order))
            await self.check_balance()
        elif isinstance(res, SendRetry) and order["attempts"] + 1 < MAX_ATTEMPTS:
            delay = 60 * (order["attempts"] + 1)
            await self.db.finish(oid, "retry", error=res.reason, next_try=now() + delay)
            log.warning("Order %s: retry in %ss (%s)", oid, delay, res.reason)
        else:
            reason = getattr(res, "reason", "?")
            await self.db.finish(oid, "review", error=reason)
            order = await self.db.get_order(oid)
            unknown = isinstance(res, SendUnknown)
            await tg_call(lambda: self.bot.send_message(order["user_id"], texts.delayed(order, self.cfg)), "delay")
            await self.alert(texts.admin_review(order, reason, unknown))
        return True

    async def check_balance(self) -> None:
        ton, _ = await self.source.balance()
        if ton is not None and ton < Decimal(str(self.cfg.low_balance_ton)):
            await self.alert(texts.low_balance(ton))

    async def alert(self, html: str) -> None:
        for aid in self.cfg.admin_ids:
            await tg_call(lambda aid=aid: self.bot.send_message(aid, html, disable_web_page_preview=True), "alert")

    # ---- workers ---------------------------------------------------------------------------
    async def run_delivery(self) -> None:
        for oid in await self.db.recover_after_crash():
            log.error("Order %s was being sent during a restart -> review", oid)
            await self.alert(texts.admin_review(await self.db.get_order(oid), "бот перезапустился во время отправки",
                                                True))
        while True:
            try:
                while await self.deliver_next():
                    pass
            except Exception:
                log.exception("delivery loop failed")
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=10)
            except asyncio.TimeoutError:
                pass

    async def run_payments(self) -> None:
        while True:
            try:
                for order in await self.db.expire():
                    log.info("Order %s expired", order["id"])
                for order in await self.db.to_check():
                    await self.check_payment(order)
            except Exception:
                log.exception("payment polling failed")
            await asyncio.sleep(10)
