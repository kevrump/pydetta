import pytest

from pydetta.db.decorators import transactional
from pydetta.db.executors import DBExecutor


@pytest.mark.asyncio
async def test_transactional_commit_on_success(mock_executor):
    @transactional
    async def do_work(db: DBExecutor):
        return "ok"

    result = await do_work(mock_executor)

    assert result == "ok"
    mock_executor.begin.assert_awaited_once()
    mock_executor.commit.assert_awaited_once()
    mock_executor.rollback.assert_not_called()


@pytest.mark.asyncio
async def test_transactional_rollback_on_exception(mock_executor):
    @transactional
    async def do_work(db: DBExecutor):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await do_work(mock_executor)

    mock_executor.begin.assert_awaited_once()
    mock_executor.rollback.assert_awaited_once()
    mock_executor.commit.assert_not_called()
