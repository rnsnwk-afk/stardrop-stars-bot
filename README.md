<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="StarDrop — Доставка Telegram Stars" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/StarDropDemo3770bot"><img src="docs/readme/demo-gold.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
</p>

<p align="center"><strong>Автопродажа звёзд Telegram через Fragment: оплата СБП и CryptoBot, доставка за 1–2 минуты.</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/stardrop-stars-bot/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Telegram_Stars-F5B700?logo=telegram&logoColor=white" alt="Telegram Stars">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Получатель → Оплата → Звёзды" width="100%"></picture></a>
</p>

<p align="center"><b>Попробовать:</b> <a href="https://t.me/StarDropDemo3770bot">@StarDropDemo3770bot</a>. Пройди покупку до счёта. Оплата в демо-режиме, звёзды не отправляются.</p>

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Как выглядит

<p align="center"><img src="docs/chat.png" width="380" alt="чат с ботом"></p>

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Описание

Бот принимает оплату в рублях (СБП через **Platega**) или криптой (**CryptoBot**), сам покупает звёзды на **fragment.com** с твоего TON-кошелька и отправляет их покупателю или его другу по @username. Написан на **aiogram 3**.

## <a><img src="docs/readme/book.svg" width="35" alt="" align="absmiddle"></a>Как это работает

```
покупатель → @username и количество → счёт (СБП / CryptoBot)
          → платёжка подтверждает оплату (проверка суммы и номера заказа)
          → очередь отправки → Fragment: покупка звёзд на username, оплата с TON-кошелька
          → «⭐ 500 звёзд отправлены @friend» + ссылка на транзакцию
```

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Возможности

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

## <a><img src="docs/readme/shield.svg" width="35" alt="" align="absmiddle"></a>Защита денег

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

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Запуск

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

## <a><img src="docs/readme/check.svg" width="35" alt="" align="absmiddle"></a>Тесты

```bash
python -m unittest -v tests.test_seller   # 17 офлайн-тестов денежной логики
./run_e2e.sh                              # живой сценарий в демо-режиме двумя аккаунтами
```

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Структура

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

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-gold.svg" alt="Написать в Telegram" width="222"></a>
</p>

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/stardrop-stars-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=ffcc65" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/stardrop-stars-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=ffcc65" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/stardrop-stars-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=ffcc65" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/stardrop-stars-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=ffcc65" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/stardrop-stars-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=ffcc65" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/actions"><img src="https://github.com/rnsnwk-afk/stardrop-stars-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="10 коммитов в main. Языки проекта — Python, Shell" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 10" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать stardrop-stars-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/stardrop-stars-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/stardrop-stars-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/stardrop-stars-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
