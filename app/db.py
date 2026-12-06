"""Persistence layer: SQLite locally and in tests, Postgres in production.

If DATABASE_URL is set (e.g. a free Render/Neon Postgres), we use Postgres so
data survives restarts on free hosting. Otherwise we use a SQLite file at
DATABASE_PATH. Queries are written once with '?' placeholders and translated
for Postgres, so the rest of the app doesn't care which backend it runs on.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SEED_USERS = [
    ("alice@example.com", "Alice Khan"),
    ("bob@example.com", "Bob Ahmed"),
    ("carol@example.com", "Carol Rizvi"),
]

_TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id {pk},
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id {pk},
    owner_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    created_at {ts} NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at {ts} NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS shares (
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('viewer', 'editor')),
    created_at {ts} NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (document_id, user_id)
)
"""


def _pg_url() -> str | None:
    url = os.environ.get("DATABASE_URL")
    if url and url.startswith("postgres://"):  # some hosts still hand out the old scheme
        url = "postgresql://" + url[len("postgres://"):]
    return url or None


def db_path() -> str:
    return os.environ.get("DATABASE_PATH", str(Path(__file__).resolve().parent.parent / "data" / "app.db"))


class Conn:
    """Tiny wrapper giving SQLite and Postgres the same execute() interface."""

    def __init__(self) -> None:
        url = _pg_url()
        self.is_pg = url is not None
        if self.is_pg:
            import psycopg
            from psycopg.rows import dict_row
            self.raw = psycopg.connect(url, row_factory=dict_row)
        else:
            path = db_path()
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.raw = sqlite3.connect(path)
            self.raw.row_factory = sqlite3.Row
            self.raw.execute("PRAGMA foreign_keys = ON")

    def execute(self, sql: str, params: tuple = ()):
        if self.is_pg:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, params)

    def commit(self) -> None:
        self.raw.commit()

    def close(self) -> None:
        self.raw.close()


_initialised = False


@contextmanager
def get_conn():
    global _initialised
    if not _initialised:
        _initialised = True
        init_db()
    conn = Conn()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        pk = "SERIAL PRIMARY KEY" if conn.is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        ts = "TIMESTAMP" if conn.is_pg else "TEXT"
        for stmt in _TABLES.format(pk=pk, ts=ts).split(";"):
            if stmt.strip():
                conn.execute(stmt)
        for email, name in SEED_USERS:
            conn.execute("INSERT INTO users (email, name) VALUES (?, ?) ON CONFLICT (email) DO NOTHING", (email, name))
