import pytest
import uuid
from pydetta.rest.middleware.logging import LoggingMiddleware, request_id_ctx


@pytest.mark.asyncio
async def test_middleware_sets_and_cleans_request_id():
    middleware = LoggingMiddleware()
    custom_id = "test-trace-123"

    class MockRequest:
        headers = {"X-Request-ID": custom_id}

    async def next_call(request):

        assert request_id_ctx.get() == custom_id
        return "response"

    assert request_id_ctx.get() == "system"

    await middleware(MockRequest(), next_call)

    assert request_id_ctx.get() == "system"


@pytest.mark.asyncio
async def test_middleware_generates_uuid_if_header_missing():
    middleware = LoggingMiddleware()

    class MockRequest:
        headers = {}

    async def next_call(request):
        current_id = request_id_ctx.get()
        assert uuid.UUID(current_id)
        return "response"

    await middleware(MockRequest(), next_call)