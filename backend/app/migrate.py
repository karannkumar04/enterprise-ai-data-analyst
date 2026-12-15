"""Apply pending migrations. Run with: python -m app.migrate"""
import re

from .config import MIGRATIONS_DIR, settings
from .db import mysql_connect, now, tx


def ensure_database() -> None:
    if settings.db_engine == "sqlite":
        return
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", settings.mysql_database):
        raise SystemExit("MYSQL_DATABASE may only contain letters, digits and underscores.")
    import pymysql

    try:
        mysql_connect(settings.mysql_database).close()
        return
    except pymysql.err.OperationalError as exc:
        if exc.args[0] != 1049:  # 1049 = unknown database
            raise
    conn = mysql_connect(None)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE `{settings.mysql_database}` CHARACTER SET utf8mb4")
        conn.commit()
    finally:
        conn.close()


def statements(sql: str) -> list[str]:
    sql = re.sub(r"^\s*--.*$", "", sql, flags=re.M)
    return [s.strip() for s in sql.split(";") if s.strip()]


def run() -> list[str]:
    ensure_database()
    folder = MIGRATIONS_DIR / ("sqlite" if settings.db_engine == "sqlite" else "mysql")
    applied = []
    with tx() as t:
        t.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(100) PRIMARY KEY, applied_at VARCHAR(32) NOT NULL)")
        done = {r["version"] for r in t.all("SELECT version FROM schema_migrations")}
    for path in sorted(folder.glob("*.sql")):
        if path.stem in done:
            continue
        # MySQL commits DDL implicitly, so every statement is written to be safe to re-run.
        with tx() as t:
            for statement in statements(path.read_text(encoding="utf-8")):
                t.execute(statement)
            t.execute("INSERT INTO schema_migrations (version, applied_at) VALUES (%s, %s)", (path.stem, now()))
        applied.append(path.stem)
    return applied


if __name__ == "__main__":
    names = run()
    print("Applied: " + ", ".join(names) if names else "Database is up to date.")
