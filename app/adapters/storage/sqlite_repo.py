import logging
import sqlite3
from pathlib import Path

from app.domain.models import Ability, Agent

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    uuid         TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    role         TEXT,
    description  TEXT,
    portrait_url TEXT,
    game_version TEXT
);

CREATE TABLE IF NOT EXISTS abilities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_uuid  TEXT NOT NULL REFERENCES agents(uuid) ON DELETE CASCADE,
    slot        TEXT,
    name        TEXT NOT NULL,
    description TEXT
);
"""


class SqliteAgentRepository:
    """Реализация AgentRepositoryPort поверх локальной базы SQLite."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _row_to_agent(row: sqlite3.Row) -> Agent:
        return Agent(
            uuid=row["uuid"],
            name=row["name"],
            role=row["role"],
            description=row["description"] or "",
            portrait_url=row["portrait_url"],
            game_version=row["game_version"],
        )

    def init(self) -> None:
        if self._db_path.exists() and self._db_path.stat().st_size > 0:
            logging.info("БД уже существует, инициализация не требуется")
            return

        logging.info("БД не найдена или пустая — создаю новую")
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def get_version(self) -> str | None:
        if not self._db_path.exists():
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT MAX(game_version) AS ver FROM agents").fetchone()
            return row["ver"] if row else None

    def save_agent(self, agent: Agent, abilities: list[Ability]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agents (uuid, name, role, description, portrait_url, game_version)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(uuid) DO UPDATE SET
                    name = excluded.name,
                    role = excluded.role,
                    description = excluded.description,
                    portrait_url = excluded.portrait_url,
                    game_version = excluded.game_version
                """,
                (
                    agent.uuid,
                    agent.name,
                    agent.role,
                    agent.description,
                    agent.portrait_url,
                    agent.game_version,
                ),
            )
            conn.execute("DELETE FROM abilities WHERE agent_uuid = ?", (agent.uuid,))
            conn.executemany(
                "INSERT INTO abilities (agent_uuid, slot, name, description) VALUES (?, ?, ?, ?)",
                [(agent.uuid, ab.slot, ab.name, ab.description) for ab in abilities],
            )

    def get_agent(self, uuid: str) -> Agent | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM agents WHERE uuid = ?", (uuid,)).fetchone()
            return self._row_to_agent(row) if row else None

    def get_abilities(self, agent_uuid: str) -> list[Ability]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT slot, name, description FROM abilities WHERE agent_uuid = ?",
                (agent_uuid,),
            ).fetchall()
            return [
                Ability(
                    slot=r["slot"] or "",
                    name=r["name"],
                    description=r["description"] or "",
                )
                for r in rows
            ]

    def get_roles(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT role FROM agents WHERE role IS NOT NULL ORDER BY role"
            ).fetchall()
            return [r["role"] for r in rows]

    def get_agents_by_role(self, role: str) -> list[Agent]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agents WHERE role = ? ORDER BY name",
                (role,),
            ).fetchall()
            return [self._row_to_agent(r) for r in rows]

    def get_all_agent_names(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name FROM agents ORDER BY name").fetchall()
            return [r["name"] for r in rows]