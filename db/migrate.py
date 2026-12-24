# /// script
# requires-python = ">=3.12"
# dependencies = ["psycopg[binary]>=3.2", "python-dotenv>=1.2"]
# ///
"""Applies db/NNNN_*.sql in order and gives app_user and auth_user their passwords. Safe to run again: uv run db/migrate.py"""

import hashlib
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

DB_DIR = Path(__file__).resolve().parent


def apply_migrations(conn: psycopg.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, checksum text NOT NULL)")
    done = dict(conn.execute("SELECT name, checksum FROM schema_migrations").fetchall())

    for path in sorted(DB_DIR.glob("[0-9]*.sql")):
        text = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(text.encode()).hexdigest()
        if path.name not in done:
            conn.execute(text)
            conn.execute("INSERT INTO schema_migrations VALUES (%s, %s)", (path.name, checksum))
            print("applied", path.name)
        elif done[path.name] != checksum:
            raise SystemExit(f"{path.name} was edited after it was applied. Add a new migration instead.")


def set_password(conn: psycopg.Connection, url: str) -> None:
    login = conninfo_to_dict(url)
    role, password = sql.Identifier(login["user"]), sql.Literal(login["password"])
    conn.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(role, password))


if __name__ == "__main__":
    load_dotenv(DB_DIR.parent / ".env")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        apply_migrations(conn)
        set_password(conn, os.environ["APP_DATABASE_URL"])
        set_password(conn, os.environ["AUTH_DATABASE_URL"])
    print("database is up to date")
