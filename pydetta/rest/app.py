import asyncio
import inspect
from typing import Any, Callable
from urllib.parse import parse_qs

from loguru import logger

from pydetta.di import Injector, Managed
from pydetta.rest.body import parse_body
from pydetta.rest.exceptions import HTTPException
from pydetta.rest.middleware.base import BaseMiddleware, MiddlewareAdapter
from pydetta.rest.params import bind_params, build_plan
from pydetta.rest.responses import serialize_error, serialize_response
from pydetta.rest.router import Route, Router

HEALTH_CHECK_TIMEOUT = 5.0  # Seconds
BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RestApplication:
    def __init__(self) -> None:
        self.router = Router()
        self.injector: Injector | None = None
        self.modules: list[Any] = []
        self.middleware_definitions: list[tuple[type, tuple[Any, ...], dict[str, Any]]] = []
        self.app_stack: Callable | None = None

    def add_middleware(self, middleware: type | BaseMiddleware, *args: Any, **kwargs: Any) -> None:
        """
        Register a middleware. The one added first runs first.

        Pass a BaseMiddleware (an instance, or the class and its arguments), or an
        ASGI middleware class, which is called with the app and then its arguments.
        """
        if isinstance(middleware, type) and issubclass(middleware, BaseMiddleware):
            middleware, args, kwargs = middleware(*args, **kwargs), (), {}
        if isinstance(middleware, BaseMiddleware):
            if args or kwargs:
                raise TypeError("Pass arguments with the middleware class, not with an instance.")
            middleware, args = MiddlewareAdapter, (middleware,)
        self.middleware_definitions.append((middleware, args, kwargs))

    def add_modules(self, *modules: Any) -> None:
        """Allow the user to register DI modules."""
        self.modules.extend(modules)

    def enable_health(self, path: str = "/health") -> None:
        """Add a route that answers 200 if all health checks pass, and 503 if not."""
        self.router.routes.append(("GET", path, self._health))

    def initialize(self) -> None:
        self.injector = Injector(self.modules)

        for cls in self.injector._binder.mappings.keys():
            if getattr(cls, "__pydetta_resource__", False):
                instance = self.injector.get(cls)
                self.router.register_resource(instance)

        stack: Callable = self._core_asgi_handler
        for middleware_class, args, kwargs in reversed(self.middleware_definitions):
            stack = middleware_class(stack, *args, **kwargs)
        self.app_stack = stack

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "lifespan":
            await self._handle_lifespan(scope, receive, send)
            return

        if scope["type"] != "http":
            return

        if self.app_stack is None:
            self.initialize()

        assert self.app_stack is not None
        await self.app_stack(scope, receive, send)

    async def _core_asgi_handler(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = scope["path"]
        method = scope["method"].upper()

        try:
            matched_route: Route | None = None
            path_params: dict[str, str] = {}
            path_matched_different_method = False

            for route, match in self.router.matches(path):
                if route.method == method:
                    matched_route = route
                    path_params = match.groupdict()
                    break
                path_matched_different_method = True

            if matched_route is None:
                if path_matched_different_method:
                    raise HTTPException(status_code=405, detail="Method Not Allowed")
                raise HTTPException(status_code=404, detail="Not Found")

            body: Any = None
            replay_receive = receive
            if method in BODY_METHODS:
                body, replay_receive = await parse_body(scope, receive)

            query_params: dict[str, Any] = {}
            raw_query = scope.get("query_string", b"")
            if raw_query:
                parsed_query = parse_qs(raw_query.decode("latin-1"), keep_blank_values=True)
                query_params = {
                    k: v[0] if len(v) == 1 else v for k, v in parsed_query.items()
                }

            if matched_route.plan is None:
                matched_route.plan = build_plan(matched_route.handler)
            final_args = bind_params(matched_route.plan, path_params, body, query_params)

            result = matched_route.handler(**final_args)
            if inspect.isawaitable(result):
                result = await result

            status_code, headers, raw_body = serialize_response(result)
            await send({
                "type": "http.response.start",
                "status": status_code,
                "headers": headers,
            })
            await send({
                "type": "http.response.body",
                "body": raw_body,
                "more_body": False,
            })

        except HTTPException as exc:
            status_code, headers, raw_body = serialize_error(exc)
            await send({
                "type": "http.response.start",
                "status": status_code,
                "headers": headers,
            })
            await send({
                "type": "http.response.body",
                "body": raw_body,
                "more_body": False,
            })

    async def _handle_lifespan(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                try:
                    if self.app_stack is None:
                        self.initialize()
                    await self._start()
                except Exception as exc:
                    logger.exception("The application could not start")
                    await send({"type": "lifespan.startup.failed", "message": str(exc)})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await self._stop(self.injector.managed())
                await send({"type": "lifespan.shutdown.complete"})
                return

    async def _start(self) -> None:
        managed = self.injector.managed()
        for i, item in enumerate(managed):
            try:
                await item.start()
            except BaseException:
                await self._stop(managed[: i + 1])
                raise

    async def _stop(self, managed: list[Managed]) -> None:
        for item in reversed(managed):
            try:
                await item.stop()
            except Exception:
                logger.exception(f"Could not stop {type(item).__name__}")

    async def _health(self) -> tuple[dict[str, Any], int]:
        async def check(item: Managed) -> bool:
            try:
                await asyncio.wait_for(item.health_check(), HEALTH_CHECK_TIMEOUT)
                return True
            except Exception:
                logger.exception(f"Health check of {type(item).__name__} failed")
                return False

        managed = [m for m in self.injector.managed() if type(m).health_check is not Managed.health_check]
        passed = await asyncio.gather(*map(check, managed))

        checks: dict[str, str] = {}
        for item, ok in zip(managed, passed):
            name, number = type(item).__name__, 2
            while name in checks:
                name, number = f"{type(item).__name__} {number}", number + 1
            checks[name] = "ok" if ok else "failed"
        status = "ok" if all(passed) else "failed"
        return {"status": status, "checks": checks}, 200 if all(passed) else 503
