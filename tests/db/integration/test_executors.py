import pytest
from pydetta.db.executors.base import DBExecutor


@pytest.mark.asyncio
async def test_executor_basic_query(executor: DBExecutor):
    await executor.execute_update(
        "INSERT INTO users (id, name) VALUES (:id, :name)",
        params=[{"id": 1, "name": "Alice"}]
    )
    await executor.execute_update(
        "INSERT INTO users (id, name) VALUES (:id, :name)",
        params=[{"id": 2, "name": "Bob"}]
    )

    rows = await executor.execute_query(
        "SELECT * FROM users WHERE id = :id",
        params=[{"id": 1}]
    )

    assert len(rows) == 1
    assert rows[0]["name"] == "Alice"


@pytest.mark.asyncio
async def test_executor_missing_param(executor: DBExecutor):
    with pytest.raises(ValueError, match="Missing value for SQL parameter"):
        await executor.execute_query(
            "SELECT * FROM users WHERE id = :id",
            params=[{}]
        )


@pytest.mark.asyncio
async def test_executor_transaction_rollback(executor: DBExecutor):
    await executor.execute_update(
        "INSERT INTO users (id, name) VALUES (:id, :name)",
        params=[{"id": 1, "name": "Alice"}]
    )

    await executor.begin()

    try:
        await executor.execute_update(
            "INSERT INTO users (id, name) VALUES (:id, :name)",
            params=[{"id": 2, "name": "Kevin"}]
        )

        mid_check = await executor.execute_query("SELECT COUNT(*) as count FROM users")
        assert mid_check[0]["count"] == 2

        await executor.rollback()
    except Exception:
        await executor.rollback()
        raise

    rows = await executor.execute_query("SELECT id, name FROM users ORDER BY id")

    assert len(rows) == 1
    assert rows[0]["name"] == "Alice"
    assert rows[0]["id"] == 1