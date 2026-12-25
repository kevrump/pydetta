from contextlib import asynccontextmanager

import asyncpg
from common import DSN, OTHER_ROUTES, SELECT_USER, Item, User
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route


@asynccontextmanager
async def lifespan(app):
    async with asyncpg.create_pool(DSN) as app.state.pool:
        yield


async def other(request):
    return JSONResponse({"id": request.path_params["id"]})


async def json(request):
    return JSONResponse({"message": "Hello, World!"})


async def item(request):
    return JSONResponse({"id": request.path_params["id"], "q": request.query_params["q"]})


async def create(request):
    return JSONResponse(Item.model_validate_json(await request.body()).model_dump())


async def user(request):
    async with request.app.state.pool.acquire() as conn:
        row = await conn.fetchrow(SELECT_USER, request.path_params["id"])
    return JSONResponse(User(**row).model_dump())


app = Starlette(
    lifespan=lifespan,
    routes=[
        *(Route(f"/other{i}/{{id:int}}", other) for i in range(OTHER_ROUTES)),
        Route("/json", json),
        Route("/items/{id:int}", item),
        Route("/items", create, methods=["POST"]),
        Route("/users/{id:int}", user),
    ],
)
