from __future__ import annotations

from decimal import Decimal

from datetime import datetime
from html import escape
from typing import Any

from bot.ui import LINE, e


def h(t: Any) -> str:
    return escape(str(t or ""), quote=False)


def rub(n) -> str:
    n = Decimal(str(n))
    return (f"{n:,.0f} ₽" if n == n.to_integral_value() else f"{n:,.2f} ₽").replace(",", " ")


def stars(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " ⭐"


METHOD = {"sbp": "СБП", "crypto": "CryptoBot"}
STATUS = {
    "pending": ("⏳", "ждёт оплаты"), "paid": ("💰", "оплачен, в очереди"), "sending": ("🚀", "отправляем"),
    "retry": ("🔄", "повторная отправка"), "done": ("✅", "звёзды отправлены"), "review": ("⚠️", "проверяется"),
    "expired": ("🕒", "истёк"), "cancelled": ("❌", "отменён"), "refunded": ("💸", "возврат"),
}


def welcome(cfg: Any, name: str, price: float) -> str:
    return (f"{e('⭐')} <b>{h(cfg.shop_name)}</b>\n<i>звёзды Telegram без комиссий Apple и Google</i>\n{LINE}\n"
            f"Привет, <b>{h(name)}</b>! {e('👋')}\n\n"
            f"{e('💎')} Курс: <b>{rub(price)}</b> за звезду\n"
            f"{e('⚡')} Звёзды приходят автоматически за 1–2 минуты после оплаты\n"
            f"{e('🎁')} Можно купить себе или подарить другу по @username\n"
            f"{e('🛡')} Покупка через официальный Fragment: аккаунту ничего не грозит")


HOW = (f"{e('ℹ️')} <b>Как это работает</b>\n{LINE}\n"
       f"<b>1.</b> Указываешь, кому отправить звёзды: себе или другу по @username\n"
       f"<b>2.</b> Выбираешь количество, от 50 звёзд\n"
       f"<b>3.</b> Оплачиваешь по СБП или криптой через CryptoBot\n"
       f"<b>4.</b> Бот покупает звёзды на <b>fragment.com</b> (официальная площадка Telegram), "
       f"и они приходят получателю\n\n"
       f"<blockquote expandable>{e('🛡')} <b>Гарантии</b>\n"
       f"• Оплата засчитывается только после подтверждения платёжной системой.\n"
       f"• Одна оплата = одна отправка: повторные уведомления не приведут к двойной отправке.\n"
       f"• Если отправка задержалась, заказ проверит человек: звёзды придут, или деньги вернутся.</blockquote>")


def support(cfg: Any) -> str:
    who = f"@{h(cfg.support_username)}" if cfg.support_username else "администратору"
    return f"{e('🆘')} <b>Поддержка</b>\n\nПиши {who} и укажи номер заказа из «Моих заказов»."


ASK_RECIPIENT = f"{e('🎁')} <b>Кому отправить звёзды?</b>\n{LINE}\nВыбери себя или отправь @username друга."
ASK_USERNAME = (f"{e('✏️')} Отправь <b>@username</b> получателя одним сообщением\n"
                f"(можно ссылку <code>t.me/username</code>).\n<i>/cancel — отмена</i>")
NO_USERNAME = (f"{e('⚠️')} У тебя нет @username: Fragment отправляет звёзды только на username.\n"
               f"Задай его в настройках Telegram или отправь звёзды другу.")
RECIPIENT_NOT_FOUND = "Такой пользователь не найден. Проверь @username: это должен быть человек, а не бот или канал."
SOURCE_DOWN = "Fragment сейчас не отвечает, попробуй через пару минут"


def ask_amount(recipient: str, price: float, cfg: Any) -> str:
    return (f"{e('⭐')} <b>Сколько звёзд?</b>\n{LINE}\nПолучатель: <b>@{h(recipient)}</b>\n"
            f"Курс: <b>{rub(price)}</b> за звезду\n\nВыбери пакет или введи своё количество "
            f"({cfg.min_stars}–{cfg.max_stars:,}).".replace(",", " "))


ASK_CUSTOM = f"{e('✏️')} Введи количество звёзд числом, например <code>750</code>\n<i>/cancel — отмена</i>"


def bad_amount(a: int, b: int) -> str:
    return f"Количество: от {a} до {b:,} звёзд".replace(",", " ")


def summary(recipient: str, n: int, price: int) -> str:
    return (f"{e('🧾')} <b>Заказ</b>\n{LINE}\n{e('🎁')} Получатель: <b>@{h(recipient)}</b>\n"
            f"{e('⭐')} Количество: <b>{stars(n)}</b>\n{e('💰')} К оплате: <b>{rub(price)}</b>\n\n"
            f"Выбери способ оплаты {e('👇')}")


def invoice(order: Any, demo: bool, cfg: Any) -> str:
    until = datetime.fromtimestamp(order["expires_at"]).strftime("%H:%M")
    how = {"sbp": "Нажми «Оплатить по СБП», отсканируй QR или выбери банк.",
           "crypto": "Нажми «Оплатить в CryptoBot»: можно USDT или TON."}[order["method"]]
    if demo:
        how = f"{e('🧪')} <b>Демо-режим</b>: реального счёта нет, кнопка ниже имитирует оплату."
    return (f"{e('🧾')} <b>Заказ #{order['id']}</b> · {METHOD[order['method']]}\n{LINE}\n"
            f"{e('🎁')} @{h(order['recipient'])} · <b>{stars(order['stars'])}</b>\n"
            f"{e('💰')} К оплате: <b>{rub(order['price_rub'])}</b>\n{e('⏳')} Счёт действует до <b>{until}</b>\n\n"
            f"{how}\nПосле оплаты звёзды отправятся автоматически.")


def pay_description(shop: str, oid: int, n: int) -> str:
    return f"{shop}: {n} Telegram Stars, заказ #{oid}"


def paid(order: Any) -> str:
    return (f"{e('💰')} <b>Оплата по заказу #{order['id']} получена!</b>\n"
            f"{e('🚀')} Покупаю {stars(order['stars'])} для @{h(order['recipient'])}, обычно это 1–2 минуты…")


def delivered(order: Any, source: str) -> str:
    tx = ""
    if source == "fragment" and order["tx"]:
        tx = f'\n{e("🔗")} <a href="https://tonviewer.com/transaction/{h(order["tx"])}">Транзакция в блокчейне</a>'
    demo = f"\n{e('🧪')} <i>Демо-режим: реальной отправки не было.</i>" if source == "demo" else ""
    return (f"{e('🎉')} <b>Готово!</b>\n{LINE}\n{e('⭐')} <b>{stars(order['stars'])}</b> отправлены "
            f"<b>@{h(order['recipient'])}</b>\nЗаказ #{order['id']} · {rub(order['price_rub'])}{tx}{demo}\n\n"
            f"Спасибо за покупку! {e('💫')}")


def delayed(order: Any, cfg: Any) -> str:
    who = f"@{h(cfg.support_username)}" if cfg.support_username else "администратор"
    return (f"{e('⏳')} <b>Заказ #{order['id']}: отправка задержалась.</b>\n"
            f"Оплата у нас, деньги не потеряются. {who} уже проверяет заказ: звёзды придут, "
            f"или мы вернём оплату.")


def my_orders(rows: list) -> str:
    if not rows:
        return f"{e('📦')} <b>Мои заказы</b>\n\n{e('📭')} Заказов пока нет."
    lines = [f"<b>#{o['id']}</b> · {stars(o['stars'])} → @{h(o['recipient'])} · {rub(o['price_rub'])}\n"
             f"     {STATUS.get(o['status'], ('', o['status']))[0]} {STATUS.get(o['status'], ('', o['status']))[1]}"
             for o in rows]
    return f"{e('📦')} <b>Мои заказы</b>\n{LINE}\n" + "\n".join(lines)


SALES_OFF = "Продажи временно приостановлены, загляни чуть позже"
METHOD_OFF = "Этот способ оплаты сейчас недоступен"
TOO_MANY = "Слишком много заказов за час, попробуй позже"
PAY_ERROR = "Не удалось создать счёт, попробуй ещё раз через минуту"
DEMO_OFF = "Демо-оплата отключена"
NOT_FOUND = "Заказ не найден"
ALREADY_PAID = "Этот заказ уже оплачен или закрыт"
NOT_PAID_YET = "Оплата пока не пришла. Если уже оплатил, подожди минуту: проверим автоматически."
CANCELLED = f"{e('❌')} Отменено"

# ---- admin -------------------------------------------------------------------------
ADMIN = f"{e('⚙️')} <b>Админ-панель</b>\n{LINE}"


def admin_home(st: dict, price: float, sales: bool, ton: Any, usdt: Any, mode: str) -> str:
    bal = f"{ton:.2f} TON" if ton is not None else "недоступен"
    if usdt is not None:
        bal += f" · {usdt:.2f} USDT"
    return (f"{e('⚙️')} <b>Админ-панель</b>\n{LINE}\n"
            f"Режим звёзд: <b>{'Fragment' if mode == 'fragment' else '🧪 демо'}</b>\n"
            f"{e('💎')} Кошелёк: <b>{bal}</b>\n"
            f"{e('💰')} Курс: <b>{rub(price)}</b>/⭐ · Продажи: <b>{'вкл' if sales else 'выкл'}</b>\n{LINE}\n"
            f"<b>За 24 часа:</b> {st['today']['n']} заказов · {stars(st['today']['stars'])} · {rub(st['today']['rub'])}\n"
            f"<b>Всего:</b> {st['total']['n']} заказов · {stars(st['total']['stars'])} · {rub(st['total']['rub'])}\n"
            f"{e('👥')} Покупателей: {st['users']} · В очереди: {st['queue']}\n"
            + (f"\n{e('⚠️')} <b>Требуют проверки: {st['review']}</b>" if st["review"] else ""))


ASK_PRICE = f"{e('💰')} Новый курс в рублях за звезду, например <code>1.55</code>\n<i>/cancel — отмена</i>"
BAD_PRICE = "Нужно число от 0.5 до 10, например 1.55"


def admin_list(title: str, rows: list) -> str:
    if not rows:
        return f"{e('📭')} <b>{h(title)}</b>\n\nПусто."
    return f"{e('🧾')} <b>{h(title)}</b>\n{LINE}\nНажми на заказ."


def admin_order(o: Any) -> str:
    st = STATUS.get(o["status"], ("", o["status"]))
    err = f"\n{e('⚠️')} <code>{h(o['last_error'])}</code>" if o["last_error"] else ""
    intent = f"\n{e('🔗')} Подписанный перевод сохранён: <code>{h(o['intent'])[:120]}</code>" if o["intent"] else ""
    return (f"{e('🧾')} <b>Заказ #{o['id']}</b> · {st[0]} {st[1]}\n{LINE}\n"
            f"👤 <code>{o['user_id']}</code> → @{h(o['recipient'])}\n"
            f"{e('⭐')} {stars(o['stars'])} · {e('💰')} {rub(o['price_rub'])} · {METHOD.get(o['method'])}\n"
            f"Оплата: <code>{h(o['charge_id'] or '—')}</code>\nПопыток отправки: {o['attempts']}"
            f"{err}{intent}\nTX: <code>{h(o['tx'] or '—')}</code>")


def admin_sale(o: Any) -> str:
    return (f"{e('💰')} <b>Продажа #{o['id']}</b>: {stars(o['stars'])} → @{h(o['recipient'])} · "
            f"{rub(o['price_rub'])} · {METHOD.get(o['method'])}")


def admin_review(o: Any, reason: str, unknown: bool) -> str:
    risk = (f"{e('⚠️')} Перевод мог уйти: проверь кошелёк по сохранённому переводу, прежде чем отправлять заново!"
            if unknown else "Денег с кошелька не списано, можно безопасно повторить.")
    return (f"{e('⚠️')} <b>Заказ #{o['id']} требует проверки</b>\n{stars(o['stars'])} → @{h(o['recipient'])} · "
            f"{rub(o['price_rub'])}\nПричина: <code>{h(reason)}</code>\n{risk}\n/admin → «Проверить»")


def admin_mismatch(o: Any, st: dict) -> str:
    return (f"{e('⚠️')} <b>Сумма оплаты не совпала</b>, заказ #{o['id']}: ждали {rub(o['price_rub'])}, "
            f"пришло {h(st.get('amount'))} {h(st.get('currency'))}. Звёзды не отправлены.")


def low_balance(ton: Any) -> str:
    return f"{e('⚠️')} <b>Мало TON на кошельке:</b> {ton:.2f}. Пополни, иначе отправки начнут падать."
