import logging
import re

from app.domain.models import Ability, Agent
from app.use_cases.ports import AgentRepositoryPort, ValorantApiPort


def normalize_game_text(text: str | None) -> str:
    """Превращает игровые теги <whitebold>...</> в нейтральный Markdown **...**."""
    if not text:
        return ""
    cleaned = re.sub(r"<\w+>(.*?)</>", r"**\1**", text, flags=re.DOTALL)
    cleaned = cleaned.replace("\xa0", " ").replace("\r\n", "\n")
    return cleaned.strip()


def sync_agents(
    api: ValorantApiPort,
    repo: AgentRepositoryPort,
    force: bool = False,
) -> bool:
    """Обновляет справочник агентов при выходе нового патча или пустой БД."""
    repo.init()

    version = api.fetch_version()
    if not force and repo.get_version() == version:
        logging.info("Данные актуальны (версия %s)", version)
        return False

    raw_agents = api.fetch_agents()
    for raw in raw_agents:
        agent = Agent(
            uuid=raw["uuid"],
            name=raw["displayName"],
            role=raw["role"]["displayName"] if raw.get("role") else None,
            description=normalize_game_text(raw.get("description")),
            portrait_url=raw.get("fullPortrait"),
            game_version=version,
        )
        abilities = [
            Ability(
                slot=ab["slot"],
                name=ab["displayName"],
                description=normalize_game_text(ab.get("description")),
            )
            for ab in raw.get("abilities", [])
        ]
        repo.save_agent(agent, abilities)

    logging.info("Загружено агентов: %d (версия %s)", len(raw_agents), version)
    return True