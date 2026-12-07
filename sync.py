"""Загрузка агентов из valorant-api в базу."""

import logging
from pathlib import Path

from api import clean_text, fetch_agents, fetch_version
from db_helper import DB_PATH, get_db_version, init_db, replace_abilities, upsert_db


def save_agent(agent: dict, version: str, path: Path) -> None:
    """Сохраняет одного агента и его способности в БД."""
    upsert_db(
        "agents",
        {
            "uuid": agent["uuid"],
            "name": agent["displayName"],
            "role": agent["role"]["displayName"] if agent["role"] else None,
            "description": clean_text(agent["description"]),
            "portrait_url": agent["fullPortrait"],
            "game_version": version,
        },
        "uuid",
        path,
    )

    replace_abilities(
        agent["uuid"],
        [
            {
                "slot": ab["slot"],
                "name": ab["displayName"],
                "description": clean_text(ab["description"]),
            }
            for ab in agent["abilities"]
        ],
        path,
    )


def sync_agents(path: Path = DB_PATH, force: bool = False) -> bool:
    """Обновляет базу при выходе нового патча или пустой БД. Возвращает True при обновлении."""
    init_db(path)

    version = fetch_version()
    updated = force or get_db_version(path) != version
    if updated:
        agents = fetch_agents()
        for agent in agents:
            save_agent(agent, version, path)
        logging.info("Загружено агентов: %d (версия %s)", len(agents), version)
    else:
        logging.info("Данные актуальны (версия %s)", version)

    return updated


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sync_agents(force=True)