from functools import wraps
from typing import Callable


def route(method: str, path: str):
    """Mark a method of a resource as the handler for an HTTP method and path."""

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            return await func(*args, **kwargs)

        # Tag the wrapper so the Router can find it
        setattr(wrapper, "__pydetta_route__", (method, path))
        return wrapper

    return decorator


def get(path: str):
    return route("GET", path)


def post(path: str):
    return route("POST", path)


def put(path: str):
    return route("PUT", path)


def patch(path: str):
    return route("PATCH", path)


def delete(path: str):
    return route("DELETE", path)
