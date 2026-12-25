import pytest
from pydantic import BaseModel

from pydetta.db.decorators import batch, batch_chunk_size, query
from pydetta.db.executors import DBExecutor


class User(BaseModel):
    id: int | None = None
    name: str


@pytest.mark.asyncio
async def test_batch_insert_pydantic_models(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users: list[User]):
        pass

    users = [User(name=f"user{i}") for i in range(3)]
    # Pass executor fixture
    await add_users(executor, users)

    rows = await executor.execute_query("SELECT * FROM users ORDER BY id")

    assert len(rows) == 3
    assert [r["name"] for r in rows] == [f"user{i}" for i in range(3)]


@pytest.mark.asyncio
async def test_batch_insert_dicts(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users: list[dict]):
        pass

    @query("SELECT * FROM users ORDER BY id")
    async def get_users(db: DBExecutor) -> list[dict]:
        pass

    users = [{"name": f"user{i}"} for i in range(5)]
    await add_users(executor, users)

    rows = await get_users(executor)

    assert len(rows) == 5
    assert [r["name"] for r in rows] == [f"user{i}" for i in range(5)]


@pytest.mark.asyncio
async def test_batch_requires_iterable(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    # Ensure the validation logic still works when passing the executor
    with pytest.raises(ValueError):
        await add_users(executor, {"name": "single"})


@pytest.mark.asyncio
async def test_batch_update(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    @batch("UPDATE users SET name = :name WHERE id = :id")
    async def update_users(db: DBExecutor, users):
        pass

    await add_users(executor, [{"name": "a"}, {"name": "b"}])

    # Note: SQLite and Postgres IDs usually start at 1 for fresh tables
    await update_users(executor, [
        {"id": 1, "name": "updated1"},
        {"id": 2, "name": "updated2"},
    ])

    rows = await executor.execute_query("SELECT * FROM users ORDER BY id")
    assert [r["name"] for r in rows] == ["updated1", "updated2"]


@pytest.mark.asyncio
async def test_batch_delete(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    @batch("DELETE FROM users WHERE id = :id")
    async def delete_users(db: DBExecutor, users):
        pass

    await add_users(executor, [{"name": "a"}, {"name": "b"}, {"name": "c"}])

    # Delete only the second user
    await delete_users(executor, [{"id": 2}])

    rows = await executor.execute_query("SELECT * FROM users ORDER BY id")
    assert [r["id"] for r in rows] == [1, 3]


@pytest.mark.asyncio
async def test_batch_with_chunk_size(executor):
    @batch_chunk_size(3)
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    users = [{"name": f"user{i}"} for i in range(7)]
    await add_users(executor, users)

    rows = await executor.execute_query("SELECT * FROM users ORDER BY id")
    assert len(rows) == 7


@pytest.mark.asyncio
async def test_batch_chunk_size_transparency(executor):
    @batch_chunk_size(2)
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    await add_users(executor, [{"name": "x"}, {"name": "y"}, {"name": "z"}])

    rows = await executor.execute_query("SELECT * FROM users ORDER BY id")
    assert [r["name"] for r in rows] == ["x", "y", "z"]