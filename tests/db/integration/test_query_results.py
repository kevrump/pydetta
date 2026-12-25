import pytest
from pydantic import BaseModel

from pydetta.db.decorators import query


class User(BaseModel):
    id: int
    name: str


@query("SELECT count(*) FROM users")
async def count(db) -> int: ...


@query("SELECT name FROM users WHERE id = :id")
async def name_of(db, id: int) -> str | None: ...


@query("SELECT name FROM users ORDER BY id")
async def all_names(db) -> list[str]: ...


@query("SELECT * FROM users WHERE id = :id")
async def find(db, id: int) -> User | None: ...


@query("WITH named AS (SELECT * FROM users WHERE name <> 'Bob') SELECT * FROM named")
async def not_bob(db) -> list[User]: ...


@pytest.mark.asyncio
async def test_results_follow_the_return_type(executor):
    assert await count(executor) == 0
    assert await all_names(executor) == []
    for id, name in ((1, "Alice"), (2, "Bob")):
        await executor.execute_update("INSERT INTO users (id, name) VALUES (:id, :name)", {"id": id, "name": name})

    assert await count(executor) == 2
    assert (await name_of(executor, 2), await name_of(executor, 9)) == ("Bob", None)
    assert await all_names(executor) == ["Alice", "Bob"]
    assert (await find(executor, 1), await find(executor, 9)) == (User(id=1, name="Alice"), None)
    assert await not_bob(executor) == [User(id=1, name="Alice")]
