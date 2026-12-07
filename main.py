import asyncio
import html
import logging
import re
import sys
from os import getenv
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputRichMessage,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

from charts import load_all_stats, render_ability_stats, render_agent_stats
from db_helper import (
    DB_PATH,
    get_abilities,
    get_agent,
    get_agents_by_role,
    get_all_agent_names,
    get_db_version,
    get_roles,
)
from sync import sync_agents

load_dotenv()
TOKEN = getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN не найден — проверь файл .env")

dp = Dispatcher()

BASE_DIR = Path(__file__).resolve().parent
LORE_DIR = BASE_DIR / "lore"
ABILITIES_DIR = BASE_DIR / "statistics"

anim_cache: dict[str, str] = {}   # имя видео -> file_id в Telegram
lore_anims: dict[int, int] = {}   # chat_id -> message_id гифки лора
ALL_STATS: dict[str, dict] = {}   # кэш JSON-файлов из statistics/
MAX_MSG = 4000                    # лимит Telegram — 4096, оставляем запас

SLOT_ORDER = {"Ability1": 1, "Ability2": 2, "Grenade": 3, "Ultimate": 4, "Passive": 5}
SLOT_NAMES = {
    "Ability1": "Q",
    "Ability2": "E",
    "Grenade": "C",
    "Ultimate": "X (ульта)",
    "Passive": "Пассивка",
}

KEY_ORDER = {"Q": 1, "E": 2, "C": 3, "X": 4}
TYPE_NAMES = {
    "passive": "пассивка",
    "basic": "обычная",
    "signature": "сигнатурная",
    "ultimate": "ультимейт",
}

STAT_FIELDS = [
    ("cost", "💰 Цена", " кр."),
    ("ult_points", "⭐ Очки ульты", ""),
    ("uses", "🔁 Заряды", ""),
    ("recharge_kills", "☠ Убийств для заряда", ""),
    ("cooldown", "⏱ Кулдаун", " с"),
    ("windup", "⌛ Задержка", " с"),
    ("max_cast_duration", "🎯 Макс. каст", " с"),
    ("duration", "⏳ Длительность", " с"),
    ("duration_PF", "⏳ Длительность (огонь)", " с"),
    ("duration_AF", "⏳ Длительность (альт. огонь)", " с"),
    ("debuff", "💫 Дебафф", " с"),
    ("damage_max", "💥 Макс. урон", " HP"),
    ("health", "🛡 Прочность", " HP"),
]

RU_TO_FILE = {
    "бримстоун": "brimstone", "вайпер": "viper", "омен": "omen",
    "киллджой": "killjoy", "сайфер": "cypher", "сова": "sova",
    "сейдж": "sage", "феникс": "phoenix", "джетт": "jett",
    "рейна": "reyna", "рейз": "raze", "брич": "breach",
    "скай": "skye", "йору": "yoru", "астра": "astra",
    "кайо": "kayo", "чембер": "chamber", "неон": "neon",
    "фейд": "fade", "харбор": "harbor", "гекко": "gekko",
    "дэдлок": "deadlock", "изо": "iso", "клов": "clove",
    "вайс": "vyse", "техо": "tejo", "вэйлэй": "waylay",
    "вето": "veto", "миск": "miks", "микс": "miks", "хаш": "hush",
}


# ---------- CallbackData ----------

class MenuCb(CallbackData, prefix="menu"):
    action: str          # main / roles / version


class RoleCb(CallbackData, prefix="role"):
    role: str


class AgentCb(CallbackData, prefix="agent"):
    uuid: str
    view: str            # card / abilities / lore / stats


class AbilityCb(CallbackData, prefix="ab"):
    uuid: str
    idx: int


# ---------- Клавиатуры ----------

def main_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🎯 Агенты по ролям", callback_data=MenuCb(action="roles"))
    kb.button(text="🛠 Версия патча", callback_data=MenuCb(action="version"))
    kb.adjust(1)
    return kb.as_markup()


def roles_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in get_roles(DB_PATH):
        kb.button(text=role, callback_data=RoleCb(role=role))
    kb.button(text="◀ Назад", callback_data=MenuCb(action="main"))
    kb.adjust(2)
    return kb.as_markup()


