import inspect
import re
from typing import Any, Callable, Iterator

from loguru import logger

_PATH_PARAM = re.compile(r"\{([^\W\d]\w*)\}")
_REGEX_SPECIAL = frozenset(".^$*+?{}[]\\|()")


def _literal_prefix(pattern: str) -> str:
    """Return text that every path matching `pattern` is guaranteed to start with."""
    if "|" in pattern:
        return ""
    for i, char in enumerate(pattern):
        if char in _REGEX_SPECIAL:
            # A quantifier can make the character before it optional
            return pattern[: i - 1] if char in "*+?{" and i else pattern[:i]
    return pattern


def _to_regex(path: str) -> str:
    """Turn {name} into a group that matches one path segment. Regex paths stay as they are."""
    return _PATH_PARAM.sub(r"(?P<\1>[^/]+)", path)


class Route:
    """A registered route with its regex compiled once."""

    __slots__ = ("order", "method", "handler", "plan", "prefix", "_regex")

    def __init__(self, order: int, method: str, path: str, handler: Callable[..., Any]):
        pattern = _to_regex(path)
        self.prefix = _literal_prefix(pattern)
        # Fixed paths win over patterns, so /users/me is not taken by /users/{id}
        self.order = (self.prefix != pattern, order)
        self.method = method.upper()
        self.handler = handler
        self.plan = None  # Parameter plan, filled in on the first request
        self._regex = re.compile(pattern)

    def match(self, path: str) -> re.Match | None:
        return self._regex.fullmatch(path)


class Router:
    def __init__(self):
        self.routes = []
        self._indexed: list[tuple] = []
        # {prefix length: {literal prefix: routes}}
        self._index: dict[int, dict[str, list[Route]]] = {}

    def register_resource(self, resource_instance):
        prefix = getattr(resource_instance.__class__, "__pydetta_path_prefix__", "")

        for name, method in inspect.getmembers(resource_instance, predicate=inspect.ismethod):
            if hasattr(method, "__pydetta_route__"):
                http_method, sub_path = method.__pydetta_route__

                clean_sub = "/" + sub_path.lstrip("/") if sub_path != "/" else ""
                full_path = prefix + clean_sub

                if not full_path:
                    full_path = "/"

                self.routes.append((http_method, full_path, method))
                logger.debug(f"Registered {http_method} {full_path}")

    def matches(self, path: str) -> Iterator[tuple[Route, re.Match]]:
        """Yield the routes matching `path`: fixed paths first, then in registration order."""
        if len(self._indexed) != len(self.routes):
            self._build_index()

        candidates: list[Route] = []
        groups = 0
        for length, by_prefix in self._index.items():
            found = by_prefix.get(path[:length])
            if found:
                candidates = candidates + found if groups else found
                groups += 1
        if groups > 1:
            candidates = sorted(candidates, key=lambda route: route.order)

        for route in candidates:
            match = route.match(path)
            if match:
                yield route, match

    def _build_index(self) -> None:
        index: dict[int, dict[str, list[Route]]] = {}
        for order, (http_method, path, handler) in enumerate(self.routes):
            route = Route(order, http_method, path, handler)
            index.setdefault(len(route.prefix), {}).setdefault(route.prefix, []).append(route)
        for by_prefix in index.values():
            for routes in by_prefix.values():
                routes.sort(key=lambda route: route.order)
        self._index = index
        self._indexed = list(self.routes)
