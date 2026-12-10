"""Where the stars come from.

* DemoStars — imitates Fragment (for the portfolio / tests): no wallet, no money.
* FragmentStars — buys stars on fragment.com for the recipient and pays from your
  TON wallet via the `pyfragment` library (pip install pyfragment). Imported lazily,
  so demo mode doesn't need it.

Every outcome is classified so the seller never pays twice:
  SendOK            — stars sent
  SendRetry         — nothing was paid, safe to try again later
  SendFailed        — nothing was paid, retrying won't help (bad recipient, config…)
  SendUnknown       — a transfer may have left the wallet: a human must check
"""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
from dataclasses import dataclass
from decimal import Decimal
from typing import Awaitable, Callable

log = logging.getLogger(__name__)
USERNAME_RE = re.compile(r"^(?:@|https?://t\.me/)?([A-Za-z][A-Za-z0-9_]{3,31})$")


@dataclass
class SendOK:
    tx: str
    confirmed: bool


@dataclass
class SendRetry:
    reason: str


@dataclass
class SendFailed:
    reason: str


@dataclass
class SendUnknown:
    reason: str


class RecipientNotFound(Exception):
    pass


class SourceUnavailable(Exception):
    pass


def normalize_username(raw: str) -> str | None:
    m = USERNAME_RE.match((raw or "").strip())
    return m[1] if m else None


IntentSaver = Callable[[dict], Awaitable[None]]


class DemoStars:
    name = "demo"

    def __init__(self) -> None:
        self.sent: list[tuple[str, int]] = []
        self.balance_ton = Decimal("100")

    async def check_recipient(self, username: str) -> str:
        u = normalize_username(username)
        if not u or u.lower().endswith("bot"):
            raise RecipientNotFound(username)
        return u

    async def send(self, username: str, stars: int, save_intent: IntentSaver) -> SendOK | SendRetry | SendFailed | SendUnknown:
        await save_intent({"demo": True, "msg_hash": secrets.token_hex(32)})
        await asyncio.sleep(0.5)
        self.sent.append((username, stars))
        self.balance_ton -= Decimal(stars) * Decimal("0.0035")
        return SendOK(tx=f"demo-{secrets.token_hex(8)}", confirmed=True)

    async def balance(self) -> tuple[Decimal | None, Decimal | None]:
        return self.balance_ton, None

    async def close(self) -> None:
        pass


class FragmentStars:
    name = "fragment"

    def __init__(self, seed: str, api_key: str, cookies: dict, wallet_version: str, pay_with: str,
                 show_sender: bool) -> None:
        try:
            import pyfragment  # noqa: F401
        except ImportError as e:
            raise SourceUnavailable("pip install pyfragment") from e
        self._args = dict(seed=seed, api_key=api_key, cookies=cookies, wallet_version=wallet_version)
        self.pay_with = pay_with
        self.show_sender = show_sender
        self._lock = asyncio.Lock()  # one wallet = one transfer at a time (seqno)

    def _client(self, save_intent: IntentSaver | None = None):
        from pyfragment import FragmentClient

        async def on_prepared(intent) -> None:
            if save_intent:
                await save_intent({"msg_hash": intent.msg_hash, "req_id": intent.req_id,
                                   "amount_nano": intent.amount_nano, "destination": intent.destination,
                                   "comment": intent.comment, "valid_until": intent.valid_until})

        return FragmentClient(**self._args, confirm_timeout=60, on_transfer_prepared=on_prepared)

    async def check_recipient(self, username: str) -> str:
        from pyfragment import FragmentError, UserNotFoundError

        u = normalize_username(username)
        if not u:
            raise RecipientNotFound(username)
        try:
            async with self._client() as c:
                r = await c.check_stars_recipient(u)
                return getattr(r, "username", None) or u
        except UserNotFoundError as e:
            raise RecipientNotFound(username) from e
        except FragmentError as e:
            raise SourceUnavailable(str(e)) from e

    async def send(self, username: str, stars: int, save_intent: IntentSaver):
        from pyfragment import FragmentError
        from pyfragment.enums import PaymentMethod

        method = PaymentMethod.USDT_GRAM if self.pay_with == "usdt_ton" else PaymentMethod.GRAM
        intent_saved = False

        async def saver(d: dict) -> None:
            nonlocal intent_saved
            await save_intent(d)  # if this raises, pyfragment doesn't send the transfer
            intent_saved = True

        async with self._lock:
            try:
                async with self._client(saver) as c:
                    res = await c.purchase_stars(username, amount=stars, show_sender=self.show_sender,
                                                 payment_method=method)
                return SendOK(tx=res.transaction_id, confirmed=res.confirmed)
            except FragmentError as e:
                if e.retryable:
                    return SendRetry(f"{type(e).__name__}: {e}")
                if intent_saved:
                    return SendUnknown(f"{type(e).__name__}: {e}")
                return SendFailed(f"{type(e).__name__}: {e}")
            except Exception as e:  # unknown failure: assume money may have left
                log.exception("Fragment purchase crashed")
                return SendUnknown(f"{type(e).__name__}: {e}") if intent_saved else SendFailed(str(e))

    async def balance(self) -> tuple[Decimal | None, Decimal | None]:
        try:
            async with self._client() as c:
                w = await c.get_wallet()
                return w.gram_balance, w.usdt_balance
        except Exception as e:
            log.warning("wallet balance failed: %s", e)
            return None, None

    async def close(self) -> None:
        pass


def build_source(cfg) -> DemoStars | FragmentStars:
    if cfg.stars_mode != "fragment":
        return DemoStars()
    if not (cfg.fragment_seed and cfg.fragment_api_key and cfg.fragment_cookies):
        raise SourceUnavailable("STARS_MODE=fragment requires FRAGMENT_SEED, FRAGMENT_API_KEY, FRAGMENT_COOKIES")
    return FragmentStars(cfg.fragment_seed, cfg.fragment_api_key, cfg.fragment_cookies,
                         cfg.fragment_wallet_version, cfg.fragment_pay_with, cfg.fragment_show_sender)

