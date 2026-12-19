from typing import Any

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.adapters.telegram.callbacks import AbilityCb, AgentCb, MenuCb, RoleCb
from app.domain.models import Agent
from app.domain.rules import ordered_stat_abilities


def main_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🎯 Агенты по ролям", callback_data=MenuCb(action="roles"))
    kb.button(text="🛠 Версия патча", callback_data=MenuCb(action="version"))
    kb.adjust(1)
    return kb.as_markup()


def roles_kb(roles: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for role in roles:
        kb.button(text=role, callback_data=RoleCb(role=role))
    kb.button(text="◀ Назад", callback_data=MenuCb(action="main"))
    kb.adjust(2)
    return kb.as_markup()


def agents_kb(agents: list[Agent]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for agent in agents:
        kb.button(text=agent.name, callback_data=AgentCb(uuid=agent.uuid, view="card"))
    kb.button(text="◀ К ролям", callback_data=MenuCb(action="roles"))
    kb.adjust(3)
    return kb.as_markup()


def ability_short_label(ab: dict[str, Any]) -> str:
    raw_key = ab.get("keybind")
    if raw_key:
        key = str(raw_key).strip()
        if key.lower() == "passive":
            return "P"
        return key
    if str(ab.get("type") or "").lower() == "passive":
        return "P"
    return "★"


def _add_ability_row(
    kb: InlineKeyboardBuilder,
    agent: Agent,
    stats: list[dict[str, Any]],
    current: int | None = None,
) -> int:
    ordered = list(ordered_stat_abilities(stats))
    for i, ab in ordered:
        label = ability_short_label(ab)
        text = f"• {label} •" if i == current else label
        kb.button(text=text, callback_data=AbilityCb(uuid=agent.uuid, idx=i))
    return len(ordered)


def agent_kb(
    agent: Agent,
    current: str,
    stat_abilities: list[dict[str, Any]] | None = None,
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if current == "card":
        row_sizes: list[int] = []
        if stat_abilities:
            count = _add_ability_row(kb, agent, stat_abilities)
            if count:
                row_sizes.append(count)
        bottom = 0
        kb.button(text="📜 Лор", callback_data=AgentCb(uuid=agent.uuid, view="lore"))
        bottom += 1
        kb.button(text="📊 Статистика", callback_data=AgentCb(uuid=agent.uuid, view="stats"))
        bottom += 1
        if agent.role:
            kb.button(text="◀", callback_data=RoleCb(role=agent.role))
            bottom += 1
        row_sizes.append(bottom)
        kb.adjust(*row_sizes)
        return kb.as_markup()

    kb.button(text="👤 Карточка", callback_data=AgentCb(uuid=agent.uuid, view="card"))
    if current != "lore":
        kb.button(text="📜 Лор", callback_data=AgentCb(uuid=agent.uuid, view="lore"))
    if current != "stats":
        kb.button(text="📊 Статистика", callback_data=AgentCb(uuid=agent.uuid, view="stats"))
    if agent.role:
        kb.button(text="◀ К агентам", callback_data=RoleCb(role=agent.role))
    kb.adjust(2)
    return kb.as_markup()


def ability_kb(agent: Agent, stats: list[dict[str, Any]], current: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    count = _add_ability_row(kb, agent, stats, current=current)
    kb.button(text="◀ К агенту", callback_data=AgentCb(uuid=agent.uuid, view="card"))
    if count:
        kb.adjust(count, 1)
    else:
        kb.adjust(1)
    return kb.as_markup()