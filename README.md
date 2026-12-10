<div align="center">

# StarDrop

**Автопродажа звёзд Telegram через Fragment: оплата СБП и CryptoBot, доставка за 1–2 минуты.**

[![tests](https://github.com/rnsnwk-afk/stardrop-stars-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/rnsnwk-afk/stardrop-stars-bot/actions/workflows/tests.yml) ![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white) ![aiogram](https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white) ![Telegram Stars](https://img.shields.io/badge/оплата-Telegram%20Stars-F5B700) ![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

</div>

<p align="center"><a href="https://t.me/StarDropDemo3770bot"><img src="https://img.shields.io/badge/Живое_демо-@StarDropDemo3770bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="демо"></a></p>

<p align="center"><b>Попробовать:</b> <a href="https://t.me/StarDropDemo3770bot">@StarDropDemo3770bot</a>. Пройди покупку до счёта. Оплата в демо-режиме, звёзды не отправляются.</p>

## Как выглядит

<p align="center"><img src="docs/chat.png" width="380" alt="чат с ботом"></p>

## Описание

Бот принимает оплату в рублях (СБП через **Platega**) или криптой (**CryptoBot**), сам покупает звёзды на **fragment.com** с твоего TON-кошелька и отправляет их покупателю или его другу по @username. Написан на **aiogram 3**.

## Как это работает

```
покупатель → @username и количество → счёт (СБП / CryptoBot)
          → платёжка подтверждает оплату (проверка суммы и номера заказа)
          → очередь отправки → Fragment: покупка звёзд на username, оплата с TON-кошелька
          → «⭐ 500 звёзд отправлены @friend» + ссылка на транзакцию
```

## Возможности

**Покупателю**
- Себе в одно нажатие (если есть @username) или в подарок по `@username` / `t.me/username`
- Пакеты 50, 100, 250, 500, 1000, 2500 или своё количество. Цена считается сразу
- Получатель проверяется через Fragment ещё до оплаты: опечатка, бот или канал отсеиваются
- Оплата СБП или CryptoBot (USDT/TON, счёт выставляется в рублях). Звёзды приходят автоматически
- «Мои заказы» со статусами

**Администратору** (`/admin`)
- Баланс TON- и USDT-кошелька, продажи за сутки и за всё время, очередь отправки
- Курс за звезду меняется на лету. Стоп-кран останавливает продажи одной кнопкой
- Заказы, требующие проверки, с действиями «Отправить заново» (с подтверждением, что кошелёк проверен), «Отметить выполненным» и «Оформлен возврат»
- Алерты о каждой продаже, о несовпавшей сумме, о проблемной отправке и о низком балансе кошелька

## Защита денег

| Риск | Защита |
|---|---|
| Поддельное «я оплатил» | Оплата засчитывается только по ответу API платёжки (`GET /transaction/{id}`, `getInvoices`): совпадают статус, сумма, валюта и `payload` с секретным токеном заказа |
| Двойное уведомление об оплате | `mark_paid` — условный `UPDATE`, срабатывает один раз |
| Две отправки одного заказа | Заказ забирается в отправку атомарно (`paid → sending`). Тест с двумя параллельными воркерами |
| Бот упал посреди отправки | Подписанный TON-перевод сохраняется в БД **до** отправки. После перезапуска такие заказы уходят на ручную проверку, автоматического повтора нет |
| Ошибка Fragment или сети | Повтор только для ошибок, где гарантированно ничего не списано (`retryable`), максимум 3 попытки. Остальные идут на проверку |
| Повтор без проверки | Кнопка «Отправить заново» требует подтвердить, что кошелёк проверен |
| Оплатили просроченный или отменённый заказ | Оплата всё равно засчитывается и звёзды отправляются: деньги покупателя не теряются |
| Злоупотребления | Лимит заказов в час, один открытый счёт на пользователя, границы количества 50…100 000 |
| Кошелёк опустел | Алерт при балансе ниже `LOW_BALANCE_TON` |

Отправка идёт строго по одной: один кошелёк — один `seqno`, переводы не конфликтуют.

## Запуск

```bash
pip install -r requirements.txt
cp .env.example .env
python -m bot.main          # по умолчанию STARS_MODE=demo
```

### Боевой режим

1. `pip install pyfragment` (MIT, github.com/bohd4nx/pyfragment). Библиотека подписывает и отправляет TON-переводы на Fragment.
2. Заведи **отдельный** кошелёк (Tonkeeper, V5R1) и держи на нём только оборотные TON.
3. Зайди на fragment.com, привяжи этот кошелёк и скопируй cookies `stel_token` и `stel_ton_token` в `FRAGMENT_COOKIES`.
4. Получи ключ API на tonconsole.com и укажи его в `FRAGMENT_API_KEY`.
5. Впиши в `.env` ключи Platega и/или токен CryptoBot. Выстави `STARS_MODE=fragment` и `DEMO_PAYMENTS=0`.
6. Сначала проверь на тестовой покупке в 50 звёзд. CryptoBot можно погонять в тестнете (`CRYPTOBOT_TESTNET=1`, токен из @CryptoTestnetBot).

> Сид-фразу и cookies нельзя коммитить и никому передавать: `.env` уже в `.gitignore`.

## Тесты

```bash
python -m unittest -v tests.test_seller   # 17 офлайн-тестов денежной логики
./run_e2e.sh                              # живой сценарий в демо-режиме двумя аккаунтами
```

## Структура

```
bot/
  services/seller.py     заказ → счёт → подтверждение → очередь отправки, алерты
  services/stars.py      источник звёзд: DemoStars / FragmentStars (pyfragment), классификация исходов
  services/cryptobot.py  Crypto Pay API: счета в рублях, проверка, подпись вебхука
  services/platega.py    СБП через Platega
  db.py                  SQLite: заказы со статусами, настройки, пользователи
  handlers/user.py       покупка
  handlers/admin.py      админ-панель
  texts.py, keyboards.py, ui.py
```

---

<p align="center">Автор: <b>severom</b> · нужен похожий бот? Пишите в Telegram <a href="https://t.me/cunemu"><b>@cunemu</b></a></p>
