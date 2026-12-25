from common import DSN, OTHER_ROUTES, Item, User

from pydetta.db.decorators import query
from pydetta.db.executors import DBExecutor, PostgresExecutor
from pydetta.di import Module, inject, provides, singleton
from pydetta.rest import RestApplication, bind_resource, get, post


class UserDAO:
    @inject
    def __init__(self, db: DBExecutor):
        self.db = db

    @query("SELECT id, name, email FROM users WHERE id = :id")
    async def find(self, id: int) -> User: ...


def other_route(i: int):
    @get(f"/other{i}/{{id}}")
    async def handler(self, id: int):
        return {"id": id}

    return handler


OtherResource = type("OtherResource", (), {f"other{i}": other_route(i) for i in range(OTHER_ROUTES)})


class BenchResource:
    @inject
    def __init__(self, users: UserDAO):
        self.users = users

    @get("/json")
    async def json(self):
        return {"message": "Hello, World!"}

    @get("/items/{id}")
    async def item(self, id: int, q: str):
        return {"id": id, "q": q}

    @post("/items")
    async def create(self, item: Item):
        return item

    @get("/users/{id}")
    async def user(self, id: int):
        return await self.users.find(id)


class BenchModule(Module):
    def configure(self, binder):
        bind_resource(binder, OtherResource)
        bind_resource(binder, BenchResource)

    @provides
    @singleton
    def database(self) -> DBExecutor:
        return PostgresExecutor(DSN)


app = RestApplication()
app.add_modules(BenchModule())
