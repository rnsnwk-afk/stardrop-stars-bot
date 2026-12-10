from __future__ import annotations

import math

from aiogram.types import InlineKeyboardMarkup as Kb

from bot.texts import STATUS
from bot.ui import DANGER, PRIMARY, SUCCESS, btn, markup


def main(is_admin: bool) -> Kb:
    rows = [[btn("Купить звёзды", "⭐", style=SUCCESS, callback_data="buy")],
            [btn("Мои заказы", "📦", callback_data="orders"), btn("Как это работает", "ℹ️", callback_data="how")],
            [btn("Поддержка", "🆘", callback_data="support")]]
    if is_admin:
        rows.append([btn("Админ-панель", "⚙️", callback_data="adm")])
    return markup(*rows)


def back() -> Kb:
    return markup([btn("Меню", "⬅️", callback_data="menu")])


def recipient(username: str | None) -> Kb:
    rows = []
    if username:
        rows.append([btn(f"Себе (@{username})", "👤", style=PRIMARY, callback_data="to:me")])
    rows.append([btn("Другу по @username", "🎁", callback_data="to:other")])
    rows.append([btn("Меню", "⬅️", callback_data="menu")])
    return markup(*rows)


def amounts(packages: tuple[int, ...], price) -> Kb:
    from bot.services.seller import quote
    btns = [btn(f"{p} ⭐ · {quote(p, price)} ₽", None, callback_data=f"amt:{p}") for p in packages]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([btn("Своё количество", "✏️", callback_data="amt:custom")])
    rows.append([btn("Другой получатель", "⬅️", callback_data="buy")])
    return markup(*rows)


def methods(available: list[str]) -> Kb:
    rows = []
    if "sbp" in available:
        rows.append([btn("СБП", "⚡", style=SUCCESS, callback_data="pay:sbp")])
    if "crypto" in available:
        rows.append([btn("CryptoBot (USDT / TON)", "💎", style=PRIMARY, callback_data="pay:crypto")])
    rows.append([btn("Изменить количество", "⬅️", callback_data="amt:back")])
    return markup(*rows)


def invoice(order, demo: bool) -> Kb:
    rows = []
    if order["pay_url"]:
        label = "Оплатить по СБП" if order["method"] == "sbp" else "Оплатить в CryptoBot"
        rows.append([btn(label, "💰", style=SUCCESS, url=order["pay_url"])])
        rows.append([btn("Я оплатил, проверить", "🔄", style=PRIMARY, callback_data=f"chk:{order['id']}")])
    if demo:
        rows.append([btn("Демо-оплата", "🧪", style=SUCCESS, callback_data=f"demo:{order['id']}")])
    rows.append([btn("Отменить", "❌", style=DANGER, callback_data=f"ocancel:{order['id']}")])
    return markup(*rows)


def after_delivery() -> Kb:
    return markup([btn("Купить ещё", "⭐", style=SUCCESS, callback_data="buy"),
                   btn("Мои заказы", "📦", callback_data="orders")])


def cancel_input() -> Kb:
    return markup([btn("Отмена", "❌", callback_data="menu")])


# ---- admin --------------------------------------------------------------------------
def admin(sales: bool, review: int) -> Kb:
    rows = []
    if review:
        rows.append([btn(f"Проверить ({review})", "⚠️", style=DANGER, callback_data="a:list:review")])
    rows += [[btn("Курс", "💰", callback_data="a:price"),
              btn("Остановить продажи" if sales else "Включить продажи", "🚫" if sales else "✅",
                  style=DANGER if sales else SUCCESS, callback_data="a:sales")],
             [btn("Последние заказы", "🧾", callback_data="a:list:recent"), btn("Обновить", "🔄", callback_data="adm")],
             [btn("Меню", "⬅️", callback_data="menu")]]
    return markup(*rows)


def admin_list(rows, kind: str) -> Kb:
    out = [[btn(f"#{o['id']} · {o['stars']} ⭐ → @{o['recipient']}", STATUS.get(o["status"], ("•",))[0],
                callback_data=f"a:o:{o['id']}")] for o in rows]
    out.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*out)


def admin_order(o) -> Kb:
    rows = []
    if o["status"] == "review":
        rows.append([btn("Отправить заново", "🔄", style=PRIMARY, callback_data=f"a:resend:{o['id']}")])
        rows.append([btn("Отметить выполненным", "✅", style=SUCCESS, callback_data=f"a:done:{o['id']}"),
                     btn("Оформлен возврат", "💸", style=DANGER, callback_data=f"a:refund:{o['id']}")])
    rows.append([btn("Админ-панель", "⬅️", callback_data="adm")])
    return markup(*rows)


def confirm_resend(oid: int) -> Kb:
    return markup([btn("Да, кошелёк проверен: отправить", "🔄", style=DANGER, callback_data=f"a:resend_ok:{oid}")],
                  [btn("Нет", "⬅️", callback_data=f"a:o:{oid}")])
