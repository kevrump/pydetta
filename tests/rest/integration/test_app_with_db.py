from dataclasses import dataclass

import asyncpg
import httpx
import pytest

from pydetta.db.decorators import query, update, get_generated_keys
from pydetta.db.executors import DBExecutor, PostgresExecutor
from pydetta.di import inject, singleton, Module, Binder, provides
from pydetta.rest import bind_resource, RestApplication
from pydetta.rest.decorators import get


@pytest.mark.asyncio
async def test_full_rest_injection_cycle(postgresql):
    dsn = (
        f"postgresql://{postgresql.info.user}:{postgresql.info.password}"
        f"@{postgresql.info.host}:{postgresql.info.port}/{postgresql.info.dbname}"
    )

    @dataclass
    class User:
        id: int
        name: str

    @singleton
    class UserDAO:
        @inject
        def __init__(self, db: DBExecutor):
            self.db = db

        @query("SELECT id, name FROM users")
        async def fetch_all(self) -> list[User]:
            ...

        @update("INSERT INTO users (name) VALUES(:name)")
        @get_generated_keys()
        async def add_user(self, name: str) -> int:
            ...

    @singleton
    class UserManager:
        @inject
        def __init__(self, dao: UserDAO):
            self.dao = dao

        async def get_active_users(self):
            return await self.dao.fetch_all()

        async def add_user(self, name: str) -> int:
            return await self.dao.add_user(name)

    class UserResource:
        @inject
        def __init__(self, manager: UserManager):
            self.manager = manager

        @get("/")
        async def list_users(self):
            users = await self.manager.get_active_users()
            return users

    class DataModule(Module):
        def configure(self, binder: Binder):
            binder.bind(DBExecutor, PostgresExecutor)

        @provides
        @singleton
        def provide_postgresql(self) -> PostgresExecutor:
            return PostgresExecutor(dsn)

    class ServiceModule(Module):

        def configure(self, binder: Binder):
            self.install(DataModule())
            bind_resource(binder, UserResource)

    # Setup App
    app = RestApplication()
    app.add_modules(ServiceModule())

    # Initialize DI and Router (normally done in run() or lifespan)
    app.initialize()

    conn = await asyncpg.connect(dsn)
    await conn.execute("CREATE TABLE users (id SERIAL PRIMARY KEY, name TEXT)")
    await conn.close()

    manager = app.injector.get(UserManager)
    user_id = await manager.add_user("lyzee")
    assert user_id is not None

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        # We call the resource at "/" which invokes manager.get_active_users()
        response = await client.get("/")

        # 7. Final Assertions
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 1
        assert data[0]["name"] == "lyzee"
        assert data[0]["id"] == user_id
