import asyncio

import httpx
import pytest

from pydetta.db import DatabaseModule
from pydetta.db.executors import DBExecutor, PostgresExecutor
from pydetta.di import Injector, Managed, Module, inject, singleton
from pydetta.rest import RestApplication, bind_resource, delete, get, patch, put


def make_app(log, fail_start=False, healthy=True, fail_stop=False):
    @singleton
    class Pool(Managed):
        async def start(self):
            log.append("start pool")

        async def stop(self):
            log.append("stop pool")

    @singleton
    class Client(Managed):
        @inject
        def __init__(self, pool: Pool):
            pass

        async def start(self):
            log.append("start client")
            if fail_start:
                raise RuntimeError("no connection")

        async def stop(self):
            log.append("stop client")
            if fail_stop:
                raise RuntimeError("stop failed")

        async def health_check(self):
            if not healthy:
                raise RuntimeError("secret detail")

    class Api:
        @inject
        def __init__(self, client: Client):
            pass

        @get("/x")
        async def a(self):
            return "get"

        @put("/x")
        async def b(self, v: int):
            return f"put {v}"

        @patch("/x")
        async def c(self, v: int):
            return f"patch {v}"

        @delete("/x")
        async def d(self):
            return None

    class ApiModule(Module):
        def configure(self, binder):
            bind_resource(binder, Api)

    app = RestApplication()
    app.add_modules(ApiModule())
    app.enable_health()
    return app


async def lifespan(app):
    incoming = asyncio.Queue()
    for kind in ("startup", "shutdown"):
        incoming.put_nowait({"type": f"lifespan.{kind}"})
    sent = []

    async def send(message):
        sent.append(message["type"])

    await app({"type": "lifespan"}, incoming.get, send)
    return sent


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_stop", [False, True])
async def test_start_in_order_and_stop_in_reverse(fail_stop):
    log = []
    assert await lifespan(make_app(log, fail_stop=fail_stop)) == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert log == ["start pool", "start client", "stop client", "stop pool"]


@pytest.mark.asyncio
async def test_failed_start_stops_what_was_started():
    log = []
    assert await lifespan(make_app(log, fail_start=True)) == ["lifespan.startup.failed"]
    assert log == ["start pool", "start client", "stop client", "stop pool"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("healthy", "status", "word"), [(True, 200, "ok"), (False, 503, "failed")])
async def test_health_and_methods(healthy, status, word):
    transport = httpx.ASGITransport(app=make_app([], healthy=healthy))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        health = await http.get("/health")
        assert (health.status_code, health.json()) == (status, {"status": word, "checks": {"Client": word}})
        assert (await http.put("/x", json={"v": 1})).text == "put 1"
        assert (await http.patch("/x", json={"v": 2})).text == "patch 2"
        assert (await http.delete("/x")).status_code == 204
        assert (await http.post("/x")).status_code == 405


def test_database_module_picks_the_executor():
    def executor(url):
        injector = Injector([DatabaseModule(url)])
        assert injector.get(DBExecutor) is injector.get(DBExecutor)
        return injector.get(DBExecutor)

    assert executor("sqlite:///a/b.db").db_path == "a/b.db"
    assert executor("sqlite:////abs.db").db_path == "/abs.db"
    assert executor("sqlite:///:memory:").db_path == ":memory:"
    assert isinstance(executor("postgresql://localhost/x"), PostgresExecutor)
    with pytest.raises(ValueError, match="mysql") as error:
        DatabaseModule("mysql://user:secret@host/db")
    assert "secret" not in str(error.value)
