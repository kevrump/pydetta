import pytest
from pydantic import BaseModel
from pydetta.db.decorators import update, batch, batch_chunk_size, get_generated_keys
from pydetta.db.executors import DBExecutor

class User(BaseModel):
    id: int
    name: str

class UserMeta(BaseModel):
    id: int
    name: str

@pytest.mark.asyncio
async def test_update_generated_key_default_scalar(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def add_user(db: DBExecutor, user) -> int: # Added db arg
        pass

    uid = await add_user(executor, {"name": "kevin"}) # Passed executor
    assert uid == 1

@pytest.mark.asyncio
async def test_update_generated_key_default_string(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def add_user(db: DBExecutor, user) -> str:
        pass

    name = await add_user(executor, {"name": "kevin"})
    assert name == "kevin"

@pytest.mark.asyncio
async def test_update_generated_keys_dict(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def add_user(db: DBExecutor, user) -> dict:
        pass

    result = await add_user(executor, {"name": "kevin"})
    assert result == {"id": 1, "name": "kevin"}

@pytest.mark.asyncio
async def test_update_generated_keys_pydantic(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def add_user(db: DBExecutor, user) -> User:
        pass

    result = await add_user(executor, {"name": "kevin"})
    assert isinstance(result, User)
    assert result.id == 1
    assert result.name == "kevin"

@pytest.mark.asyncio
async def test_batch_generated_keys_default_scalar(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def add_users(db: DBExecutor, users) -> list[int]:
        pass

    users = [{"name": f"user{i}"} for i in range(5)]
    ids = await add_users(executor, users)

    assert ids == [1, 2, 3, 4, 5]

@pytest.mark.asyncio
async def test_batch_generated_keys_dict(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def add_users(db: DBExecutor, users) -> list[dict]:
        pass

    users = [{"name": "a"}, {"name": "b"}]
    result = await add_users(executor, users)

    assert result == [
        {"id": 1, "name": "a"},
        {"id": 2, "name": "b"},
    ]

@pytest.mark.asyncio
async def test_batch_generated_keys_pydantic(executor):
    @batch("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def add_users(db: DBExecutor, users) -> list[UserMeta]:
        pass

    users = [{"name": "a"}, {"name": "b"}]
    result = await add_users(executor, users)

    assert isinstance(result[0], UserMeta)
    assert result[0].id == 1
    assert result[0].name == "a"
    assert result[1].id == 2

@pytest.mark.asyncio
async def test_batch_generated_keys_with_chunk_size(executor):
    @batch_chunk_size(2)
    @batch("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def add_users(db: DBExecutor, users) -> list[int]:
        pass

    users = [{"name": f"user{i}"} for i in range(5)]
    ids = await add_users(executor, users)

    assert ids == [1, 2, 3, 4, 5]

@pytest.mark.asyncio
async def test_generated_keys_requires_return_type(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys()
    async def bad(db: DBExecutor, user): # Fixed signature to be valid before call
        pass

    with pytest.raises(RuntimeError, match="declare a return type"):
        await bad(executor, {"name": "kevin"})

@pytest.mark.asyncio
async def test_generated_keys_multiple_columns_scalar_fails(executor):
    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def bad(db: DBExecutor, user) -> int:
        pass

    with pytest.raises(RuntimeError, match="require return type dict or BaseModel"):
        await bad(executor, {"name": "kevin"})