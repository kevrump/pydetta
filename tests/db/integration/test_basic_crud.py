import pytest
from pydantic import BaseModel

from pydetta.db.decorators import query, update
from pydetta.db.executors import DBExecutor

class User(BaseModel):
    id: int
    name: str

@pytest.mark.asyncio
async def test_insert_and_select_single_row(executor):
    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def insert_user(db: DBExecutor, id: int, name: str):
        pass

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Call with executor
    await insert_user(executor, id=1, name="Alice")

    user = await get_user(executor, 1)
    assert user is not None
    assert user.id == 1
    assert user.name == "Alice"


@pytest.mark.asyncio
async def test_select_returns_none_when_missing(executor):
    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Call with executor
    result = await get_user(executor, 999)
    assert result is None


@pytest.mark.asyncio
async def test_update_existing_row(executor):
    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def insert_user(db: DBExecutor, id: int, name: str):
        pass

    @update("UPDATE users SET name = :name WHERE id = :id")
    async def update_user(db: DBExecutor, id: int, name: str):
        pass

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Explicitly pass executor to all calls
    await insert_user(executor, 1, "Alice")
    await update_user(executor, 1, "AliceUpdated")

    user = await get_user(executor, 1)
    assert user is not None
    assert user.name == "AliceUpdated"


@pytest.mark.asyncio
async def test_delete_row(executor):
    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def insert_user(db: DBExecutor, id: int, name: str):
        pass

    @update("DELETE FROM users WHERE id = :id")
    async def delete_user(db: DBExecutor, id: int):
        pass

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Explicitly pass executor to all calls
    await insert_user(executor, 1, "Alice")
    await delete_user(executor, 1)

    user = await get_user(executor, 1)
    assert user is None