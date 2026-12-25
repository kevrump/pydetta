import asyncio

import aiosqlite


class PoolAcquireContext:
    def __init__(self, pool):
        self.pool = pool
        self.conn = None

    def __await__(self):
        return self.pool._acquire_raw().__await__()

    async def __aenter__(self):
        self.conn = await self.pool._acquire_raw()
        return self.conn

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            await self.pool.release(self.conn)


class SQLitePool:
    def __init__(self, db_path: str, max_size: int = 5, timeout: float = 30.0):
        self.db_path = db_path
        # Every connection to :memory: gets its own empty database, so share a single one
        self.max_size = 1 if db_path == ":memory:" else max_size
        self.timeout = timeout

        self._queue = asyncio.Queue(maxsize=self.max_size)
        self._all_conns = set()
        self._pool_lock = asyncio.Lock()  # Protects pool internal state
        self._closed = False

    def acquire(self) -> PoolAcquireContext:
        return PoolAcquireContext(self)

    async def _acquire_raw(self) -> aiosqlite.Connection:
        if self._closed:
            raise RuntimeError("Pool is closed")

        # 1. Try to get an existing idle connection
        while not self._queue.empty():
            try:
                conn = self._queue.get_nowait()
                if await self._is_healthy(conn):
                    return conn
            except asyncio.QueueEmpty:
                break

        # 2. Create new if under limit
        async with self._pool_lock:
            if not self._queue.empty():
                return await self._queue.get()

            if len(self._all_conns) < self.max_size:
                conn = await self._create_conn()
                self._all_conns.add(conn)
                return conn

        # 3. Wait for one to be released
        return await self._queue.get()

    async def _create_conn(self) -> aiosqlite.Connection:
        conn = await aiosqlite.connect(
            self.db_path,
            uri=self.db_path.startswith("file:"),
            timeout=self.timeout,
            isolation_level=None  # Critical for manual transaction control
        )
        conn.row_factory = aiosqlite.Row

        # Performance tuning
        await conn.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        if self.db_path != ":memory:":
            await conn.execute("PRAGMA journal_mode=WAL")
            await conn.execute("PRAGMA synchronous=NORMAL")

        return conn

    async def safe_begin(self, conn: aiosqlite.Connection):
        """
        The 'Secret Sauce': Use this instead of conn.execute('BEGIN').
        It uses a Python lock to ensure two connections don't try
        to grab the SQLite write-lock at the exact same time.
        """
        await conn.execute("BEGIN IMMEDIATE")

    async def release(self, conn: aiosqlite.Connection):
        if self._closed:
            await conn.close()
            return

        try:
            # Ensure no hanging transactions
            if conn.in_transaction:
                await conn.rollback()
        except:
            pass

        self._queue.put_nowait(conn)

    async def _is_healthy(self, conn: aiosqlite.Connection) -> bool:
        try:
            # Raises if the connection was closed, without a trip to its thread
            conn.in_transaction
            return True
        except:
            async with self._pool_lock:
                self._all_conns.discard(conn)
            return False

    async def close(self):
        async with self._pool_lock:
            if self._closed:
                return
            self._closed = True

            conns = list(self._all_conns)
            self._all_conns.clear()

            for conn in conns:
                await conn.close()

            await asyncio.sleep(0)