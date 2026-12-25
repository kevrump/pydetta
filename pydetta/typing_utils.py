from types import UnionType
from typing import Any, Union, get_args, get_origin


def unwrap_optional(target_type: Any) -> tuple[Any, bool]:
    """Return (X, True) for `X | None`, and (target_type, False) for anything else."""
    if isinstance(target_type, type) or get_origin(target_type) not in (Union, UnionType):
        return target_type, False
    members = get_args(target_type)
    others = tuple(m for m in members if m is not type(None))
    if len(others) == len(members):
        return target_type, False
    return Union[others], True
