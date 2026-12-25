import pytest

from pydetta.db.executors import SQLiteExecutor


@pytest.mark.asyncio
async def test_executor_lifecycle_and_health(executor):
    await executor.start()
    await executor.health_check()
    await executor.stop()
    assert executor._pool is None


@pytest.mark.asyncio
async def test_health_check_notices_a_deleted_database(tmp_path):
    path = tmp_path / "a.db"
    db = SQLiteExecutor(str(path))
    await db.execute_update("CREATE TABLE t (x INTEGER)")
    await db.health_check()
    path.unlink()
    with pytest.raises(FileNotFoundError):
        await db.health_check()
    await db.stop()
