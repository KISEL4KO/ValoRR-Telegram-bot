# VALORANT Lore Bot

Telegram-бот ValoRR™ — справочник по агентам VALORANT: роли, способности, подробная статистика с PNG-карточками, описание и лор персонажей. Данные берутся из [valorant-api.com](https://valorant-api.com) и автоматически обновляются с выходом нового патча.

> Фанатский некоммерческий проект. Не связан с Riot Games и не одобрен ею. VALORANT и все связанные материалы — собственность Riot Games.

## Возможности

* 🎯 Навигация по агентам через меню и кнопки: роль → агент → карточка
* 👤 Карточка агента с портретом, ролью (на русском) и описанием
* ⚡ Все способности агента (`Q`, `E`, `C`, ультимейт, пассивка) в виде стилизованных **PNG-карточек** с описанием, плитками параметров (цена, заряды, очки ульты, перезарядка/кулдауны, задержки, длительность, урон, прочность) и подсветкой активного слота
* 📊 **JoJo-радар характеристик** (5 осей со шкалой рангов `E..S`, подсветкой вершин и бейджами рангов) и локализованными ролями (`Дуэлянт`, `Зачинщик`, `Специалист`, `Страж`)
* 🏷 Версия сервиса (`service_version`) на карточках подтягивается из `config.json` (например, `ВЕРСИЯ 2.0`), независимо от патча игры
* 📜 Лор всех 30 агентов в формате Rich Messages (таблица-досье, заголовки, списки) с резервным откатом на HTML
* 🎬 Бесшумная гифка-презентация агента над текстом лора (с кэшированием `file_id`)
* 🛠 Версия игрового патча в меню и автообновление базы данных при старте бота

## Стек

* **Python 3.11+**
* [**aiogram 3.31+**](https://docs.aiogram.dev/) — Telegram Bot API (включая Rich Messages)
* [**matplotlib**](https://matplotlib.org/) и [**numpy**](https://numpy.org/) — генерация PNG-карточек способностей и JoJo-радара
* **SQLite** — локальное хранение агентов и базовых способностей
* **requests** — HTTP-запросы к `valorant-api.com`
* **python-dotenv** — загрузка конфигурации из `.env`

## Архитектура и структура проекта

Проект организован по принципам **Clean Architecture** и **SOLID**: бизнес-правила и сценарии приложения изолированы от Telegram, SQLite, HTTP-клиента и рендеринга графиков, а зависимости направлены строго снаружи внутрь (`adapters` → `use_cases` → `domain`).

```
ValoRR-Telegram-bot/
├── app/
│   ├── domain/                     # Entities: модели и чистые бизнес-правила
│   │   ├── models.py               # Agent, Ability, AgentStatsDoc
│   │   └── rules.py                # Расчёт закупа, порядок слотов, нормализация имён
│   │
│   ├── use_cases/                  # Use Cases: сценарии и контракты
│   │   ├── ports.py                # Protocol-интерфейсы хранилищ, API и графиков
│   │   ├── sync_agents.py          # Сценарий обновления базы при выходе нового патча
│   │   └── agent_queries.py        # Сценарии карточек, умений, радара, лора и чтения config.json
│   │
│   └── adapters/                   # Interface Adapters: внешние сервисы и UI
│       ├── api/
│       │   └── valorant_api.py     # HTTP-клиент valorant-api.com
│       ├── storage/
│       │   ├── sqlite_repo.py      # Репозиторий агентов и способностей поверх SQLite
│       │   └── file_repo.py        # Репозитории JSON-статистики и файлов лора
│       ├── charts/
│       │   └── renderer.py         # Генерация PNG-карточек способностей и JoJo-радара (Matplotlib)
│       └── telegram/
│           ├── callbacks.py        # Классы CallbackData для кнопок
│           ├── keyboards.py        # Генераторы inline-клавиатур
│           ├── presenters.py       # Форматирование текста под HTML и Rich Message
│           └── handlers.py         # Роутер aiogram и управление экранами
│
├── lore/                           # Лор агентов (<slug>.txt) и видео (<slug>_present_video.mp4)
├── statistics/                     # JSON-файлы с числовыми параметрами способностей и радара
├── tests/                          # Автотесты (pytest)
├── config.json                     # Конфигурация сервиса (service_version и др.)
├── CONTRIBUTING_DATA.md            # Регламент обновления statistics/*.json, lore/*.txt и версионирования
├── main.py                         # Composition Root: сборка зависимостей и запуск бота
├── requirements.txt                # Прямые зависимости проекта
├── .env                            # Токен бота (исключён из Git)
└── valo_bot.db                     # База данных SQLite (создаётся автоматически)
```

## База данных и конфигурация

| Источник / таблица | Что хранит |
| --- | --- |
| `agents` (SQLite) | `uuid`, имя, роль, описание, ссылка на портрет, версия патча игры |
| `abilities` (SQLite) | способности агента: `agent_uuid`, слот, название, описание |
| `config.json` | версия сервиса (`service_version`), отображаемая на PNG-карточках (`ВЕРСИЯ 2.0`) |
| `statistics/<slug>.json` | оценки радара (`1..6`), метаданные и массив `abilities` с параметрами для карточек |
| `lore/<slug>.txt` и `*_present_video.mp4` | Markdown-досье агента для Rich Messages и бесшумная видео-презентация |

`abilities` связана с `agents` через внешний ключ `agent_uuid` (`ON DELETE CASCADE`). Регламент ручного редактирования JSON-статистики, заполнения файлов лора и присвоения версий вынесен в отдельный файл **[`CONTRIBUTING_DATA.md`](CONTRIBUTING_DATA.md)**.

## Установка и запуск

1. Клонируй репозиторий и создай виртуальное окружение:

   ```bash
   git clone https://github.com/KISEL4KO/ValoRR-Telegram-bot.git
   cd ValoRR-Telegram-bot
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Linux / macOS
   ```

2. Установи зависимости:

   ```bash
   pip install -r requirements.txt
   ```

3. Создай бота у [@BotFather](https://t.me/BotFather) и положи токен в файл `.env`:

   ```env
   BOT_TOKEN=твой_токен
   ```

4. Запусти бота:

   ```bash
   python main.py
   ```

   При первом запуске база создастся и заполнится автоматически.

### Принудительное обновление базы из API

```bash
python -c "from pathlib import Path; from app.adapters.api.valorant_api import ValorantApiClient; from app.adapters.storage.sqlite_repo import SqliteAgentRepository; from app.use_cases.sync_agents import sync_agents; sync_agents(ValorantApiClient(), SqliteAgentRepository(Path('valo_bot.db')), force=True)"
```

### Как добавить гифку агента

Положи ролик в `lore/` под именем `<slug>_present_video.mp4`. **В ролике не должно быть звуковой дорожки** — иначе Telegram покажет его как видео с плеером, а не как гифку. Убрать звук без потери качества (нужен [ffmpeg](https://ffmpeg.org)):

```bash
ffmpeg -i jett_raw.mp4 -c copy -an jett_present_video.mp4
```

## Как устроено обновление данных

1. При старте `main.py` запускает сценарий `sync_agents`, передавая ему адаптер `ValorantApiClient` и репозиторий `SqliteAgentRepository`.
2. Сценарий сверяет текущую версию игры (`/v1/version`) с версией в базе. Если они совпадают — обновление пропускается.
3. Если вышел новый патч — загружаются актуальные агенты (`/v1/agents?isPlayableCharacter=true&language=ru-RU`), а игровая разметка (`<whitebold>…</>`) приводится к нейтральному виду `**…**`.
4. Адаптер Telegram (`presenters.py`) отвечает за экранирование и преобразование разметки в HTML-теги при отправке пользователю.

Лор (`lore/`) и числовые характеристики способностей (`statistics/`) кэшируются в памяти при старте и редактируются вручную без перезаписи при смене патча.

## Обновления

### v2.1.2 — 20 декабрь 2026 Обновление данных агентов

* **Добавлен miks.json с нужной статистикой** .
* **Harbor (`harbor.json`) — полный реворк:**
  * `Storm Surge` перенесена на `C` (`200` кр., 1 заряд, `windup: 0.6`, `debuff: 2.0`).
  * `High Tide` перенесена на `Q` как обычная способность (`300` кр., 1 заряд, без перезарядки).
  * `Cove` перенесена на `E` как сигнатурка (`cooldown: 30`, `duration: 19.25`, `health: 680`).
  * `Reckoning` обновлена (`debuff: 2.0`, волна с Nearsight/Slow, остановка повторным нажатием).
  * `full_buy_cost`: `650` → `500`.
* **Tejo (`tejo.json`):**
  * `Guided Salvo`: убран `cooldown`, 1 бесплатный + 1 платный заряд (`cost: 150`, `full_buy_cost`: `600` → `750`).
  * `Special Delivery`: `debuff: 4.0` → `2.5`, добавлен урон (`damage_max: 35`).
  * `Stealth Drone`: радиус импульса `30 м` → `16 м`, полное раскрытие.
* **Балансные правки остальных агентов:**
  * **Breach:** `Fault Line` (`cooldown: 60`, `windup: 1.1`, `debuff: 2.5`), `Flashpoint` (`debuff: 2.25`), `Rolling Thunder` (`ult_points: 8`, `debuff: 4.0`).
  * **Brimstone:** описание `Stim Beacon` стандартизировано (`+10%` к скорострельности и скорости).
  * **Chamber:** обновлено описание `Trademark` (без ограничения по дальности).
  * **Clove:** `Pick-me-up` (`duration: 10.0`, оверхил `50 HP`, Haste `+10%` на `3 с`), `Meddle` (радиус `4 м`), `Ruse` (макс. 1 заряд и дым `6 с` после смерти), обновлено описание `Not Dead Yet`.
  * **Cypher:** `Trapwire` (`windup: 0.7`, `debuff: 1.0`, замедление + раскрытие вместо оглушения), `Spycam` (`cooldown: 45` при уничтожении, `20 с` при подборе).
  * **Deadlock:** `Barrier Mesh` (`cost: 300`, `full_buy_cost`: `800` → `700`), `Sonic Sensor` (`debuff: 2.5`), `GravNet` (`cooldown: 50`).
  * **Fade:** `Haunt` (`cooldown: 60`, `duration: 1.5`), `Nightfall` (`debuff: 8.0`, стабильные `75 Decay`).
  * **Gekko:** `Mosh Pit` теперь подбирается (`cooldown: 20`), `Wingman` (`cooldown: 20`, `health: 60`), `Dizzy` (`cooldown: 20`), `Thrash` (`health: 180`).
  * **Iso:** `Undercut` (`uses: 1`, `cost: 300`, добавлен `suppress`, `full_buy_cost`: `600` → `500`), обновлены описания `Contingency`, `Double Tap`, `Kill Contract` (`36 м`).
  * **KAY/O:** `ZERO/point` (`cooldown: 60`), обновлены описания `FLASH/drive` и `NULL/cmd` (воскрешение `1.5 с`, стимулятор `+10%`).
  * **Killjoy:** `Nanoswarm` (`duration: 5.0`), `Alarmbot` (`health: 20`), `Turret` (`cooldown: 45` при уничтожении, реактивация `2 с`).
  * **Neon:** `Relay Bolt` (`windup: 1.0`, `debuff: 2.5`), `High Gear` (`cooldown: 60`, убран `recharge_kills`, топливо за убийство только в `Overdrive`).
  * **Omen:** `Dark Cover` (`cooldown: 40`), обновлено описание `Paranoia` (`25 м`, `20 м/с`).
  * **Phoenix:** `Curveball` (`windup: 0.6`), `Run it Back` (`ult_points`: `6` → `7`).
  * **Reyna:** `Leer` (`health: 60`), `Empress` (`ult_points`: `6` → `7`, стимулятор `+10%`), обновлено описание `Devour`.
  * **Sage:** `Barrier Orb` (`cost: 300`, `health: 600`, `full_buy_cost`: `800` → `700`), обновлены описания `Healing Orb` (`100 HP` самолечение) и `Resurrection` (`12 м`).
  * **Skye:** `Guiding Light` (добавлен `cooldown: 60`).
  * **Sova:** `Recon Bolt` (`cooldown: 60`).
  * **Veto:** `Crosscut` (`uses: 2`, `windup: 0.75`, `health: 20`, `full_buy_cost`: `400` → `600`), `Chokehold` (`health: 20`), `Interceptor` (`health: 20`, `duration: 10.0`), обновлено описание `Evolution`.
  * **Viper:** обновлены описания `Poison Cloud` и `Toxic Screen` (начальный `Decay: 10 HP`).
  * **Vyse:** `Shear` (`duration: 6.0`), `Razorvine` (`duration: 6.0`, `health: 20`), `Arc Rose` (`debuff: 2.0`, `cooldown: 45`), `Steel Garden` (`windup: 4.4`, радиус `28 м`).
  * **Waylay:** `Saturate` (`windup: 0.6`, `debuff: 3.0`), `Convergent Paths` (`windup: 1.0`, `Haste +10%`).
  * **Yoru:** `Fakeout` (`cost: 200`, `debuff: 2.0`), `Blindside` (`uses: 1`, `debuff: 1.5`), `Gatecrash` (`duration: 20.0`, `health: 20`), `full_buy_cost`: `750` → `600`.
* **Без изменений (уже актуально):** `astra.json`, `hush.json`, `jett.json`, `raze.json`.

### v2.1 — 20 декабрь 2026 (ВЫХОД ИЗ БЕТЫ ИНФОГРАФИКИ)

**Графика, локализация и версионирование**

* 🎴 Способности переведены на единые **PNG-карточки** (`render_ability_detail_card`): шапка со скошенной чертой, вкладки слотов с подсветкой активного, описание с поддержкой `**жирного**` текста и адаптивные плитки характеристик.
* 🌍 На радаре и карточках способностей добавлена локализация ролей на русский (`ROLE_NAMES_RU`: `duelist` → Дуэлянт, `initiator` → Зачинщик, `controller` → Специалист, `sentinel` → Страж).
* ⚙️ Добавлен `config.json` с полем `service_version`: на карточках вместо патча игры теперь отображается версия сервиса.
* 📘 Добавлен регламент `CONTRIBUTING_DATA.md` по работе со статистикой (`statistics/*.json`), лором (`lore/*.txt`) и правилам версионирования (SemVer).

### v2.0 — 8 декабря 2026

**Архитектура и рефакторинг**

* 🏛 Проект реорганизован по принципам **Clean Architecture** и **SOLID**: выделены слои `domain` (модели и бизнес-правила), `use_cases` (сценарии и `Protocol`-контракты) и `adapters` (SQLite, файловые хранилища, API, Matplotlib, Telegram).
* 🔌 Внешний API-клиент и база данных полностью отвязаны от HTML-разметки Telegram: в БД сохраняется нейтральный текст, а форматирование изолировано в `app/adapters/telegram/presenters.py`.
* 🧩 Монолитный `main.py` разделён на модули клавиатур, коллбэков, презентеров и хендлеров; в корне оставлен только Composition Root.

### v1.3.1 — 7 декабря 2026

**Улучшения и исправления**

* ⚡ Статистика из `statistics/` предзагружается в память при старте бота — убрано повторное чтение JSON с диска при каждом нажатии кнопки, а на радаре агента корректно отображается средний закуп по игре.
* 🛡 Усилена защита от сбоев Telegram API (безопасное удаление и редактирование сообщений при двойных кликах) и добавлено полное HTML-экранирование имён и ролей.
* 🧹 Проведена очистка репозитория и зависимостей (`requirements.txt` сокращён до 5 прямых пакетов).

### v1.3 — 23 ноября 2026

**Новое**

* 📊 Добавлена статистика и визуализация графиков (`matplotlib`) по агентам (JoJo-радар характеристик, экономика полного закупа) и по отдельным способностям.
* ⚡ Добавлены подробные карточки способностей на основе JSON-файлов из папки `statistics/`: стоимость, количество зарядов, кулдауны, задержки, длительность эффектов и дебаффов.

### v1.2 — 16 ноября 2026

**Новое**

* 📚 Лор для всех 30 агентов и бесшумные гифки-презентации для каждого персонажа.

### v1.1 — 15 ноября 2026

**Новое**

* 📜 Отправка лора в формате **Rich Message** (Bot API 10.1+) с резервным переключением на HTML и вынесением файлов в папку `lore/`.

### v1.0

* Первый релиз: меню по ролям, карточки агентов, способности, версия патча и автообновление данных из `valorant-api.com`.

## Планы (Дорожная карта 1-го этапа)

* [x] Очистить зависимости и исправить дефекты кодовой базы (Этап 1)
* [x] Реорганизовать проект по принципам Clean Architecture (Этап 2)
* [x] Перевести карточки способностей и JoJo-радар на единый дизайн, локализовать роли и вынести версию сервиса в `config.json` (Этап 3)
* [ ] Покрыть ядро и репозитории автотестами на `pytest` (Этап 4)

## Автор

Роман Локтин — [GitHub @KISEL4KO](https://github.com/KISEL4KO)