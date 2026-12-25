import asyncio

import pytest

from pydetta.db.decorators import transactional


@transactional
async def insert_slowly(db, name: str):
    await db.execute_update("INSERT INTO users (name) VALUES (:name)", {"name": name})
    await asyncio.sleep(0.003)


@transactional
async def insert(db, name: str):
    await db.execute_update("INSERT INTO users (name) VALUES (:name)", {"name": name})


async def names(db):
    return [row["name"] for row in await db.execute_query("SELECT name FROM users")]


@pytest.mark.asyncio
async def test_cancelled_transaction_rolls_back_and_frees_the_database(executor):
    task = asyncio.create_task(insert_slowly(executor, "cancelled"))
    await asyncio.sleep(0)
    while not executor._pool:
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.wait_for(insert(executor, "next"), timeout=5)
    assert await names(executor) == ["next"]


@pytest.mark.asyncio
async def test_cancelling_at_any_moment_never_blocks_later_transactions(executor):
    """Hit begin, the insert, commit and rollback, sometimes with a second cancel."""
    finished = 0
    for i in range(120):
        task = asyncio.create_task(insert_slowly(executor, f"t{i}"))
        await asyncio.sleep(i * 0.00006)
        task.cancel()
        if i % 3 == 0:
            await asyncio.sleep(0)
            task.cancel()
        try:
            await task
            finished += 1
        except asyncio.CancelledError:
            pass

    # More than the pool holds, so a single leaked connection or lock would block this
    await asyncio.wait_for(asyncio.gather(*(insert(executor, f"ok{i}") for i in range(20))), timeout=10)
    rows = await names(executor)
    assert sum(name.startswith("ok") for name in rows) == 20
    assert sum(name.startswith("t") for name in rows) >= finished


@pytest.mark.asyncio
async def test_failed_commit_frees_the_database(sqlite_file_executor):
    db = sqlite_file_executor
    await db.execute_update("CREATE TABLE child (id INTEGER REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED)")

    @transactional
    async def break_foreign_key(db):
        await db.execute_update("INSERT INTO child VALUES (99)")

    for conn in db._pool._all_conns:
        await conn.execute("PRAGMA foreign_keys = ON")
    with pytest.raises(Exception, match="FOREIGN KEY"):
        await break_foreign_key(db)
    await asyncio.wait_for(insert(db, "next"), timeout=5)
    assert await db.execute_query("SELECT * FROM child") == []
