from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydetta.rest.exceptions import HTTPException
from pydetta.rest.responses import serialize_error, serialize_response


class Headers(Mapping[str, str]):
    """Request headers. Names are case-insensitive."""

    def __init__(self, raw: list[tuple[bytes, bytes]]):
        self._values = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in raw}

    def __getitem__(self, name: str) -> str:
        return self._values[name.lower()]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


class Request:
    """The request a middleware receives."""

    def __init__(self, scope: dict[str, Any], receive: Any):
        self.scope = scope
        self.receive = receive
        self.method: str = scope["method"]
        self.path: str = scope["path"]
        self.headers = Headers(scope.get("headers", []))


@dataclass
class Response:
    """The response `call_next` returns. A middleware may change it."""

    status_code: int = 200
    headers: list[tuple[bytes, bytes]] = field(default_factory=list)
    body: bytes = b""


class BaseMiddleware(ABC):
    """
    Wraps every request.

    Return the response of `await call_next(request)`, or return something else to
    answer the request yourself: a Response, or anything a handler may return.
    """

    @abstractmethod
    async def __call__(self, request, call_next):
        raise NotImplementedError("Need to implement __call__ for middleware classes")


class MiddlewareAdapter:
    """Lets a BaseMiddleware take part in the ASGI stack."""

    def __init__(self, app: Callable[..., Awaitable[None]], middleware: BaseMiddleware):
        self.app = app
        self.middleware = middleware

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        async def call_next(request: Request) -> Response:
            response = Response()

            async def capture(message: dict[str, Any]) -> None:
                if message["type"] == "http.response.start":
                    response.status_code = message["status"]
                    response.headers = list(message.get("headers", []))
                elif message["type"] == "http.response.body":
                    response.body += message.get("body", b"")

            await self.app(request.scope, request.receive, capture)
            return response

        try:
            result = await self.middleware(Request(scope, receive), call_next)
        except HTTPException as exc:
            result = Response(*serialize_error(exc))
        if not isinstance(result, Response):
            result = Response(*serialize_response(result))

        await send({
            "type": "http.response.start",
            "status": result.status_code,
            "headers": result.headers,
        })
        await send({"type": "http.response.body", "body": result.body, "more_body": False})
