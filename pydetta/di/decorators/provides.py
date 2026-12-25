from typing import Callable, TypeVar

T = TypeVar("T")
ATTR_PROVIDES = "__pydetta_provides__"


def provides(func: Callable[..., T]) -> Callable[..., T]:
    """Marks a module method as a provider for its return type."""
    setattr(func, ATTR_PROVIDES, True)
    return func
