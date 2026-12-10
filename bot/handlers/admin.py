from __future__ import annotations

from decimal import Decimal, InvalidOperation

import contextlib

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database
from bot.services.seller import Seller


class IsAdmin(BaseFilter):
    async def __call__(self, event, cfg: Config) -> bool:
        return event.from_user.id in cfg.admin_ids


router = Router(name="admin")
router.message.filter(F.chat.type == "private", IsAdmin())
router.callback_query.filter(IsAdmin())


class PriceInput(StatesGroup):
    price = State()


async def panel(target, db: Database, seller: Seller, cfg: Config) -> None:
    st = await db.stats()
    ton, usdt = await seller.source.balance()
    sales = await seller.sales_on()
    html = texts.admin_home(st, await seller.price(), sales, ton, usdt, seller.source.name)
    markup = kb.admin(sales, st["review"])
    if isinstance(target, Message):
        await target.answer(html, reply_markup=markup)
    else:
        with contextlib.suppress(TelegramBadRequest):
            await target.message.edit_text(html, reply_markup=markup)


@router.message(Command("admin"))
async def admin_cmd(message: Message, db: Database, seller: Seller, cfg: Config, state: FSMContext) -> None:
    await state.clear()
    await panel(message, db, seller, cfg)


@router.callback_query(F.data == "adm")
async def admin_cb(call: CallbackQuery, db: Database, seller: Seller, cfg: Config, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await panel(call, db, seller, cfg)


@router.callback_query(F.data == "a:sales")
async def toggle_sales(call: CallbackQuery, db: Database, seller: Seller, cfg: Config) -> None:
    await db.set_setting("sales", "0" if await seller.sales_on() else "1")
    await call.answer("Готово")
    await panel(call, db, seller, cfg)


@router.callback_query(F.data == "a:price")
async def price(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(PriceInput.price)
    await call.message.edit_text(texts.ASK_PRICE, reply_markup=kb.cancel_input())


@router.message(PriceInput.price, F.text)
async def price_input(message: Message, db: Database, seller: Seller, cfg: Config, state: FSMContext) -> None:
    try:
        value = Decimal((message.text or "").strip().replace(",", "."))
    except InvalidOperation:
        value = Decimal(0)
    if not value.is_finite() or not Decimal("0.5") <= value <= Decimal("10"):
        await message.answer(texts.BAD_PRICE)
        return
    await state.clear()
    await db.set_setting("price", f"{value:.4f}".rstrip("0").rstrip("."))
    await panel(message, db, seller, cfg)


@router.callback_query(F.data.in_({"a:list:review", "a:list:recent"}))
async def lists(call: CallbackQuery, db: Database) -> None:
    review = call.data.endswith("review")
    rows = await db.by_status(("review",) if review else
                              ("pending", "paid", "sending", "retry", "done", "review", "refunded"))
    await call.answer()
    await call.message.edit_text(texts.admin_list("Требуют проверки" if review else "Последние заказы", rows),
                                 reply_markup=kb.admin_list(rows, "review" if review else "recent"))


async def order_card(call: CallbackQuery, db: Database, oid: int) -> None:
    o = await db.get_order(oid)
    with contextlib.suppress(TelegramBadRequest):
        await call.message.edit_text(texts.admin_order(o), reply_markup=kb.admin_order(o))


@router.callback_query(F.data.regexp(r"^a:o:(\d+)$"))
async def order(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await order_card(call, db, int(call.data.split(":")[2]))


@router.callback_query(F.data.regexp(r"^a:resend:(\d+)$"))
async def resend_ask(call: CallbackQuery) -> None:
    await call.answer()
    await call.message.edit_reply_markup(reply_markup=kb.confirm_resend(int(call.data.split(":")[2])))


@router.callback_query(F.data.regexp(r"^a:(resend_ok|done|refund):(\d+)$"))
async def resolve(call: CallbackQuery, db: Database, seller: Seller) -> None:
    _, action, oid = call.data.split(":")
    target = {"resend_ok": "paid", "done": "done", "refund": "refunded"}[action]
    ok = await db.admin_set(int(oid), target, ("review",))
    if ok and target == "paid":
        seller.wake.set()  # back to the delivery queue
    await call.answer("Готово" if ok else "Статус уже изменился", show_alert=not ok)
    await order_card(call, db, int(oid))
