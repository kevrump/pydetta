from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from pydetta.db.executors.pooled import PooledExecutor

try:
    import asyncpg
except ImportError:
    raise ImportError(
        "PostgresExecutor requires the 'asyncpg' package. "
        "Install with `pip install pydetta[postgres]`."
    ) from None


class PostgresExecutor(PooledExecutor):
    """
    Executor for Postgres and services built on it, such as Supabase.

    `transaction_pooler` must be True behind a pooler that gives each transaction a
    different connection, such as PgBouncer or Supabase on port 6543. It is set
    automatically for Supabase, and by `?pgbouncer=true` in the URL. Other keyword
    arguments go to `asyncpg.create_pool`, for example `max_size=5`.
    """

    numbered_placeholders = True

    def __init__(self, dsn: str, *, transaction_pooler: bool | None = None, **pool_options: Any):
        super().__init__()
        self.dsn, detected, defaults = _read_dsn(dsn)
        self.transaction_pooler = detected if transaction_pooler is None else transaction_pooler
        if self.transaction_pooler:
            # Such a pooler doesn't keep prepared statements between transactions
            defaults["statement_cache_size"] = 0
        self.pool_options = {**defaults, **pool_options}

    @staticmethod
    def placeholder(number: int) -> str:
        return f"${number}"

    async def open_pool(self) -> asyncpg.Pool:
        return await asyncpg.create_pool(self.dsn, **self.pool_options)

    async def close_pool(self, pool: asyncpg.Pool) -> None:
        await pool.close()

    async def acquire(self, pool: asyncpg.Pool) -> asyncpg.Connection:
        return await pool.acquire()

    async def release(self, pool: asyncpg.Pool, conn: asyncpg.Connection) -> None:
        await pool.release(conn)

    async def run(self, conn, sql, values):
        return await conn.fetch(sql, *values)

    async def run_many(self, conn, sql, rows, returning):
        return await conn.fetchmany(sql, rows)

    async def command(self, conn, sql):
        await conn.execute(sql)

    def _no_keys(self, return_type):
        raise RuntimeError("Expected statement to return values but got none")

    def _guess_key_column(self, row, target_type):
        raise RuntimeError(f"Could not infer generated key column for return type {target_type}")


def _read_dsn(dsn: str) -> tuple[str, bool, dict[str, Any]]:
    """Return the DSN for asyncpg, whether it leads to a transaction pooler, and pool options."""
    try:
        parts = urlsplit(dsn)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return dsn, False, {}  # Such as a list of hosts. asyncpg reads it itself.

    query = parse_qsl(parts.query, keep_blank_values=True)
    options = dict(query)
    pooler = options.get("pgbouncer", "").lower() == "true"
    if "pgbouncer" in options:
        dsn = parts._replace(query=urlencode([(k, v) for k, v in query if k != "pgbouncer"])).geturl()

    defaults: dict[str, Any] = {}
    if host.endswith((".supabase.com", ".supabase.co")):
        pooler = pooler or port == 6543
        if "sslmode" not in options:
            defaults["ssl"] = "require"
    return dsn, pooler, defaults
