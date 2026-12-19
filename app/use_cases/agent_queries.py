import json
from pathlib import Path
from typing import Any

from app.domain.models import Ability, Agent
from app.domain.rules import (
    agent_file_stem,
    calculate_average_buy_cost,
    calculate_buy_cost,
    format_patch_short,
    ordered_stat_abilities,
    sort_abilities,
)
from app.use_cases.ports import (
    AgentRepositoryPort,
    ChartRendererPort,
    LoreRepositoryPort,
    StatsRepositoryPort,
)


def _slot_key(ab: dict[str, Any]) -> str:
    raw_key = ab.get("keybind")
    if raw_key:
        key = str(raw_key).strip()
        if key.lower() == "passive":
            return "P"
        return key
    if str(ab.get("type") or "").lower() == "passive":
        return "P"
    return "★"


class AgentUseCases:
    """Сценарии работы с карточками, способностями, лором и статистикой агентов."""

    def __init__(
        self,
        agents: AgentRepositoryPort,
        stats: StatsRepositoryPort,
        lore: LoreRepositoryPort,
        charts: ChartRendererPort,
        config_path: Path | None = None,
    ) -> None:
        self._agents = agents
        self._stats = stats
        self._lore = lore
        self._charts = charts
        self._config_path = config_path or Path("config.json")

    def get_service_version(self) -> str:
        try:
            data = json.loads(self._config_path.read_text(encoding="utf-8"))
            return str(data.get("service_version") or "").strip()
        except (OSError, ValueError):
            return ""

    def get_patch_label(self) -> str:
        return format_patch_short(self._agents.get_version())

    def get_roles(self) -> list[str]:
        return self._agents.get_roles()

    def get_agents_by_role(self, role: str) -> list[Agent]:
        return self._agents.get_agents_by_role(role)

    def get_agent(self, uuid: str) -> Agent | None:
        return self._agents.get_agent(uuid)

    def get_abilities_view(self, uuid: str) -> tuple[Agent, list[Ability], list[dict[str, Any]]] | None:
        agent = self._agents.get_agent(uuid)
        if agent is None:
            return None
        abilities = sort_abilities(self._agents.get_abilities(uuid))
        doc = self._stats.get_by_slug(agent_file_stem(agent.name))
        stat_abilities = doc.abilities if doc else []
        return agent, abilities, stat_abilities

    def build_agent_radar(self, uuid: str) -> tuple[Agent, bytes] | None:
        agent = self._agents.get_agent(uuid)
        if agent is None:
            return None
        doc = self._stats.get_by_slug(agent_file_stem(agent.name))
        if doc is None or not doc.abilities:
            return None

        buy_cost = calculate_buy_cost(doc)
        avg_cost = calculate_average_buy_cost(self._stats.get_all().values())
        png = self._charts.render_agent_radar(
            agent.name,
            doc,
            buy_cost,
            avg_cost,
            game_version=self.get_service_version() or None,
        )
        return agent, png

    def get_ability_detail(
        self,
        uuid: str,
        idx: int,
    ) -> tuple[Agent, dict[str, Any], list[dict[str, Any]], bytes | None] | None:
        agent = self._agents.get_agent(uuid)
        if agent is None:
            return None
        doc = self._stats.get_by_slug(agent_file_stem(agent.name))
        abilities = doc.abilities if doc else []
        if not 0 <= idx < len(abilities):
            return None

        ability = abilities[idx]
        game_version = self.get_service_version()
        slot_keys = [_slot_key(ab) for _, ab in ordered_stat_abilities(abilities)]
        png = self._charts.render_ability_detail_card(
            agent_name=agent.name,
            agent_role=agent.role or "",
            game_version=game_version,
            ability=ability,
            slot_keys=slot_keys,
        )
        return agent, ability, abilities, png

    def get_lore_view(self, uuid: str) -> tuple[Agent, str | None, Path | None] | None:
        agent = self._agents.get_agent(uuid)
        if agent is None:
            return None
        slug = agent_file_stem(agent.name)
        return agent, self._lore.get_markdown(slug), self._lore.get_video_path(slug)

    def find_agents_without_lore(self) -> list[str]:
        return [
            name
            for name in self._agents.get_all_agent_names()
            if not self._lore.exists(agent_file_stem(name))
        ]