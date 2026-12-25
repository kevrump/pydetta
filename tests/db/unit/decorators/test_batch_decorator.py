import pytest
from pydantic import BaseModel
from pydetta.db.decorators import batch
from pydetta.db.executors.base import DBExecutor

class UserModel(BaseModel):
    id: int
    name: str

@pytest.mark.asyncio
async def test_batch_default_chunk(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, users: list):
        pass

    users = [{"name": f"user{i}"} for i in range(120)]
    # Pass the mock_executor as the first argument
    await insert_users(mock_executor, users)

    assert mock_executor.execute_batch.call_count == 3
    calls = mock_executor.execute_batch.call_args_list
    assert len(calls[0].kwargs["params"]) == 50
    assert len(calls[1].kwargs["params"]) == 50
    assert len(calls[2].kwargs["params"]) == 20

@pytest.mark.asyncio
async def test_batch_empty_list(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, users: list):
        pass

    await insert_users(mock_executor, [])
    mock_executor.execute_batch.assert_not_called()

@pytest.mark.asyncio
async def test_batch_invalid_item(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, users: list):
        pass

    with pytest.raises(ValueError):
        await insert_users(mock_executor, [{"name": "valid"}, "invalid"])

@pytest.mark.asyncio
async def test_batch_success_dict_list(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, users: list):
        pass

    users = [{"name": "a"}, {"name": "b"}, {"name": "c"}]
    await insert_users(mock_executor, users)

    mock_executor.execute_batch.assert_called_once()
    params = mock_executor.execute_batch.call_args.kwargs["params"]
    assert params == users

@pytest.mark.asyncio
async def test_batch_success_pydantic_list(mock_executor):
    @batch("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def insert_users(db: DBExecutor, users: list):
        pass

    users = [
        UserModel(id=1, name="a"),
        UserModel(id=2, name="b"),
    ]

    await insert_users(mock_executor, users)

    params = mock_executor.execute_batch.call_args.kwargs["params"]
    assert params == [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]

@pytest.mark.asyncio
async def test_batch_no_iterable_dict(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, param1: dict, param2: int):
        pass

    with pytest.raises(ValueError, match="at least one iterable parameter"):
        await insert_users(mock_executor, {"name": "Alice"}, 5)

@pytest.mark.asyncio
async def test_batch_no_iterable_pydantic(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, user: UserModel, extra: int):
        pass

    with pytest.raises(ValueError, match="at least one iterable parameter"):
        await insert_users(mock_executor, UserModel(id=1, name="Alice"), 10)