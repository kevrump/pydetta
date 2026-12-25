import pytest
from unittest.mock import AsyncMock
from pydetta.db.decorators import batch, get_generated_keys, update
from pydetta.db.executors.base import DBExecutor


@pytest.mark.asyncio
async def test_get_generated_keys_single(key_executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def insert_user(db: DBExecutor, name: str) -> int:
        pass

    generated_id = await insert_user(key_executor, "Alice")

    key_executor.execute_update.assert_called_once()
    assert key_executor.execute_update.call_args.kwargs["get_generated_keys"] is True
    assert generated_id == 42

@pytest.mark.asyncio
async def test_get_generated_keys_batch(key_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def insert_users(db: DBExecutor, users: list): 
        pass

    users_list = [{"name": "Alice"}, {"name": "Bob"}, {"name": "Charlie"}]
    generated_ids = await insert_users(key_executor, users_list)

    key_executor.execute_batch.assert_called_once()
    assert key_executor.execute_batch.call_args.kwargs["get_generated_keys"] is True
    assert generated_ids == [1, 2, 3]