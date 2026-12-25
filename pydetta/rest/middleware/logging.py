from contextvars import ContextVar

import uuid

from pydetta.rest.middleware.base import BaseMiddleware

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="system")


class LoggingMiddleware(BaseMiddleware):

    async def __call__(self, request, call_next):
        trace_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        token = request_id_ctx.set(trace_id)

        try:
            response = await call_next(request)
            return response
        finally:
            request_id_ctx.reset(token)