def agents_kb(role: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for a in get_agents_by_role(role, DB_PATH):
        kb.button(text=a["name"], callback_data=AgentCb(uuid=a["uuid"], view="card"))
    kb.button(text="◀ К ролям", callback_data=MenuCb(action="roles"))
    kb.adjust(3)
    return kb.as_markup()


def agent_kb(agent: dict, current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    uuid = agent["uuid"]
    if current != "card":
        kb.button(text="👤 Карточка", callback_data=AgentCb(uuid=uuid, view="card"))
    if current != "abilities":
        kb.button(text="⚡ Способности", callback_data=AgentCb(uuid=uuid, view="abilities"))
    if current != "lore":
        kb.button(text="📜 Лор", callback_data=AgentCb(uuid=uuid, view="lore"))
    if agent["role"]:
        kb.button(text="◀ К агентам", callback_data=RoleCb(role=agent["role"]))
    if current != "stats":
        kb.button(text="📊 Статистика", callback_data=AgentCb(uuid=uuid, view="stats"))
    kb.adjust(2)
    return kb.as_markup()


def ordered_abilities(stats: list[dict]) -> list[tuple[int, dict]]:
    def key(item: tuple[int, dict]) -> int:
        ab = item[1]
        if ab.get("type") == "passive":
            return 5
        return KEY_ORDER.get(str(ab.get("keybind", "")).upper(), 99)

    return sorted(enumerate(stats), key=key)


def ability_label(ab: dict) -> str:
    key = ab.get("keybind") or "★"
    return f"{key} · {str(ab.get('name', '?')).title()}"


def abilities_kb(agent: dict, stats: list[dict]) -> InlineKeyboardMarkup:
    base = agent_kb(agent, "abilities")
    if not stats:
        return base
    kb = InlineKeyboardBuilder()
    for i, ab in ordered_abilities(stats):
        kb.button(text=ability_label(ab), callback_data=AbilityCb(uuid=agent["uuid"], idx=i))
    kb.adjust(3)
    return InlineKeyboardMarkup(inline_keyboard=kb.as_markup().inline_keyboard + base.inline_keyboard)


def ability_kb(agent: dict, stats: list[dict], current: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, ab in ordered_abilities(stats):
        if i != current:
            kb.button(text=ability_label(ab), callback_data=AbilityCb(uuid=agent["uuid"], idx=i))
    kb.adjust(3)
    back = InlineKeyboardBuilder()
    back.button(text="◀ К способностям", callback_data=AgentCb(uuid=agent["uuid"], view="abilities"))
    return InlineKeyboardMarkup(inline_keyboard=kb.as_markup().inline_keyboard + back.as_markup().inline_keyboard)


# ---------- Тексты и файлы ----------

def agent_file_stem(name: str) -> str:
    key = re.sub(r"\W", "", name.lower())
    return RU_TO_FILE.get(key, key)


def lore_path(name: str) -> Path:
    return LORE_DIR / f"{agent_file_stem(name)}.txt"


def load_agent_doc(agent: dict) -> dict:
    return ALL_STATS.get(agent_file_stem(agent["name"]), {})


def load_ability_stats(agent: dict) -> list[dict]:
    return load_agent_doc(agent).get("abilities", [])


def card_text(agent: dict) -> str:
    name = html.escape(agent["name"])
    role = html.escape(agent["role"]) if agent["role"] else "без роли"
    desc = agent["description"] or ""
    return f"<b>{name}</b> — {role}\n\n{desc}"


def abilities_text(agent: dict) -> str:
    abilities = get_abilities(agent["uuid"], DB_PATH)
    abilities.sort(key=lambda a: SLOT_ORDER.get(a["slot"], 99))
    parts = [f"<b>Способности {html.escape(agent['name'])}</b>"]
    for ab in abilities:
        key = html.escape(SLOT_NAMES.get(ab["slot"], ab["slot"] or "?"))
        ab_name = html.escape(ab["name"])
        desc = ab["description"] or ""
        parts.append(f"<b>[{key}] {ab_name}</b>\n{desc}")
    return "\n\n".join(parts)


def fmt_num(v) -> str:
    if isinstance(v, (int, float)):
        return f"{v:g}".replace(".", ",")
    return str(v)


def ability_text(ab: dict) -> str:
    key = html.escape(str(ab.get("keybind") or "★"))
    name = html.escape(str(ab.get("name", "?")).title())
    head = f"<b>[{key}] {name}</b>"
    kind = TYPE_NAMES.get(ab.get("type"))
    if kind:
        head += f" — {kind}"
    parts = [head]

    if ab.get("description"):
        parts.append(html.escape(ab["description"]))

    lines = []
    for field, label, unit in STAT_FIELDS:
        v = ab.get(field)
        if v is None:
            continue
        if field == "cost" and v == 0:
            lines.append(f"{label}: бесплатно")
        else:
            lines.append(f"{label}: {fmt_num(v)}{unit}")
    if lines:
        parts.append("\n".join(lines))

    if len(parts) == 1:
        parts.append("Данных пока нет.")
    return "\n\n".join(parts)


def log_missing_lore() -> None:
    missing = [
        name
        for name in get_all_agent_names(DB_PATH)
        if not lore_path(name).exists()
    ]
    if missing:
        logging.warning("Нет файла лора для: %s", ", ".join(missing))


def lore_markdown(agent: dict) -> str | None:
    path = lore_path(agent["name"])
    if not path.exists():
        return None
    raw = path.read_text(encoding="utf-8-sig").strip()
    return f"# Лор {agent['name']}\n\n{raw}"


def lore_text(agent: dict) -> str:
    title = f"<b>Лор {html.escape(agent['name'])}</b>"
    path = lore_path(agent["name"])
    if not path.exists():
        return f"{title}\n\nЛор пока не добавлен."

    raw = path.read_text(encoding="utf-8-sig").strip()
    lines = []
    for line in raw.splitlines():
        if line.startswith("### "):
            lines.append(f"\n<b>{html.escape(line[4:].strip())}</b>")
        else:
            lines.append(html.escape(line))
    text = f"{title}\n\n" + "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)

    if len(text) > MAX_MSG:
        text = text[:MAX_MSG].rsplit("\n", 1)[0] + "\n\n…"
    return text


# ---------- Показ экранов ----------

async def _safe_delete(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramBadRequest:
        pass


async def clear_lore_anim(bot: Bot, chat_id: int) -> None:
    msg_id = lore_anims.pop(chat_id, None)
    if msg_id:
        await _safe_delete(bot, chat_id, msg_id)


async def show_photo(
    call: CallbackQuery,
    png: bytes,
    filename: str,
    caption: str,
    kb: InlineKeyboardMarkup,
) -> None:
    await clear_lore_anim(call.bot, call.message.chat.id)
    photo = BufferedInputFile(png, filename=filename)
    caption = caption[:1024]
    if call.message.photo:
        try:
            await call.message.edit_media(
                InputMediaPhoto(media=photo, caption=caption),
                reply_markup=kb,
            )
            return
        except TelegramBadRequest as e:
            if "message is not modified" in str(e):
                return
    await _safe_delete(call.bot, call.message.chat.id, call.message.message_id)
    await call.message.answer_photo(photo, caption=caption, reply_markup=kb)


async def show_text(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
    await clear_lore_anim(call.bot, call.message.chat.id)
    if call.message.text is None:
        await _safe_delete(call.bot, call.message.chat.id, call.message.message_id)
        await call.message.answer(text, reply_markup=kb)
    else:
        try:
            await call.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest as e:
            if "message is not modified" not in str(e):
                raise


async def show_card(call: CallbackQuery, agent: dict) -> None:
    await clear_lore_anim(call.bot, call.message.chat.id)
    kb = agent_kb(agent, "card")
    caption = card_text(agent)[:1024]
    await _safe_delete(call.bot, call.message.chat.id, call.message.message_id)
    if agent["portrait_url"]:
        await call.message.answer_photo(agent["portrait_url"], caption=caption, reply_markup=kb)
    else:
        await call.message.answer(caption, reply_markup=kb)


async def send_lore(message: Message, agent: dict, kb: InlineKeyboardMarkup) -> None:
    md = lore_markdown(agent)
    if md is not None:
        try:
            await message.answer_rich(InputRichMessage(markdown=md), reply_markup=kb)
            return
        except TelegramAPIError as e:
            logging.warning("Rich-лор %s не отправился, шлю обычный текст: %s", agent["name"], e)
    await message.answer(lore_text(agent), reply_markup=kb)


async def show_lore(call: CallbackQuery, agent: dict) -> None:
    kb = agent_kb(agent, "lore")
    await clear_lore_anim(call.bot, call.message.chat.id)
    await _safe_delete(call.bot, call.message.chat.id, call.message.message_id)

    video = LORE_DIR / f"{agent_file_stem(agent['name'])}_present_video.mp4"
    if video.exists():
        media = anim_cache.get(video.name) or FSInputFile(video)
        anim_msg = await call.message.answer_animation(media)
        media_obj = anim_msg.animation or anim_msg.video
        if media_obj:
            anim_cache[video.name] = media_obj.file_id
        lore_anims[call.message.chat.id] = anim_msg.message_id

    await send_lore(call.message, agent, kb)


# ---------- Обработчики ----------

@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await clear_lore_anim(message.bot, message.chat.id)
    await message.answer(
        "Привет! Здесь лор и способности агентов VALORANT.\nВыбери раздел:",
        reply_markup=main_menu_kb(),
    )


@dp.callback_query(MenuCb.filter(F.action == "main"))
async def on_main(call: CallbackQuery) -> None:
    await show_text(call, "Выбери раздел:", main_menu_kb())
    await call.answer()


@dp.callback_query(MenuCb.filter(F.action == "roles"))
async def on_roles(call: CallbackQuery) -> None:
    await show_text(call, "Выбери роль:", roles_kb())
    await call.answer()


@dp.callback_query(MenuCb.filter(F.action == "version"))
async def on_version(call: CallbackQuery) -> None:
    version = get_db_version(DB_PATH)
    version = ".".join(version.split(".")[:2]) if version else "неизвестна"
    await call.answer(f"Данные для патча {version}", show_alert=True)


@dp.callback_query(RoleCb.filter())
async def on_role(call: CallbackQuery, callback_data: RoleCb) -> None:
    role_title = html.escape(callback_data.role)
    await show_text(call, f"<b>{role_title}</b> — выбери агента:", agents_kb(callback_data.role))
    await call.answer()


@dp.callback_query(AgentCb.filter())
async def on_agent(call: CallbackQuery, callback_data: AgentCb) -> None:
    agent = get_agent(callback_data.uuid, DB_PATH)
    if agent is None:
        await call.answer("Агент не найден", show_alert=True)
        return

    if callback_data.view == "card":
        await show_card(call, agent)
    elif callback_data.view == "abilities":
        stats = load_ability_stats(agent)
        await show_text(call, abilities_text(agent), abilities_kb(agent, stats))
    elif callback_data.view == "stats":
        doc = load_agent_doc(agent)
        if not doc.get("abilities"):
            await call.answer("Нет данных для статистики", show_alert=True)
            return
        png = await asyncio.to_thread(render_agent_stats, agent["name"], doc, ALL_STATS)
        await show_photo(
            call,
            png,
            f"{agent['uuid']}_stats.png",
            f"<b>📊 Статистика {html.escape(agent['name'])}</b>",
            agent_kb(agent, "stats"),
        )
    elif callback_data.view == "lore":
        await show_lore(call, agent)
    await call.answer()


@dp.callback_query(AbilityCb.filter())
async def on_ability(call: CallbackQuery, callback_data: AbilityCb) -> None:
    agent = get_agent(callback_data.uuid, DB_PATH)
    if agent is None:
        await call.answer("Агент не найден", show_alert=True)
        return

    stats = load_ability_stats(agent)
    if not 0 <= callback_data.idx < len(stats):
        await call.answer("Данных о способности нет", show_alert=True)
        return

    ab = stats[callback_data.idx]
    kb = ability_kb(agent, stats, callback_data.idx)
    text = ability_text(ab)
    png = await asyncio.to_thread(render_ability_stats, agent["name"], ab)
    if png:
        await show_photo(call, png, f"{agent['uuid']}_{callback_data.idx}.png", text, kb)
    else:
        await show_text(call, text, kb)
    await call.answer()


@dp.message()
async def fallback(message: Message) -> None:
    await message.answer("Пользуйся кнопками 👇", reply_markup=main_menu_kb())


async def main() -> None:
    global ALL_STATS

    try:
        await asyncio.to_thread(sync_agents, DB_PATH)
    except Exception as e:
        logging.warning("Не удалось обновить данные: %s", e)
        if not get_db_version(DB_PATH):
            raise RuntimeError("База пустая, а valorant-api недоступен — бот не сможет работать") from e

    LORE_DIR.mkdir(exist_ok=True)
    ABILITIES_DIR.mkdir(exist_ok=True)
    ALL_STATS = load_all_stats(ABILITIES_DIR)
    log_missing_lore()

    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())