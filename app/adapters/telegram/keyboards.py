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


def agent_kb(agent: Agent, current: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if current != "card":
        kb.button(text="👤 Карточка", callback_data=AgentCb(uuid=agent.uuid, view="card"))
    if current != "abilities":
        kb.button(text="⚡ Способности", callback_data=AgentCb(uuid=agent.uuid, view="abilities"))
    if current != "lore":
        kb.button(text="📜 Лор", callback_data=AgentCb(uuid=agent.uuid, view="lore"))
    if agent.role:
        kb.button(text="◀ К агентам", callback_data=RoleCb(role=agent.role))
    if current != "stats":
        kb.button(text="📊 Статистика", callback_data=AgentCb(uuid=agent.uuid, view="stats"))
    kb.adjust(2)
    return kb.as_markup()


def ability_label(ab: dict[str, Any]) -> str:
    key = ab.get("keybind") or "★"
    return f"{key} · {str(ab.get('name', '?')).title()}"


def abilities_kb(agent: Agent, stats: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    base = agent_kb(agent, "abilities")
    if not stats:
        return base
    kb = InlineKeyboardBuilder()
    for i, ab in ordered_stat_abilities(stats):
        kb.button(text=ability_label(ab), callback_data=AbilityCb(uuid=agent.uuid, idx=i))
    kb.adjust(3)
    return InlineKeyboardMarkup(inline_keyboard=kb.as_markup().inline_keyboard + base.inline_keyboard)


def ability_kb(agent: Agent, stats: list[dict[str, Any]], current: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, ab in ordered_stat_abilities(stats):
        if i != current:
            kb.button(text=ability_label(ab), callback_data=AbilityCb(uuid=agent.uuid, idx=i))
    kb.adjust(3)
    back = InlineKeyboardBuilder()
    back.button(text="◀ К способностям", callback_data=AgentCb(uuid=agent.uuid, view="abilities"))
    return InlineKeyboardMarkup(inline_keyboard=kb.as_markup().inline_keyboard + back.as_markup().inline_keyboard)