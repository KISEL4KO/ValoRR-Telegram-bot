import re
from collections.abc import Iterable
from typing import Any

from app.domain.models import Ability, AgentStatsDoc

SLOT_ORDER: dict[str, int] = {
    "Ability1": 1,
    "Ability2": 2,
    "Grenade": 3,
    "Ultimate": 4,
    "Passive": 5,
}

KEY_ORDER: dict[str, int] = {"Q": 1, "E": 2, "C": 3, "X": 4}

RU_TO_FILE: dict[str, str] = {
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


def agent_file_stem(name: str) -> str:
    """Преобразует имя агента в slug файла: 'KAY/O' -> 'kayo', 'Джетт' -> 'jett'."""
    key = re.sub(r"\W", "", name.lower())
    return RU_TO_FILE.get(key, key)


def format_patch_short(version: str | None) -> str:
    """Сокращает полную версию сборки '13.10.00.5893614' до '13.10'."""
    if not version:
        return "неизвестна"
    return ".".join(version.split(".")[:2])


def sort_abilities(abilities: list[Ability]) -> list[Ability]:
    """Сортирует способности из БД по стандартному порядку слотов."""
    return sorted(abilities, key=lambda a: SLOT_ORDER.get(a.slot, 99))


def ordered_stat_abilities(stats: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    """Сортирует способности из статистики (Q, E, C, X, пассивка), сохраняя исходный индекс."""
    def key(item: tuple[int, dict[str, Any]]) -> int:
        ab = item[1]
        if ab.get("type") == "passive":
            return 5
        return KEY_ORDER.get(str(ab.get("keybind", "")).upper(), 99)

    return sorted(enumerate(stats), key=key)


def ability_full_cost(ab: dict[str, Any]) -> int:
    """Считает стоимость полной закупки зарядов одной способности."""
    cost = ab.get("cost") or 0
    uses = ab.get("uses") or 1
    if ab.get("type") == "signature" and cost > 0 and uses > 1:
        return int(cost * (uses - 1))
    return int(cost * uses)


def calculate_buy_cost(doc: AgentStatsDoc) -> int:
    """Считает общую стоимость полного закупа способностей агента."""
    if doc.full_buy_cost is not None:
        return int(doc.full_buy_cost)
    return sum(
        ability_full_cost(ab)
        for ab in doc.abilities
        if ab.get("type") in ("basic", "signature")
    )


def calculate_average_buy_cost(all_docs: Iterable[AgentStatsDoc]) -> float | None:
    """Считает средний полный закуп по всем доступным агентам."""
    totals = [calculate_buy_cost(doc) for doc in all_docs]
    if not totals:
        return None
    return sum(totals) / len(totals)