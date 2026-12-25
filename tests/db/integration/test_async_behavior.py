import asyncio
import os
import sqlite3

import pytest

from pydetta.db.executors import DBExecutor
from pydetta.db.executors.sqlite import SQLiteExecutor


@pytest.mark.asyncio
async def test_executor_task_isolation(executor: DBExecutor):
    """Prove that Task A's rollback does not affect Task B's commit."""

    async def task_a():
        await executor.begin()
        await executor.execute_update(
            "INSERT INTO users (id, name) VALUES (:id, :name)",
            params=[{"id": 10, "name": "Alice"}]
        )
        await asyncio.sleep(0.1)  # Simulate work
        await executor.rollback()

    async def task_b():
        await asyncio.sleep(0.05)  # Start slightly later
        await executor.begin()
        await executor.execute_update(
            "INSERT INTO users (id, name) VALUES (:id, :name)",
            params=[{"id": 20, "name": "Bob"}]
        )
        await executor.commit()

    # Run both "requests" in parallel
    await asyncio.gather(task_a(), task_b())

    rows = await executor.execute_query("SELECT name FROM users ORDER BY name")
    assert len(rows) == 1
    assert rows[0]["name"] == "Bob"
    # Alice should be gone because her task rolled back




@pytest.mark.asyncio
async def test_file_based_sqlite_concurrency():
    """
    Verifies that file-based SQLite with WAL mode and Busy Timeout
    handles concurrent transactions without 'Database is locked' errors.
    """
    db_path = "concurrency_test.db"

    # Clean up from any previous failed runs
    if os.path.exists(db_path):
        os.remove(db_path)

    # 1. Setup the Schema using standard sqlite3
    # We do this to ensure the table exists before the parallel tasks start
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")

    # 2. Initialize our Executor with a REAL FILE
    executor = SQLiteExecutor(db_path)

    async def task_a():
        print("Task A: Starting transaction...")
        await executor.begin()
        await executor.execute_update(
            "INSERT INTO users (id, name) VALUES (:id, :name)",
            params=[{"id": 10, "name": "Alice"}]
        )
        print("Task A: Alice inserted, sleeping...")
        await asyncio.sleep(0.2)  # Hold the lock long enough for B to try
        print("Task A: Rolling back...")
        await executor.rollback()

    async def task_b():
        await asyncio.sleep(0.05)  # Ensure A starts first
        print("Task B: Attempting to start transaction (should wait)...")
        # In :memory:, this line CRASHES.
        # In File-mode, this line WAITS.
        await executor.begin()
        print("Task B: Successfully started transaction!")
        await executor.execute_update(
            "INSERT INTO users (id, name) VALUES (:id, :name)",
            params=[{"id": 20, "name": "Bob"}]
        )
        await executor.commit()
        print("Task B: Committed Bob.")

    try:
        # Run both in parallel
        await asyncio.gather(task_a(), task_b())

        # 3. Verify results
        rows = await executor.execute_query("SELECT name FROM users ORDER BY name")

        print(f"Final Rows: {rows}")
        assert len(rows) == 1
        assert rows[0]["name"] == "Bob"

    finally:
        # 4. Cleanup
        if executor._pool:
            await executor._pool.close()
        if os.path.exists(db_path):
            os.remove(db_path)
            # SQLite also creates -wal and -shm files in WAL mode
            for ext in ["-wal", "-shm"]:
                if os.path.exists(db_path + ext):
                    os.remove(db_path + ext)