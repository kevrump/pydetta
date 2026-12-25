"""
How to add a database to pydetta: a complete executor for DuckDB.

    pip install duckdb
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor

import duckdb

from pydetta.db import register_database
from pydetta.db.executors import PooledExecutor


class DuckDBExecutor(PooledExecutor):
    def __init__(self, url: str):
        super().__init__()
        self.path = url.removeprefix("duckdb:///") or ":memory:"
        self.thread = ThreadPoolExecutor(max_workers=1)  # DuckDB blocks, so it gets its own thread

    async def _in_thread(self, function, *args):
        return await asyncio.get_running_loop().run_in_executor(self.thread, function, *args)

    async def open_pool(self):
        pool = asyncio.Queue()  # A pool with a single connection
        pool.put_nowait(await self._in_thread(duckdb.connect, self.path))
        return pool

    async def close_pool(self, pool):
        await self._in_thread((await pool.get()).close)

    async def acquire(self, pool):
        return await pool.get()

    async def release(self, pool, conn):
        pool.put_nowait(conn)

    async def run(self, conn, sql, values):
        def execute():
            result = conn.execute(sql, list(values))
            if result.description is None:
                return []
            names = [column[0] for column in result.description]
            return [dict(zip(names, row)) for row in result.fetchall()]

        return await self._in_thread(execute)


register_database("duckdb", DuckDBExecutor)
