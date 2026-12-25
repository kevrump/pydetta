import os
import sqlite3
import tempfile

import pytest
import pytest_asyncio
from pydetta.db.executors import PostgresExecutor, SQLiteExecutor


@pytest_asyncio.fixture(scope="function")
async def postgres_executor(postgresql):
    dsn = (
        f"postgresql://{postgresql.info.user}:{postgresql.info.password}"
        f"@{postgresql.info.host}:{postgresql.info.port}/{postgresql.info.dbname}"
    )

    executor = PostgresExecutor(dsn)
    await executor.execute_update("""
                                  CREATE TABLE IF NOT EXISTS users
                                  (
                                      id
                                      SERIAL
                                      PRIMARY
                                      KEY,
                                      name
                                      TEXT
                                      NOT
                                      NULL
                                  )
                                  """)

    yield executor
    await executor.disconnect()


@pytest_asyncio.fixture(scope="function")
async def sqlite_file_executor():
    fd, path = tempfile.mkstemp(suffix=".db")

    os.close(fd)

    executor = SQLiteExecutor(path)

    await executor.execute_update("""
                                  CREATE TABLE IF NOT EXISTS users
                                  (
                                      id
                                      INTEGER
                                      PRIMARY
                                      KEY
                                      AUTOINCREMENT,
                                      name
                                      TEXT
                                      NOT
                                      NULL
                                  )
                                  """)

    yield executor

    await executor.disconnect()

    if os.path.exists(path):
        os.remove(path)


@pytest_asyncio.fixture(scope="function")
async def sqlite_memory_executor():
    executor = SQLiteExecutor(":memory:")
    await executor.execute_update("""
                                  CREATE TABLE IF NOT EXISTS users
                                  (
                                      id
                                      INTEGER
                                      PRIMARY
                                      KEY
                                      AUTOINCREMENT,
                                      name
                                      TEXT
                                      NOT
                                      NULL
                                  )
                                  """)

    yield executor
    await executor.disconnect()

@pytest.fixture(params=["postgres", "sqlite_file", "sqlite_memory"])
def executor(request):
    """
    SYNC ROUTER: This is the key.
    Do NOT make this fixture async. Do NOT use await.
    Pytest will resolve the underlying async fixtures correctly.
    """
    return request.getfixturevalue(f"{request.param}_executor")
