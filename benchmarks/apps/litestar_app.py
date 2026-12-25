from contextlib import asynccontextmanager

import asyncpg
from common import DSN, OTHER_ROUTES, SELECT_USER, Item, User
from litestar import Litestar, get, post


@asynccontextmanager
async def lifespan(app):
    async with asyncpg.create_pool(DSN) as app.state.pool:
        yield


def other_route(i: int):
    @get(f"/other{i}/{{id:int}}")
    async def other(id: int) -> dict:
        return {"id": id}

    return other


@get("/json")
async def json() -> dict:
    return {"message": "Hello, World!"}


@get("/items/{id:int}")
async def item(id: int, q: str) -> dict:
    return {"id": id, "q": q}


@post("/items", status_code=200)
async def create(data: Item) -> Item:
    return data


@get("/users/{id:int}")
async def user(id: int) -> User:
    async with app.state.pool.acquire() as conn:
        return User(**await conn.fetchrow(SELECT_USER, id))


app = Litestar([*map(other_route, range(OTHER_ROUTES)), json, item, create, user], lifespan=[lifespan])
