from __future__ import annotations

import contextlib

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database
from bot.services.seller import Seller, SellError

router = Router(name="user")
router.message.filter(F.chat.type == "private")


class Buy(StatesGroup):
    username = State()
    amount = State()


async def edit(target: CallbackQuery | Message, html: str, markup=None) -> None:
    if isinstance(target, Message):
        await target.answer(html, reply_markup=markup, disable_web_page_preview=True)
        return
    with contextlib.suppress(TelegramBadRequest):
        await target.message.edit_text(html, reply_markup=markup, disable_web_page_preview=True)


async def home(target, cfg: Config, seller: Seller) -> None:
    u = target.from_user
    await edit(target, texts.welcome(cfg, u.first_name or "друг", await seller.price()),
               kb.main(u.id in cfg.admin_ids))


@router.message(CommandStart())
async def start(message: Message, db: Database, cfg: Config, seller: Seller, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await db.upsert_user(u.id, u.username, u.first_name)
    await home(message, cfg, seller)


@router.message(Command("cancel"))
async def cancel(message: Message, cfg: Config, seller: Seller, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.CANCELLED)
    await home(message, cfg, seller)


@router.callback_query(F.data == "menu")
async def menu(call: CallbackQuery, cfg: Config, seller: Seller, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await home(call, cfg, seller)


@router.callback_query(F.data == "how")
async def how(call: CallbackQuery) -> None:
    await call.answer()
    await edit(call, texts.HOW, kb.back())


@router.callback_query(F.data == "support")
async def support(call: CallbackQuery, cfg: Config) -> None:
    await call.answer()
    await edit(call, texts.support(cfg), kb.back())


# ---- buying -------------------------------------------------------------------------
@router.callback_query(F.data == "buy")
async def buy(call: CallbackQuery, seller: Seller, state: FSMContext) -> None:
    if not await seller.sales_on():
        await call.answer(texts.SALES_OFF, show_alert=True)
        return
    await state.clear()
    await call.answer()
    await edit(call, texts.ASK_RECIPIENT, kb.recipient(call.from_user.username))


async def ask_amount(target, recipient: str, seller: Seller, cfg: Config, state: FSMContext) -> None:
    await state.set_state(None)
    await state.update_data(recipient=recipient)
    await edit(target, texts.ask_amount(recipient, await seller.price(), cfg),
               kb.amounts(cfg.packages, await seller.price()))


@router.callback_query(F.data == "to:me")
async def to_me(call: CallbackQuery, seller: Seller, cfg: Config, state: FSMContext) -> None:
    if not call.from_user.username:
        await call.answer()
        await edit(call, texts.NO_USERNAME, kb.recipient(None))
        return
    try:
        recipient = await seller.check_recipient(call.from_user.username)
    except SellError as e:
        await call.answer(str(e), show_alert=True)
        return
    await call.answer()
    await ask_amount(call, recipient, seller, cfg, state)


@router.callback_query(F.data == "to:other")
async def to_other(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(Buy.username)
    await edit(call, texts.ASK_USERNAME, kb.cancel_input())


@router.message(Buy.username, F.text)
async def username_input(message: Message, seller: Seller, cfg: Config, state: FSMContext) -> None:
    try:
        recipient = await seller.check_recipient(message.text)
    except SellError as e:
        await message.answer(f"❌ {texts.h(str(e))}", reply_markup=kb.cancel_input())
        return
    await ask_amount(message, recipient, seller, cfg, state)


async def show_summary(target, stars_n: int, seller: Seller, state: FSMContext) -> None:
    data = await state.get_data()
    if "recipient" not in data:
        await edit(target, texts.ASK_RECIPIENT, kb.recipient(target.from_user.username))
        return
    await state.update_data(stars=stars_n)
    await edit(target, texts.summary(data["recipient"], stars_n, await seller.quote(stars_n)),
               kb.methods(seller.methods()))


@router.callback_query(F.data.regexp(r"^amt:(\d+)$"))
async def amount(call: CallbackQuery, seller: Seller, state: FSMContext) -> None:
    n = int(call.data[4:])
    try:
        seller.check_amount(n)
    except SellError as e:
        await call.answer(str(e), show_alert=True)
        return
    await call.answer()
    await show_summary(call, n, seller, state)


@router.callback_query(F.data == "amt:custom")
async def amount_custom(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(Buy.amount)
    await edit(call, texts.ASK_CUSTOM, kb.cancel_input())


@router.callback_query(F.data == "amt:back")
async def amount_back(call: CallbackQuery, seller: Seller, cfg: Config, state: FSMContext) -> None:
    data = await state.get_data()
    await call.answer()
    if "recipient" in data:
        await ask_amount(call, data["recipient"], seller, cfg, state)
    else:
        await edit(call, texts.ASK_RECIPIENT, kb.recipient(call.from_user.username))


@router.message(Buy.amount, F.text)
async def amount_input(message: Message, seller: Seller, state: FSMContext) -> None:
    raw = message.text.replace(" ", "")
    try:
        if not raw.isdigit():
            raise SellError("Нужно целое число, например 750")
        n = int(raw)
        seller.check_amount(n)
    except SellError as e:
        await message.answer(f"❌ {texts.h(str(e))}", reply_markup=kb.cancel_input())
        return
    await state.set_state(None)
    await show_summary(message, n, seller, state)


@router.callback_query(F.data.in_({"pay:sbp", "pay:crypto"}))
async def pay(call: CallbackQuery, seller: Seller, cfg: Config, state: FSMContext) -> None:
    data = await state.get_data()
    if "recipient" not in data or "stars" not in data:
        await call.answer("Начни покупку заново", show_alert=True)
        return
    method = call.data.split(":")[1]
    try:
        order = await seller.checkout(call.from_user.id, data["recipient"], data["stars"], method)
    except SellError as e:
        await call.answer(str(e), show_alert=True)
        return
    await state.clear()
    await call.answer()
    demo = not order["pay_url"] and cfg.demo_payments
    await edit(call, texts.invoice(order, demo, cfg), kb.invoice(order, demo))


@router.callback_query(F.data.regexp(r"^demo:(\d+)$"))
async def demo_pay(call: CallbackQuery, seller: Seller) -> None:
    try:
        await seller.demo_pay(int(call.data[5:]), call.from_user.id)
    except SellError as e:
        await call.answer(str(e), show_alert=True)
        return
    await call.answer("🧪 Оплата подтверждена")
    with contextlib.suppress(TelegramBadRequest):
        await call.message.delete()


@router.callback_query(F.data.regexp(r"^chk:(\d+)$"))
async def check(call: CallbackQuery, db: Database, seller: Seller) -> None:
    order = await db.get_order(int(call.data[4:]))
    if not order or order["user_id"] != call.from_user.id:
        await call.answer(texts.NOT_FOUND, show_alert=True)
        return
    if await seller.check_payment(order):
        await call.answer("✅ Оплата найдена!")
        with contextlib.suppress(TelegramBadRequest):
            await call.message.delete()
    else:
        await call.answer(texts.NOT_PAID_YET, show_alert=True)


@router.callback_query(F.data.regexp(r"^ocancel:(\d+)$"))
async def order_cancel(call: CallbackQuery, db: Database, cfg: Config, seller: Seller) -> None:
    order = await db.get_order(int(call.data[8:]))
    if not order or order["user_id"] != call.from_user.id:
        await call.answer(texts.NOT_FOUND, show_alert=True)
        return
    ok = await db.cancel(order["id"])
    await call.answer("Заказ отменён" if ok else texts.ALREADY_PAID, show_alert=not ok)
    await home(call, cfg, seller)


@router.callback_query(F.data == "orders")
async def orders(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await edit(call, texts.my_orders(await db.user_orders(call.from_user.id)), kb.back())
