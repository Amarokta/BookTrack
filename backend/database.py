"""Подключение к SQLite и начальная инициализация базы данных."""

import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

from backend.seed_data import CATALOG

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS books (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    author      TEXT NOT NULL,
    genre       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    rating      INTEGER CHECK (rating BETWEEN 1 AND 5),
    review      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_books_user ON books(user_id);

CREATE TABLE IF NOT EXISTS catalog (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    author      TEXT NOT NULL,
    genre       TEXT NOT NULL,
    description TEXT NOT NULL
);
"""


def get_db_path() -> str:
    """Путь к файлу базы данных (берётся из переменной окружения BOOKTRACK_DB)."""
    return os.getenv("BOOKTRACK_DB", str(BASE_DIR / "booktrack.db"))


def get_session_days() -> int:
    """Срок жизни сессии в днях (переменная окружения SESSION_DAYS)."""
    try:
        return max(1, int(os.getenv("SESSION_DAYS", "7")))
    except ValueError:
        return 7


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Создаёт таблицы и заполняет каталог рекомендаций, если он пуст."""
    path = Path(get_db_path())
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM catalog").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO catalog (title, author, genre, description) VALUES (?, ?, ?, ?)",
                CATALOG,
            )
        conn.commit()
    finally:
        conn.close()


def get_db():
    """Зависимость FastAPI: отдельное подключение на каждый запрос."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
