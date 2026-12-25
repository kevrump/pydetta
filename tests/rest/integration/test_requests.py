import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

import httpx
import pytest
from pydantic import BaseModel

from pydetta.di import Module
from pydetta.rest import RestApplication, bind_resource, get, post, resource
from pydetta.rest.exceptions import HTTPException
from pydetta.rest.middleware.base import BaseMiddleware


class Item(BaseModel):
    name: str
    at: datetime | None = None


class Api:
    @get("/")
    async def root(self):
        return "root"

    @get("/users")
    async def users(self):
        return "users"

    # Named so that it is registered before the fixed path below
    @get("/users/{id}")
    async def a_user(self, id: int):
        return {"id": id}

    @get("/users/me")
    async def b_me(self):
        return "me"

    @get("/users/{id}/posts/{slug}")
    async def post_of_user(self, id: int, slug: str):
        return {"id": id, "slug": slug}

    @get(r"/orders/(?P<id>\d{3})")
    async def order(self, id: int):
        return {"order": id}

    @get("/search")
    async def search(self, limit: int | None = None, q: Optional[str] = None, tag: list[int] | None = None):
        return {"limit": limit, "q": q, "tag": tag}

    @post("/limit")
    async def set_limit(self, limit: int | None = None):
        return {"limit": limit}

    @post("/items")
    async def create(self, item: Item | None = None):
        return item or "nothing"

    @get("/types")
    async def types(self):
        return {"t": datetime(2026, 1, 2), "u": uuid.UUID(int=1), "d": Decimal("1.5"), "i": Item(name="a", at=datetime(2026, 1, 2))}


@resource("/api")
class Prefixed:
    @get("/")
    async def index(self):
        return "index"


def client(*middlewares, resources=(Api, Prefixed)):
    class ApiModule(Module):
        def configure(self, binder):
            for cls in resources:
                bind_resource(binder, cls)

    app = RestApplication()
    app.add_modules(ApiModule())
    for middleware, *args in middlewares:
        app.add_middleware(middleware, *args)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "status", "body"),
    [
        ("/", 200, "root"),
        ("/nope", 404, None),
        ("/users", 200, "users"),
        ("/users-secret", 404, None),
        ("/users/5/unknown", 404, None),
        ("/users/5", 200, {"id": 5}),
        ("/users/abc", 422, None),
        ("/users/me", 200, "me"),
        ("/users/5/posts/hello", 200, {"id": 5, "slug": "hello"}),
        ("/orders/123", 200, {"order": 123}),
        ("/orders/12", 404, None),
        ("/orders/1234", 404, None),
        ("/api", 200, "index"),
        ("/search", 200, {"limit": None, "q": None, "tag": None}),
        ("/search?limit=5&q=7", 200, {"limit": 5, "q": "7", "tag": None}),
        ("/search?limit=x", 422, None),
        ("/search?tag=12", 200, {"limit": None, "q": None, "tag": [12]}),
        ("/search?tag=1&tag=2", 200, {"limit": None, "q": None, "tag": [1, 2]}),
        ("/search?tag=x", 422, None),
    ],
)
async def test_get(path, status, body):
    async with client() as http:
        response = await http.get(path)
    assert response.status_code == status
    if isinstance(body, str):
        assert response.text == body
    elif body is not None:
        assert response.json() == body


@pytest.mark.asyncio
async def test_optional_body_values():
    async with client() as http:
        assert (await http.post("/limit")).json() == {"limit": None}
        assert (await http.post("/limit", json={"limit": 5})).json() == {"limit": 5}
        assert (await http.post("/limit", json={"limit": None})).json() == {"limit": None}
        assert (await http.post("/limit", json={"limit": "x"})).status_code == 422
        assert (await http.post("/items")).text == "nothing"
        assert (await http.post("/items", json={"name": "a"})).json() == {"name": "a", "at": None}
        assert (await http.post("/items", json={"nam": "a"})).status_code == 422


@pytest.mark.asyncio
async def test_response_types():
    async with client() as http:
        assert (await http.get("/types")).json() == {
            "t": "2026-01-02T00:00:00",
            "u": "00000000-0000-0000-0000-000000000001",
            "d": "1.5",
            "i": {"name": "a", "at": "2026-01-02T00:00:00"},
        }


class Tag(BaseMiddleware):
    def __init__(self, name: str):
        self.name = name

    async def __call__(self, request, call_next):
        response = await call_next(request)
        response.headers.append((b"x-seen", self.name.encode()))
        return response


class Auth(BaseMiddleware):
    async def __call__(self, request, call_next):
        if request.path == "/users" and "authorization" not in request.headers:
            raise HTTPException(401)
        if request.path == "/closed":
            return {"open": False}, 503
        return await call_next(request)


class AsgiTag:
    def __init__(self, app, name):
        self.app, self.name = app, name

    async def __call__(self, scope, receive, send):
        async def tagged(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message["headers"], (b"x-seen", self.name.encode())]
            await send(message)

        await self.app(scope, receive, tagged)


@pytest.mark.asyncio
async def test_middleware_styles_work_together():
    async with client((Tag("instance"),), (Tag, "class"), (AsgiTag, "asgi"), (Auth(),)) as http:
        ok = await http.get("/users", headers={"Authorization": "x"})
        assert (ok.status_code, ok.text) == (200, "users")
        # The middleware added first is the outermost, so it adds its header last
        assert ok.headers.get_list("x-seen") == ["asgi", "class", "instance"]

        denied = await http.get("/users")
        assert (denied.status_code, denied.json()) == (401, {"detail": "Unauthorized"})
        closed = await http.get("/closed")
        assert (closed.status_code, closed.json()) == (503, {"open": False})
        posted = await http.post("/limit", json={"limit": 3})
        assert posted.json() == {"limit": 3}
