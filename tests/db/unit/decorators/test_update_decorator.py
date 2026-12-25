import pytest
from pydantic import BaseModel

from pydetta.db.decorators import update
from pydetta.db.executors import DBExecutor


class User(BaseModel):
    id: int
    name: str


@pytest.mark.asyncio
async def test_update_executes(mock_executor):
    mock_executor.execute_update.return_value = None

    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def add_user(db: DBExecutor, id: int, name: str):
        pass

    await add_user(mock_executor, id=1, name="Alice")
    mock_executor.execute_update.assert_awaited_once_with(
        "INSERT INTO users (id, name) VALUES (:id, :name)",
        params={"id": 1, "name": "Alice"},
        get_generated_keys=False, column_names=None, return_type=None
    )


def test_update_select_raises():
    with pytest.raises(ValueError, match="only supports INSERT, UPDATE, or DELETE"):
        @update("SELECT * FROM users")
        async def bad_update(db: DBExecutor):
            pass


@pytest.mark.asyncio
async def test_update_with_pydantic_parsing_executes(mock_executor):
    mock_executor.execute_update.return_value = None

    user = User(id=1, name="Alice")

    @update("INSERT INTO users (id, name) VALUES (:id, :name)")
    async def add_user(db: DBExecutor,user) -> User:
        pass

    await add_user(mock_executor, user)
    mock_executor.execute_update.assert_awaited_once_with(
        "INSERT INTO users (id, name) VALUES (:id, :name)",
        params={"id": 1, "name": "Alice"},
        get_generated_keys=False, column_names=None, return_type=None
    )
