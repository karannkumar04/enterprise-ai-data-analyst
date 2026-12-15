"""Thin database layer. Every value goes through a bound parameter (%s); SQL is never built from input."""
import json
import math
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from .config import settings


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")


def jsonable(value):
    """Convert numpy/pandas values to plain JSON types. NaN and infinity become null."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating, Decimal)):
        number = float(value)
        return number if math.isfinite(number) else None
    if value is pd.NaT:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def dumps(value) -> str:
    return json.dumps(jsonable(value), ensure_ascii=False, allow_nan=False)


def _decode(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if key.endswith("_json"):
            out[key[:-5]] = json.loads(value) if isinstance(value, (str, bytes)) else value
        elif key.endswith("_at") and value is not None:
            text = value.strftime("%Y-%m-%dT%H:%M:%S") if isinstance(value, datetime) else str(value)[:19].replace(" ", "T")
            out[key] = text + "Z"
        elif isinstance(value, Decimal):
            out[key] = int(value) if value == value.to_integral_value() else float(value)
        else:
            out[key] = value
    return out


class Tx:
    def __init__(self, conn, sqlite: bool):
        self.conn, self.sqlite = conn, sqlite

    def execute(self, sql: str, params: tuple = ()) -> int:
        cur = self.conn.cursor()
        try:
            cur.execute(sql.replace("%s", "?") if self.sqlite else sql, params)
            return cur.rowcount
        finally:
            cur.close()

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.conn.cursor()
        try:
            cur.execute(sql.replace("%s", "?") if self.sqlite else sql, params)
            return [_decode(dict(r)) for r in cur.fetchall()]
        finally:
            cur.close()

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def insert(self, table: str, **values) -> None:
        """Table and column names come from code only, never from a request."""
        names = [*values]
        if not all(n.isidentifier() for n in (table, *names)):
            raise ValueError("invalid identifier")
        marks = ", ".join(["%s"] * len(names))
        params = tuple(dumps(v) if n.endswith("_json") else v for n, v in values.items())
        self.execute(f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})", params)


def mysql_connect(database: str | None):
    import pymysql

    return pymysql.connect(
        host=settings.mysql_host, port=settings.mysql_port, user=settings.mysql_user,
        password=settings.mysql_password, database=database, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor, autocommit=False, connect_timeout=5,
    )


@contextmanager
def tx():
    """One connection and one transaction: commits on success, rolls back on any error."""
    sqlite = settings.db_engine == "sqlite"
    if sqlite:
        Path(settings.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(settings.sqlite_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    else:
        conn = mysql_connect(settings.mysql_database)
    try:
        yield Tx(conn, sqlite)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def log_activity(t: Tx, kind: str, message: str, dataset_id: str | None = None, details: dict | None = None) -> None:
    t.insert("activity_log", id=new_id(), dataset_id=dataset_id, kind=kind, message=message[:500],
             details_json=details or {}, created_at=now())
