from typing import Type, TypeVar

T = TypeVar("T")

# Metadata Keys
ATTR_SINGLETON = "__pydetta_singleton__"

def singleton(cls: Type[T]) -> Type[T]:
    """
    Marks a class as a singleton.
    The Injector will only create one instance of this class per container.
    """
    setattr(cls, ATTR_SINGLETON, True)
    return cls