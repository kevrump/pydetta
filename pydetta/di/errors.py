from typing import Any, List, Type


class CircularDependencyError(Exception):
    def __init__(self, path: List[Type]):
        path_str = " -> ".join([cls.__name__ for cls in path])
        super().__init__(f"Circular dependency detected: {path_str}")


class DuplicateBindingError(Exception):
    def __init__(self, module_type: Type, key: Any):
        super().__init__(
            f"{module_type.__name__} is installed twice with different settings, "
            f"and both copies bind {getattr(key, '__name__', key)}. "
            "If the copies are really the same, define __eq__ on the module."
        )
