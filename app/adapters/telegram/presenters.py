import html
import re
from typing import Any

from app.domain.models import Ability, Agent

MAX_MSG = 4000

SLOT_NAMES = {
    "Ability1": "Q",
    "Ability2": "E",
    "Grenade": "C",
    "Ultimate": "X (ульта)",
    "Passive": "Пассивка",
}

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


def _render_inline_html(text: str) -> str:
    """Экранирует HTML-символы и переводит **жирный** в тег <b> для Telegram."""
    escaped = html.escape(text, quote=False)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped, flags=re.DOTALL)


def fmt_num(v: Any) -> str:
    if isinstance(v, (int, float)):
        return f"{v:g}".replace(".", ",")
    return str(v)


def present_card(agent: Agent) -> str:
    name = html.escape(agent.name)
    role = html.escape(agent.role) if agent.role else "без роли"
    desc = _render_inline_html(agent.description)
    return f"<b>{name}</b> — {role}\n\n{desc}"


def present_abilities(agent: Agent, abilities: list[Ability]) -> str:
    parts = [f"<b>Способности {html.escape(agent.name)}</b>"]
    for ab in abilities:
        key = html.escape(SLOT_NAMES.get(ab.slot, ab.slot or "?"))
        ab_name = html.escape(ab.name)
        desc = _render_inline_html(ab.description)
        parts.append(f"<b>[{key}] {ab_name}</b>\n{desc}")
    return "\n\n".join(parts)


def present_ability_detail(ab: dict[str, Any]) -> str:
    key = html.escape(str(ab.get("keybind") or "★"))
    name = html.escape(str(ab.get("name", "?")).title())
    head = f"<b>[{key}] {name}</b>"
    kind = TYPE_NAMES.get(ab.get("type"))
    if kind:
        head += f" — {kind}"
    parts = [head]

    if ab.get("description"):
        parts.append(_render_inline_html(str(ab["description"])))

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


def present_lore_markdown(agent: Agent, raw_md: str | None) -> str | None:
    if raw_md is None:
        return None
    return f"# Лор {agent.name}\n\n{raw_md}"


def present_lore_html(agent: Agent, raw_md: str | None) -> str:
    title = f"<b>Лор {html.escape(agent.name)}</b>"
    if raw_md is None:
        return f"{title}\n\nЛор пока не добавлен."

    lines = []
    for line in raw_md.splitlines():
        if line.startswith("### "):
            lines.append(f"\n<b>{html.escape(line[4:].strip())}</b>")
        else:
            lines.append(html.escape(line))
    text = f"{title}\n\n" + "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)

    if len(text) > MAX_MSG:
        text = text[:MAX_MSG].rsplit("\n", 1)[0] + "\n\n…"
    return text