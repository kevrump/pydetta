import asyncio

import pytest

from pydetta.db.executors import SQLiteExecutor


@pytest.mark.asyncio
async def test_memory_database_writes_no_file_and_is_private(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first, second = SQLiteExecutor(), SQLiteExecutor()
    await first.execute_update("CREATE TABLE t (v INTEGER)")
    await asyncio.gather(*(first.execute_update("INSERT INTO t VALUES (:v)", {"v": i}) for i in range(50)))

    assert await first.execute_query("SELECT count(*) AS n FROM t") == [{"n": 50}]
    assert await second.execute_query("SELECT name FROM sqlite_master") == []
    await first.disconnect()
    await second.disconnect()
    assert list(tmp_path.iterdir()) == []
