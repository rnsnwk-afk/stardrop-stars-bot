"""Offline tests of the money logic with fake payment providers and a fake stars source.

    python -m unittest -v tests.test_seller
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

os.environ.setdefault("BOT_TOKEN", "1:test")

from bot.config import load_config  # noqa: E402
from bot.db import Database  # noqa: E402
from bot.services.cryptobot import CryptoBot, CryptoInvoice  # noqa: E402
from bot.services.platega import Payment  # noqa: E402
from bot.services.seller import Seller, SellError  # noqa: E402
from bot.services.stars import DemoStars, SendOK, SendRetry, SendUnknown, normalize_username  # noqa: E402

USER, OTHER, ADMIN = 1, 2, 99


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))
        return SimpleNamespace(message_id=1)

    async def me(self):
        return SimpleNamespace(username="test_bot")


class FakeCrypto:
    def __init__(self):
        self.invoices: dict[int, CryptoInvoice] = {}

    async def create_invoice(self, amount_rub, description, payload, expires_in):
        inv = CryptoInvoice(id=len(self.invoices) + 1, url="https://t.me/CryptoBot?start=x", status="active",
                            amount=str(amount_rub), fiat="RUB", payload=payload)
        self.invoices[inv.id] = inv
        return inv

    async def get_invoice(self, invoice_id):
        return self.invoices.get(invoice_id)

    async def close(self):
        pass


class FakePlatega:
    def __init__(self):
        self.reply = {"status": "PENDING", "amount": None, "currency": "RUB"}

    async def create_sbp(self, **kw):
        self.created = kw
        return Payment("3fa85f64-5717-4562-b3fc-2c963f66afa6", "https://pay.example", "PENDING")

    async def status(self, tx):
        return self.reply


class ScriptedSource(DemoStars):
    """Returns a scripted sequence of outcomes."""

    def __init__(self, outcomes):
        super().__init__()
        self.outcomes = list(outcomes)
        self.calls = 0

    async def send(self, username, stars, save_intent):
        self.calls += 1
        out = self.outcomes.pop(0)
        if not isinstance(out, SendRetry):
            await save_intent({"msg_hash": "abc"})
        return out


class Base(unittest.IsolatedAsyncioTestCase):
    source_outcomes = None

    async def asyncSetUp(self):
        self.db = Database(os.path.join(tempfile.mkdtemp(), "s.db"))
        await self.db.connect()
        self.cfg = replace(load_config(), admin_ids=frozenset({ADMIN}), demo_payments=True, star_price_rub=1.6,
                           min_stars=50, max_stars=100000, orders_per_hour=6, order_ttl_min=20)
        self.bot = FakeBot()
        self.crypto = FakeCrypto()
        self.platega = FakePlatega()
        self.source = ScriptedSource(self.source_outcomes) if self.source_outcomes else DemoStars()
        self.s = Seller(self.bot, self.db, self.cfg, self.source, self.platega, self.crypto)

    async def asyncTearDown(self):
        await self.db.close()

    async def crypto_order(self, stars=100, user=USER):
        return await self.s.checkout(user, "friend_user", stars, "crypto")


class PricingTest(Base):
    async def test_quote_rounds_up(self):
        self.assertEqual(await self.s.quote(100), 160)
        await self.db.set_setting("price", "1.55")
        self.assertEqual(await self.s.quote(101), 157)  # 156.55 -> 157

    async def test_limits(self):
        for bad in (49, 100001):
            with self.assertRaises(SellError):
                await self.s.checkout(USER, "friend_user", bad, "crypto")

    def test_usernames(self):
        self.assertEqual(normalize_username("@Durov_1"), "Durov_1")
        self.assertEqual(normalize_username("https://t.me/someone"), "someone")
        for bad in ("", "@ab", "1abc", "@a b c", "@toolong_" + "x" * 30):
            self.assertIsNone(normalize_username(bad), bad)

    async def test_demo_source_rejects_bots(self):
        with self.assertRaises(SellError):
            await self.s.check_recipient("@some_bot")


class PaymentTest(Base):
    async def test_crypto_paid_only_with_matching_payload_and_amount(self):
        o = await self.crypto_order()
        inv = self.crypto.invoices[int(o["external_id"])]
        self.assertEqual(inv.amount, "160")
        self.assertFalse(await self.s.check_payment(o))  # still active
        inv.status, inv.amount = "paid", "1"  # wrong amount
        self.assertFalse(await self.s.check_payment(o))
        self.assertTrue(any("не совпала" in t for _, t in self.bot.sent))
        inv.amount, inv.payload = "160", "o:999:forged"
        self.assertFalse(await self.s.check_payment(await self.db.get_order(o["id"])))
        inv.payload = f"o:{o['id']}:{o['token']}"
        self.assertTrue(await self.s.check_payment(await self.db.get_order(o["id"])))
        self.assertEqual((await self.db.get_order(o["id"]))["status"], "paid")

    async def test_sbp_amount_checked(self):
        o = await self.s.checkout(USER, "friend_user", 100, "sbp")
        self.assertEqual(self.platega.created["amount_rub"], 160)
        self.platega.reply = {"status": "CONFIRMED", "amount": 10.0, "currency": "RUB"}
        self.assertFalse(await self.s.check_payment(o))
        self.platega.reply = {"status": "CONFIRMED", "amount": 160.0, "currency": "RUB"}
        self.assertTrue(await self.s.check_payment(o))

    async def test_duplicate_payment_applied_once(self):
        o = await self.crypto_order()
        self.assertTrue(await self.s.paid(o["id"], "x"))
        self.assertFalse(await self.s.paid(o["id"], "x"))
        self.assertEqual(sum("Оплата по заказу" in t for _, t in self.bot.sent), 1)

    async def test_late_payment_of_cancelled_order_is_honoured(self):
        first = await self.crypto_order()
        await self.crypto_order(stars=200)  # cancels the first one
        self.assertEqual((await self.db.get_order(first["id"]))["status"], "cancelled")
        inv = self.crypto.invoices[int(first["external_id"])]
        inv.status = "paid"
        self.assertTrue(await self.s.check_payment(await self.db.get_order(first["id"])))

    async def test_demo_only_owner_and_enabled(self):
        o = await self.crypto_order()
        with self.assertRaises(SellError):
            await self.s.demo_pay(o["id"], OTHER)
        self.s.cfg = replace(self.cfg, demo_payments=False)
        with self.assertRaises(SellError):
            await self.s.demo_pay(o["id"], USER)

    async def test_rate_limit_and_sales_switch(self):
        for _ in range(6):
            await self.crypto_order()
        with self.assertRaises(SellError):
            await self.crypto_order()
        await self.db.set_setting("sales", "0")
        with self.assertRaises(SellError):
            await self.crypto_order(user=OTHER)

    def test_cryptobot_webhook_signature(self):
        cb = CryptoBot("123:ABC")
        body = b'{"update_type":"invoice_paid"}'
        sig = hmac.new(hashlib.sha256(b"123:ABC").digest(), body, hashlib.sha256).hexdigest()
        self.assertTrue(cb.check_signature(body, sig))
        self.assertFalse(cb.check_signature(body, "0" * 64))
        self.assertFalse(cb.check_signature(body, None))


class DeliveryTest(Base):
    async def pay(self, stars=100):
        o = await self.crypto_order(stars)
        await self.s.paid(o["id"], "x")
        return o["id"]

    async def test_demo_delivery_once(self):
        oid = await self.pay()
        self.assertTrue(await self.s.deliver_next())
        self.assertFalse(await self.s.deliver_next())  # nothing left: never sent twice
        o = await self.db.get_order(oid)
        self.assertEqual(o["status"], "done")
        self.assertEqual(self.source.sent, [("friend_user", 100)])
        self.assertTrue(any(uid == USER and "Готово" in t for uid, t in self.bot.sent))
        self.assertTrue(any(uid == ADMIN and "Продажа" in t for uid, t in self.bot.sent))
        self.assertIsNotNone(o["intent"])  # saved before sending


class RetryTest(Base):
    source_outcomes = [SendRetry("network"), SendOK(tx="t1", confirmed=True)]

    async def test_retryable_error_is_retried(self):
        oid = await DeliveryTest.pay(self)
        await self.s.deliver_next()
        o = await self.db.get_order(oid)
        self.assertEqual(o["status"], "retry")
        await self.db._exec("UPDATE orders SET next_try = 0")
        await self.s.deliver_next()
        self.assertEqual((await self.db.get_order(oid))["status"], "done")
        self.assertEqual(self.source.calls, 2)


class UnknownTest(Base):
    source_outcomes = [SendUnknown("timeout after sending")]

    async def test_unknown_outcome_goes_to_review_not_retry(self):
        oid = await DeliveryTest.pay(self)
        await self.s.deliver_next()
        self.assertEqual((await self.db.get_order(oid))["status"], "review")
        self.assertFalse(await self.s.deliver_next())
        self.assertTrue(any(uid == ADMIN and "Перевод мог уйти" in t for uid, t in self.bot.sent))
        self.assertTrue(any(uid == USER and "задержалась" in t for uid, t in self.bot.sent))
        # the admin explicitly re-queues after checking the wallet
        self.assertTrue(await self.db.admin_set(oid, "paid", ("review",)))
        self.assertFalse(await self.db.admin_set(oid, "paid", ("review",)))


class CrashTest(Base):
    async def test_crash_during_sending_goes_to_review(self):
        oid = await DeliveryTest.pay(self)
        await self.db.claim_for_sending()  # simulate: claimed, then the process died
        self.assertEqual(await self.db.recover_after_crash(), [oid])
        self.assertEqual((await self.db.get_order(oid))["status"], "review")
        self.assertFalse(await self.s.deliver_next())

    async def test_two_workers_cannot_claim_same_order(self):
        await DeliveryTest.pay(self)
        a, b = await asyncio.gather(self.db.claim_for_sending(), self.db.claim_for_sending())
        self.assertEqual(sum(x is not None for x in (a, b)), 1)


class BalanceTest(Base):
    async def test_low_balance_alert(self):
        self.source.balance_ton = Decimal("1")
        await self.s.check_balance()
        self.assertTrue(any(uid == ADMIN and "Мало TON" in t for uid, t in self.bot.sent))


if __name__ == "__main__":
    unittest.main()


class MoneyTest(unittest.TestCase):
    def test_quote_has_no_float_overcharge(self):
        from decimal import Decimal
        from bot.services.seller import quote
        self.assertEqual(quote(2500, Decimal("0.56")), 1400)     # float gave 1401
        self.assertEqual(quote(100, Decimal("0.55")), 55)        # float gave 56
        self.assertEqual(quote(3, Decimal("1.39")), 5)           # real rounding up still works
        self.assertEqual(quote(1, Decimal("0.5")), 1)

    def test_rub_format(self):
        from decimal import Decimal
        from bot.texts import rub
        self.assertEqual(rub(Decimal("1.5")), "1.50 ₽")
        self.assertEqual(rub(1400), "1 400 ₽")
