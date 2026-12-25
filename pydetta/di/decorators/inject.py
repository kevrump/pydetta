import functools
import inspect
from typing import TypeVar, Callable

T = TypeVar("T")

ATTR_INJECT = "__pydetta_inject__"


def inject(func: Callable) -> Callable:
    """
    Marks a constructor or method for dependency injection.
    It inspects the signature to identify required types.
    """
    # We capture the signature once at definition time
    sig = inspect.signature(func)
    # Filter out 'self' and store parameters with their type hints
    params = {
        name: param.annotation
        for name, param in sig.parameters.items()
        if name != "self" and param.annotation is not inspect.Signature.empty
    }
    setattr(func, ATTR_INJECT, params)

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper
