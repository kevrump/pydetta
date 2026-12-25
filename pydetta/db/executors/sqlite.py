import os

from pydetta.db.executors.pooled import PooledExecutor

try:
    import aiosqlite
except ImportError:
    raise ImportError(
        "SQLiteExecutor requires the 'aiosqlite' package. "
        "Install with `pip install pydetta[sqlite]`."
    ) from None

from pydetta.db.sqlite import SQLitePool


class SQLiteExecutor(PooledExecutor):
    """Executor for SQLite 3.35 or newer, using aiosqlite."""

    single_transaction = True
    begin_statement = "BEGIN IMMEDIATE"

    def __init__(self, db_path: str = ":memory:"):
        super().__init__()
        self.db_path = db_path

    async def open_pool(self) -> SQLitePool:
        pool = SQLitePool(db_path=self.db_path)
        # Connect once now, so a wrong path fails at startup and a new file exists
        async with pool.acquire():
            pass
        return pool

    async def close_pool(self, pool: SQLitePool) -> None:
        await pool.close()

    async def acquire(self, pool: SQLitePool) -> aiosqlite.Connection:
        return await pool.acquire()

    async def release(self, pool: SQLitePool, conn: aiosqlite.Connection) -> None:
        await pool.release(conn)

    async def run(self, conn, sql, values):
        # One trip to the connection's thread instead of three (execute, fetch, close)
        return await conn.execute_fetchall(sql, values)

    async def run_many(self, conn, sql, rows, returning):
        if returning:
            return await super().run_many(conn, sql, rows, returning)
        await conn.executemany(sql, rows)
        return []

    async def connect(self) -> None:
        """
        No-op for the executor as the connection is managed externally.
        Used for interface compatibility.
        """

    async def health_check(self) -> None:
        is_file = self.db_path not in ("", ":memory:") and not self.db_path.startswith("file:")
        if is_file and not os.path.exists(self.db_path):
            # Open connections keep working on a deleted file, but the data is lost
            raise FileNotFoundError(self.db_path)
        # Unlike SELECT 1, this reads the database file
        await self.execute_query("SELECT count(*) FROM sqlite_master")
