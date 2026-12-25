import pytest
from unittest.mock import AsyncMock, MagicMock
from pydetta.db.executors.base import DBExecutor


@pytest.fixture
def mock_executor():
    """
    Shared DI-compliant Mock Executor.
    Uses spec=DBExecutor so that discover_executor(arg) returns True.
    """
    mock = MagicMock(spec=DBExecutor)

    mock.execute_query = AsyncMock()
    mock.execute_update = AsyncMock()
    mock.execute_batch = AsyncMock()
    mock.begin = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()

    return mock


@pytest.fixture
def key_executor():
    mock = MagicMock(spec=DBExecutor)

    async def _execute_update(sql, params=None, get_generated_keys=False, **kwargs):
        return 42 if get_generated_keys else None

    async def _execute_batch(sql, params=None, get_generated_keys=False, **kwargs):
        return [1, 2, 3] if get_generated_keys else None

    mock.execute_update = AsyncMock(side_effect=_execute_update)
    mock.execute_batch = AsyncMock(side_effect=_execute_batch)

    mock.execute_query = AsyncMock()
    mock.begin = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()

    return mock