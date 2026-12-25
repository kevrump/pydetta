import pytest
from pydantic import BaseModel
from pydetta.db.decorators import query
from pydetta.db.executors.base import DBExecutor

class User(BaseModel):
    id: int
    name: str

@pytest.mark.asyncio
async def test_query_executes(mock_executor):
    mock_executor.execute_query.return_value = [{"id": 1, "name": "Alice"}]

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, id: int) -> User:
        pass

    # Pass mock_executor as the first argument
    result = await get_user(mock_executor, id=1)

    mock_executor.execute_query.assert_awaited_once_with(
        "SELECT * FROM users WHERE id = :id", params={"id": 1}
    )
    assert isinstance(result, User)
    assert result.id == 1
    assert result.name == "Alice"

@pytest.mark.asyncio
async def test_query_non_select_raises():
    with pytest.raises(ValueError):
        @query("DELETE FROM users WHERE id = :id")
        async def bad_query(db: DBExecutor, id: int):
            pass

@pytest.mark.asyncio
async def test_query_with_pydantic_parsing_executes(mock_executor):
    mock_executor.execute_query.return_value = [{"id": 1, "name": "Alice"}]

    @query("SELECT * FROM users WHERE id = :id")
    async def get_user(db: DBExecutor, user: User) -> User:
        pass

    user = User(id=1, name="Alice")

    # Pass mock_executor as the first argument
    result = await get_user(mock_executor, user)

    mock_executor.execute_query.assert_awaited_once_with(
        "SELECT * FROM users WHERE id = :id", params={"id": 1, "name": "Alice"}
    )
    assert isinstance(result, User)
    assert result.id == 1
    assert result.name == "Alice"