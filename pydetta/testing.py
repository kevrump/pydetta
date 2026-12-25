import asyncio

from pydetta.db.decorators import batch, get_generated_keys, query, transactional, update
from pydetta.db.executors import DBExecutor

TABLE = "pydetta_check"


@update(f"INSERT INTO {TABLE} (id, name) VALUES (:id, :name)")
async def _add(db, id: int, name: str): ...


@update(f"INSERT INTO {TABLE} (id, name) VALUES (:id, :name)")
@get_generated_keys("id")
async def _add_returning(db, id: int, name: str) -> dict: ...


@batch(f"INSERT INTO {TABLE} (id, name) VALUES (:id, :name)")
async def _add_all(db, rows: list[dict]): ...


@query(f"SELECT name FROM {TABLE} WHERE id = :id OR (id = :id AND name = ':id')")
async def _name(db, id: int) -> str | None: ...


@query(f"SELECT count(*) FROM {TABLE}")
async def _count(db) -> int: ...


async def check_executor(db: DBExecutor) -> None:
    """
    Check that an executor for a new database does what pydetta needs.

    Raises an AssertionError if not. It creates the table `pydetta_check` and drops it again.
    """
    await db.start()
    await db.health_check()
    await db.execute_update(f"DROP TABLE IF EXISTS {TABLE}")
    await db.execute_update(f"CREATE TABLE {TABLE} (id INTEGER PRIMARY KEY, name VARCHAR(50))")
    try:
        await _check_statements(db)
        await _check_transactions(db)
    finally:
        await db.execute_update(f"DROP TABLE IF EXISTS {TABLE}")
        await db.stop()


async def _check_statements(db: DBExecutor) -> None:
    await _add(db, 1, "Ada")
    assert await _name(db, 1) == "Ada", "a row must be readable after an insert"
    assert await _name(db, 404) is None, "a query without a result must return no rows"
    await _add_all(db, [{"id": i, "name": f"n{i}"} for i in range(2, 102)])
    assert await _count(db) == 101, "a batch must insert every row"
    if getattr(db, "supports_returning", True):
        assert await _add_returning(db, 102, "Bob") == {"id": 102}, "RETURNING must return the new row"
        await db.execute_update(f"DELETE FROM {TABLE} WHERE id = 102")


async def _check_transactions(db: DBExecutor) -> None:
    @transactional
    async def add(db, id: int, fail: bool = False, seconds: float = 0):
        await _add(db, id, "x")
        assert await _name(db, id) == "x", "a transaction must see its own changes"
        await asyncio.sleep(seconds)
        if fail:
            raise RuntimeError("rollback")

    await add(db, 200)
    assert await _name(db, 200) == "x", "a committed row must stay"

    try:
        await add(db, 201, fail=True)
    except RuntimeError:
        pass
    assert await _name(db, 201) is None, "a rolled back row must be gone"

    async def one_after_another_or_together(first: int) -> None:
        results = await asyncio.gather(
            *(add(db, first + i, fail=i % 2 == 1, seconds=0.001) for i in range(20)), return_exceptions=True
        )
        errors = [r for r in results if r is not None and str(r) != "rollback"]
        assert not errors, f"concurrent transactions must not disturb each other: {errors[0]!r}"

    before = await _count(db)
    await asyncio.wait_for(one_after_another_or_together(300), timeout=30)
    assert await _count(db) == before + 10, "each concurrent transaction must commit or roll back on its own"

    for i in range(20):
        task = asyncio.create_task(add(db, 400 + i, seconds=10))
        await asyncio.sleep(i * 0.0005)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert await asyncio.wait_for(_count(db), timeout=10) == before + 10, "a cancelled transaction must roll back"
    await asyncio.wait_for(add(db, 500), timeout=10)
