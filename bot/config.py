from __future__ import annotations

import json
import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    admin_ids: frozenset[int]
    shop_name: str
    support_username: str | None
    star_price_rub: float          # default price; the admin can change it in /admin
    min_stars: int
    max_stars: int
    packages: tuple[int, ...]
    order_ttl_min: int
    orders_per_hour: int
    # stars source
    stars_mode: str                # demo | fragment
    fragment_seed: str | None
    fragment_api_key: str | None
    fragment_cookies: dict | None
    fragment_wallet_version: str
    fragment_pay_with: str         # ton | usdt_ton
    fragment_show_sender: bool
    low_balance_ton: float
    # payments
    platega_merchant_id: str | None
    platega_secret: str | None
    platega_base: str
    platega_return_url: str
    cryptobot_token: str | None
    cryptobot_testnet: bool
    cryptobot_assets: str
    demo_payments: bool

    @property
    def platega_enabled(self) -> bool:
        return bool(self.platega_merchant_id and self.platega_secret)


def load_config() -> Config:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан (см. .env.example)")
    cookies_raw = os.getenv("FRAGMENT_COOKIES", "").strip()
    return Config(
        bot_token=token,
        db_path=os.getenv("DB_PATH", "stars.db"),
        admin_ids=frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x),
        shop_name=os.getenv("SHOP_NAME", "StarDrop"),
        support_username=(os.getenv("SUPPORT_USERNAME") or "").lstrip("@") or None,
        star_price_rub=float(os.getenv("STAR_PRICE_RUB", "1.6")),
        min_stars=int(os.getenv("MIN_STARS", "50")),
        max_stars=int(os.getenv("MAX_STARS", "100000")),
        packages=tuple(int(x) for x in os.getenv("PACKAGES", "50,100,250,500,1000,2500").split(",") if x),
        order_ttl_min=int(os.getenv("ORDER_TTL_MIN", "20")),
        orders_per_hour=int(os.getenv("ORDERS_PER_HOUR", "6")),
        stars_mode=os.getenv("STARS_MODE", "demo").lower(),
        fragment_seed=os.getenv("FRAGMENT_SEED") or None,
        fragment_api_key=os.getenv("FRAGMENT_API_KEY") or None,
        fragment_cookies=json.loads(cookies_raw) if cookies_raw else None,
        fragment_wallet_version=os.getenv("FRAGMENT_WALLET_VERSION", "V5R1"),
        fragment_pay_with=os.getenv("FRAGMENT_PAY_WITH", "ton"),
        fragment_show_sender=os.getenv("FRAGMENT_SHOW_SENDER", "0") == "1",
        low_balance_ton=float(os.getenv("LOW_BALANCE_TON", "5")),
        platega_merchant_id=os.getenv("PLATEGA_MERCHANT_ID") or None,
        platega_secret=os.getenv("PLATEGA_SECRET") or None,
        platega_base=os.getenv("PLATEGA_BASE", "https://api.payplatform.cc").rstrip("/"),
        platega_return_url=os.getenv("PLATEGA_RETURN_URL", ""),
        cryptobot_token=os.getenv("CRYPTOBOT_TOKEN") or None,
        cryptobot_testnet=os.getenv("CRYPTOBOT_TESTNET", "0") == "1",
        cryptobot_assets=os.getenv("CRYPTOBOT_ASSETS", "USDT,TON"),
        demo_payments=os.getenv("DEMO_PAYMENTS", "0") == "1",
    )
