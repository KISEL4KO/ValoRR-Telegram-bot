from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Agent:
    uuid: str
    name: str
    role: str | None
    description: str
    portrait_url: str | None
    game_version: str | None = None


@dataclass(frozen=True)
class Ability:
    slot: str
    name: str
    description: str


@dataclass(frozen=True)
class AgentStatsDoc:
    agent: str
    role: str | None = None
    release_patch: str | None = None
    full_buy_cost: int | None = None
    radar: dict[str, int] = field(default_factory=dict)
    abilities: list[dict[str, Any]] = field(default_factory=list)