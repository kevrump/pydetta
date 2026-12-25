import pytest
from pydetta.db.decorators import batch, batch_chunk_size
from pydetta.db.executors.base import DBExecutor


@pytest.mark.asyncio
async def test_chunk_size_applied_first_batch(mock_executor):
    @batch_chunk_size(3)
    @batch("INSERT INTO users (name) VALUES (:name)")
    async def insert_users(db: DBExecutor, items: list):
        pass

    items = [{"name": f"user{i}"} for i in range(7)]

    # We pass the executor directly into the function call (DI)
    await insert_users(mock_executor, items)

    # With chunk_size=3, 7 items → 3 calls to executor
    assert mock_executor.execute_batch.call_count == 3

    calls = [
        call.kwargs["params"] for call in mock_executor.execute_batch.call_args_list
    ]
    assert len(calls[0]) == 3
    assert len(calls[1]) == 3
    assert len(calls[2]) == 1


@pytest.mark.asyncio
async def test_chunk_size_applied_first_batch_chunk_size(mock_executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    @batch_chunk_size(4)
    async def insert_users(db: DBExecutor, items: list):
        pass

    items = [{"name": f"user{i}"} for i in range(7)]

    # DI Injection via arguments
    await insert_users(mock_executor, items)

    assert mock_executor.execute_batch.call_count == 2

    calls = [
        call.kwargs["params"] for call in mock_executor.execute_batch.call_args_list
    ]
    assert len(calls[0]) == 4
    assert len(calls[1]) == 3
