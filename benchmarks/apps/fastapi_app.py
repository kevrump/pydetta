from contextlib import asynccontextmanager

import asyncpg
from common import DSN, OTHER_ROUTES, SELECT_USER, Item, User
from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app):
    async with asyncpg.create_pool(DSN) as app.state.pool:
        yield


app = FastAPI(lifespan=lifespan)

for i in range(OTHER_ROUTES):

    @app.get(f"/other{i}/{{id}}")
    async def other(id: int):
        return {"id": id}


@app.get("/json")
async def json():
    return {"message": "Hello, World!"}


@app.get("/items/{id}")
async def item(id: int, q: str):
    return {"id": id, "q": q}


@app.post("/items")
async def create(item: Item) -> Item:
    return item


@app.get("/users/{id}")
async def user(id: int) -> User:
    async with app.state.pool.acquire() as conn:
        return User(**await conn.fetchrow(SELECT_USER, id))
