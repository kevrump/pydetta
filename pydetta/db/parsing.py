from typing import Any, Dict, Tuple

from pydantic import BaseModel


def resolve_query_params(
    func, args: Tuple[Any], kwargs: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Converts function arguments into a flat dictionary for SQL execution.
    Pydantic models are expanded into their .dict() values.

    Args:
        func: The wrapped function.
        args: Positional arguments.
        kwargs: Keyword arguments.

    Returns:
        Flat dictionary of parameters suitable for SQL queries.
    """
    # Map positional args to function parameter names
    func_params = func.__code__.co_varnames[: func.__code__.co_argcount]
    param_dict = dict(zip(func_params, args))

    # Merge kwargs
    param_dict.update(kwargs)

    # Expand Pydantic models
    resolved = {}
    for k, v in param_dict.items():
        if isinstance(v, BaseModel):
            resolved.update(v.model_dump())
        elif isinstance(v, dict):
            resolved.update(v)
        else:
            resolved[k] = v

    return resolved
