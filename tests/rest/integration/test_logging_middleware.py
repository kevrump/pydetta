import httpx
import pytest

from pydetta.di import Module, Binder
from pydetta.rest import get, bind_resource, RestApplication
from pydetta.rest.middleware.logging import LoggingMiddleware


@pytest.mark.asyncio
async def test_tracing_integration_in_rest_app():
    from pydetta.rest.middleware.logging import request_id_ctx

    class TraceResource:
        @get("/trace")
        async def get_trace(self):
            return {"trace_id": request_id_ctx.get()}

    class TraceModule(Module):
        def configure(self, binder: Binder):
            bind_resource(binder, TraceResource)

    app = RestApplication()
    app.add_modules(TraceModule())
    app.add_middleware(LoggingMiddleware())
    app.initialize()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        test_id = "hubspot-style-id-123"
        response = await client.get("/trace", headers={"X-Request-ID": test_id})

        assert response.status_code == 200
        assert response.json()["trace_id"] == test_id

        response_auto = await client.get("/trace")
        generated_id = response_auto.json()["trace_id"]
        assert len(generated_id) > 0
        assert generated_id != "system"