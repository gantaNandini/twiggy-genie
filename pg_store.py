"""Hosted storage. Only application-owned SQL text uses ? placeholders."""

import os
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

_pool = None


def validate_url(url):
    try:
        parts = urlsplit(url)
        tls = parse_qs(parts.query).get("sslmode", [])
        valid = (
            parts.scheme in {"postgres", "postgresql"}
            and parts.hostname
            and parts.username
            and parts.password
            and parts.path.strip("/")
            and not parts.fragment
            and tls in (["require"], ["verify-ca"], ["verify-full"])
        )
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError(
            "Set DATABASE_URL to the private Neon connection string with sslmode=require."
        )


def pool():
    global _pool
    if _pool is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        url = os.getenv("DATABASE_URL", "")
        validate_url(url)
        _pool = ConnectionPool(
            url,
            min_size=0,
            max_size=4,
            max_idle=60,
            timeout=25,
            check=ConnectionPool.check_connection,
            open=False,
            kwargs={
                "row_factory": dict_row,
                "prepare_threshold": None,
                "connect_timeout": 12,
            },
        )
        _pool.open()
    return _pool


def close():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


class Queries:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, statement, arguments=()):
        # Values are always bound separately by psycopg.
        return self.conn.execute(statement.replace("?", "%s"), arguments)


@contextmanager
def transaction(write):
    with pool().connection() as conn, conn.transaction():
        if write:
            # Match SQLite BEGIN IMMEDIATE even for multi-user group mutations.
            # All lock holders release at transaction end. No model calls run here.
            conn.execute("SET LOCAL lock_timeout = '8s'")
            conn.execute("SELECT pg_advisory_xact_lock(82180952)")
        yield Queries(conn)


def reserve_model_call(owner):
    """Keep Groq usage bounded across separate Vercel instances and cold starts."""
    import time

    now = time.time()
    with transaction(True) as c:
        c.execute("DELETE FROM model_calls WHERE sent <= ?", (now - 86400,))
        recent = c.execute("SELECT owner, sent FROM model_calls").fetchall()
        mine = [row for row in recent if row["owner"] == owner]

        def minute(rows):
            return sum(now - r["sent"] < 60 for r in rows)

        if len(mine) >= 30 or minute(mine) >= 4:
            return "Your AI limit was reached"
        if len(recent) >= 90 or minute(recent) >= 8:
            return "AI limit reached. Try again later"
        c.execute("INSERT INTO model_calls(owner,sent) VALUES(?,?)", (owner, now))
