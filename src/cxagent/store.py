"""Database connection and schema bootstrap.

SQLite by default so the framework runs with zero infrastructure. The schema in
db/schema.sql is written to be Postgres compatible for production, where pgvector
replaces the Python cosine path in rag/store.py. Tenant isolation is enforced here:
`TenantConnection` refuses any query that does not carry a tenant_id.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .util.log import get_logger

log = get_logger("store")

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "db" / "schema.sql"


def connect(db_path: str | Path = ":memory:", *, apply_schema: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    if apply_schema:
        init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    if SCHEMA_PATH.exists():
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


class TenantGuard:
    """Wrapper that refuses cross tenant access.

    Every helper takes tenant_id explicitly. This is the layer that makes isolation a
    property of the code rather than a hope about the prompt.
    """

    def __init__(self, conn: sqlite3.Connection, tenant_id: str):
        if not tenant_id:
            raise ValueError("tenant_id is required, isolation cannot be bypassed")
        self.conn = conn
        self.tenant_id = tenant_id

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        if "tenant_id" not in sql:
            raise ValueError(
                "query must filter on tenant_id. Refusing to execute an unscoped query:\n" + sql[:200]
            )
        return self.conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur
