import asyncio

import pytest
import pytest_asyncio

from pydetta.db.decorators import transactional
from pydetta.db.executors import SQLiteExecutor

INSERT = "INSERT INTO t VALUES (:v)"


@pytest_asyncio.fixture
async def databases(tmp_path):
    executors = [SQLiteExecutor(str(tmp_path / name)) for name in ("1.db", "2.db")]
    for db in executors:
        await db.execute_update("CREATE TABLE t (v TEXT)")
    yield executors
    for db in executors:
        await db.disconnect()


async def values(db):
    return [row["v"] for row in await db.execute_query("SELECT v FROM t")]


@pytest.mark.asyncio
async def test_write_goes_to_the_right_database(databases):
    first, second = databases

    @transactional
    async def write_both(db, other):
        await db.execute_update(INSERT, {"v": "first"})
        await other.execute_update(INSERT, {"v": "second"})

    await write_both(first, second)
    assert await values(first) == ["first"]
    assert await values(second) == ["second"]


@pytest.mark.asyncio
async def test_nested_transactions_on_two_databases_are_independent(databases):
    first, second = databases

    @transactional
    async def inner(db):
        await db.execute_update(INSERT, {"v": "kept"})

    @transactional
    async def outer(db, other):
        await db.execute_update(INSERT, {"v": "undone"})
        await inner(other)
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await outer(first, second)
    assert await values(first) == []
    assert await values(second) == ["kept"]


@pytest.mark.asyncio
async def test_child_task_does_not_use_a_finished_transaction(databases):
    db, _ = databases
    committed = asyncio.Event()

    async def late_write():
        await committed.wait()
        await db.execute_update(INSERT, {"v": "late"})

    @transactional
    async def spawn(db):
        await db.execute_update(INSERT, {"v": "early"})
        return asyncio.create_task(late_write())

    task = await spawn(db)
    committed.set()
    await task
    assert await values(db) == ["early", "late"]
