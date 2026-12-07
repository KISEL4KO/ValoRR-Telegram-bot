import logging
import re
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "valo_bot.db"

_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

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


def _validate_ident(name: str) -> str:
    if not _IDENT_RE.match(name):
        raise ValueError(f"Недопустимый SQL-идентификатор: {name!r}")
    return name


def db_needs_init(path: Path) -> bool:
    """True, если файла БД нет или он пустой."""
    return not path.exists() or path.stat().st_size == 0


def init_db(path: Path = DB_PATH) -> None:
    """Создаёт БД и таблицы, если базы ещё нет."""
    if not db_needs_init(path):
        logging.info("БД уже существует, инициализация не требуется")
        return

    logging.info("БД не найдена или пустая — создаю новую")
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)


def upsert_db(table: str, values: dict, key: str, path: Path = DB_PATH) -> None:
    """Вставляет строку или обновляет её при конфликте по key."""
    safe_table = _validate_ident(table)
    safe_key = _validate_ident(key)
    safe_cols = [_validate_ident(col) for col in values]

    columns = ", ".join(safe_cols)
    placeholders = ", ".join("?" * len(safe_cols))
    sets = ", ".join(f"{col} = excluded.{col}" for col in safe_cols if col != safe_key)

    with sqlite3.connect(path) as conn:
        conn.execute(
            f"INSERT INTO {safe_table} ({columns}) VALUES ({placeholders}) "
            f"ON CONFLICT({safe_key}) DO UPDATE SET {sets}",
            tuple(values.values()),
        )


def get_agent(uuid: str, path: Path = DB_PATH) -> dict | None:
    """Возвращает запись агента по uuid или None."""
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM agents WHERE uuid = ?", (uuid,)).fetchone()
        return dict(row) if row else None


def get_abilities(agent_uuid: str, path: Path = DB_PATH) -> list[dict]:
    """Возвращает все способности агента из БД."""
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM abilities WHERE agent_uuid = ?", (agent_uuid,)
        ).fetchall()
        return [dict(r) for r in rows]


def replace_abilities(agent_uuid: str, abilities: list[dict], path: Path = DB_PATH) -> None:
    """Перезаписывает способности агента при обновлении патча."""
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM abilities WHERE agent_uuid = ?", (agent_uuid,))
        conn.executemany(
            "INSERT INTO abilities (agent_uuid, slot, name, description) VALUES (?, ?, ?, ?)",
            [(agent_uuid, a["slot"], a["name"], a.get("description")) for a in abilities],
        )


def get_roles(path: Path = DB_PATH) -> list[str]:
    """Возвращает отсортированный список уникальных ролей."""
    with sqlite3.connect(path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT role FROM agents WHERE role IS NOT NULL ORDER BY role"
        ).fetchall()
        return [r[0] for r in rows]


def get_agents_by_role(role: str, path: Path = DB_PATH) -> list[dict]:
    """Возвращает список агентов выбранной роли."""
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT uuid, name FROM agents WHERE role = ? ORDER BY name", (role,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_agent_names(path: Path = DB_PATH) -> list[str]:
    """Возвращает имена всех агентов в БД."""
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT name FROM agents ORDER BY name").fetchall()
        return [r[0] for r in rows]


def get_db_version(path: Path = DB_PATH) -> str | None:
    """Возвращает актуальную версию патча в БД или None, если база пустая."""
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT MAX(game_version) FROM agents").fetchone()
        return row[0] if row else None