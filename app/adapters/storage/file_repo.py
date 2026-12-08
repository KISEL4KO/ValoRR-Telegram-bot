import json
import logging
from pathlib import Path

from app.domain.models import AgentStatsDoc


class JsonStatsRepository:
    """Хранилище статистики агентов поверх JSON-файлов в папке statistics/."""

    def __init__(self, stats_dir: Path) -> None:
        self._stats_dir = stats_dir
        self._cache: dict[str, AgentStatsDoc] = {}

    def reload(self) -> None:
        self._stats_dir.mkdir(exist_ok=True)
        loaded: dict[str, AgentStatsDoc] = {}
        for path in self._stats_dir.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict) and "abilities" in raw:
                    loaded[path.stem] = AgentStatsDoc(
                        agent=raw.get("agent", path.stem),
                        role=raw.get("role"),
                        release_patch=raw.get("release_patch"),
                        full_buy_cost=raw.get("full_buy_cost"),
                        radar=raw.get("radar", {}),
                        abilities=raw.get("abilities", []),
                    )
                elif isinstance(raw, list):
                    loaded[path.stem] = AgentStatsDoc(agent=path.stem, abilities=raw)
            except (OSError, json.JSONDecodeError) as e:
                logging.warning("Не удалось прочитать %s: %s", path.name, e)
        self._cache = loaded

    def get_by_slug(self, slug: str) -> AgentStatsDoc | None:
        return self._cache.get(slug)

    def get_all(self) -> dict[str, AgentStatsDoc]:
        return self._cache


class FileLoreRepository:
    """Хранилище текстов лора (.txt) и видео-презентаций (.mp4) в папке lore/."""

    def __init__(self, lore_dir: Path) -> None:
        self._lore_dir = lore_dir
        self._lore_dir.mkdir(exist_ok=True)

    def _txt_path(self, slug: str) -> Path:
        return self._lore_dir / f"{slug}.txt"

    def exists(self, slug: str) -> bool:
        return self._txt_path(slug).exists()

    def get_markdown(self, slug: str) -> str | None:
        path = self._txt_path(slug)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8-sig").strip()

    def get_video_path(self, slug: str) -> Path | None:
        video = self._lore_dir / f"{slug}_present_video.mp4"
        return video if video.exists() else None