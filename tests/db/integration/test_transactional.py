import pytest
from pydantic import BaseModel
from pydetta.db.decorators import transactional, update, batch, query
from pydetta.db.executors import DBExecutor


class User(BaseModel):
    id: int | None = None
    name: str


@pytest.mark.asyncio
async def test_transaction_success(executor):
    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def add_user(db: DBExecutor, id: int, name: str):
        pass

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    @transactional
    async def tx_insert(db: DBExecutor):
        await add_user(db, 10, "Alice")
        await add_user(db, 11, "Bob")

    await tx_insert(executor)

    user1 = await get_user(executor, 10)
    user2 = await get_user(executor, 11)
    assert user1.name == "Alice"
    assert user2.name == "Bob"


@pytest.mark.asyncio
async def test_transaction_rollback_on_exception(executor):
    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def add_user(db: DBExecutor, id: int, name: str):
        pass

    @update("UPDATE users SET name = :name WHERE id = :id")
    async def update_user(db: DBExecutor, id: int, name: str):
        pass

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Pre-insert some users
    await add_user(executor, 1, "Alice")
    await add_user(executor, 2, "Bob")

    @transactional
    async def tx_fail(db: DBExecutor):
        await add_user(db, 3, "Charlie")
        await update_user(db, 1, "AliceUpdated")
        raise RuntimeError("Simulated failure")

    with pytest.raises(RuntimeError):
        await tx_fail(executor)

    # Check rollback: no changes committed
    user1 = await get_user(executor, 1)
    user2 = await get_user(executor, 2)
    user3 = await get_user(executor, 3)

    assert user1.name == "Alice"
    assert user2.name == "Bob"
    assert user3 is None


@pytest.mark.asyncio
async def test_transaction_with_batch_operations(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    @query("SELECT * FROM users WHERE name LIKE :pattern")
    async def get_users(db: DBExecutor, pattern: str):
        pass

    @transactional
    async def tx_batch(db: DBExecutor):
        await add_users(db, [{"name": "User1"}, {"name": "User2"}, {"name": "User3"}])

    await tx_batch(executor)
    users = await get_users(executor, "User%")
    assert [u["name"] for u in users] == ["User1", "User2", "User3"]


@pytest.mark.asyncio
async def test_transaction_with_batch_and_failure(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def add_users(db: DBExecutor, users):
        pass

    @query("SELECT * FROM users WHERE name LIKE :pattern")
    async def get_users(db: DBExecutor, pattern: str):
        pass

    @transactional
    async def tx_fail(db: DBExecutor):
        await add_users(db, [{"name": "Batch1"}, {"name": "Batch2"}])
        raise RuntimeError("Force rollback")

    with pytest.raises(RuntimeError):
        await tx_fail(executor)

    users = await get_users(executor, "Batch%")
    assert users == []