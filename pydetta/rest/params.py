import inspect
from functools import lru_cache
from typing import Any, Callable, get_origin, get_type_hints

from pydantic import TypeAdapter

from pydetta.rest.exceptions import HTTPException
from pydetta.typing_utils import unwrap_optional


_SCALARS = (str, int, float, bool)
_type_adapter = lru_cache(maxsize=1024)(TypeAdapter)


def _cast_primitive(value: Any, target_type: Any, param_name: str) -> Any:
    if target_type in (inspect.Parameter.empty, Any, None):
        return value
    if target_type is bool and isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
        raise HTTPException(status_code=422, detail=f"Invalid boolean for '{param_name}'")
    try:
        if not isinstance(target_type, type) and get_origin(target_type) is not None:
            return _cast_generic(value, target_type, param_name)
        return target_type(value)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid value '{value}' for parameter '{param_name}'",
        ) from exc


def _cast_generic(value: Any, target_type: Any, param_name: str) -> Any:
    """Cast to a type like `int | None`, `int | str` or `list[int]`."""
    inner_type, optional = unwrap_optional(target_type)
    if optional:
        return None if value is None else _cast_primitive(value, inner_type, param_name)
    if get_origin(target_type) in (list, set, tuple, frozenset) and isinstance(value, str):
        value = [value]  # ?tag=a arrives as "a", but ?tag=a&tag=b as a list
    return _type_adapter(target_type).validate_python(value)


def _coerce_body_model(body: Any, target_type: Any, param_name: str) -> Any:
    target_type, optional = unwrap_optional(target_type)
    if optional and body is None:
        return None

    if target_type in (inspect.Parameter.empty, Any, None):
        return body

    # Pydantic v2 model_validate
    if hasattr(target_type, "model_validate") and callable(target_type.model_validate):
        try:
            return target_type.model_validate(body)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Pydantic v1 parse_obj
    if hasattr(target_type, "parse_obj") and callable(target_type.parse_obj):
        try:
            return target_type.parse_obj(body)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if isinstance(target_type, type) and isinstance(body, dict):
        try:
            return target_type(**body)
        except TypeError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid body fields for '{param_name}': {exc}",
            ) from exc

    return _cast_primitive(body, target_type, param_name)


# (name, target type, default) for each handler parameter
ParamPlan = tuple[tuple[str, Any, Any], ...]


def build_plan(handler: Callable[..., Any]) -> ParamPlan:
    """Inspect a handler's signature. This is slow, so do it once per route."""
    sig = inspect.signature(handler)
    try:
        hints = get_type_hints(handler)
    except Exception:
        hints = getattr(handler, "__annotations__", {}) or {}

    return tuple(
        (name, hints.get(name, param.annotation), param.default)
        for name, param in sig.parameters.items()
        if name not in ("self", "cls")
    )


def bind_params(
    plan: ParamPlan,
    path_params: dict[str, Any],
    body: Any = None,
    query_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the handler's keyword arguments from a plan and the request data."""
    query_params = query_params or {}
    bound_args: dict[str, Any] = {}
    body_consumed = False

    for name, target_type, default in plan:
        has_default = default is not inspect.Parameter.empty
        if name in path_params:
            bound_args[name] = _cast_primitive(path_params[name], target_type, name)
        elif name in query_params:
            bound_args[name] = _cast_primitive(query_params[name], target_type, name)
        elif body is not None and not body_consumed:
            inner_type, optional = unwrap_optional(target_type)
            is_scalar = inner_type in _SCALARS
            # If body is a dict and matches an individual named field rather than a model/dict
            if isinstance(body, dict) and name in body and is_scalar:
                bound_args[name] = _cast_primitive(body[name], target_type, name)
            elif has_default and (
                (is_scalar and isinstance(body, dict)) or (optional and body == {})
            ):
                # The field was not sent. A request without a body arrives here as {}
                bound_args[name] = default
            else:
                bound_args[name] = _coerce_body_model(body, target_type, name)
                body_consumed = True
        elif has_default:
            bound_args[name] = default
        else:
            raise HTTPException(
                status_code=422,
                detail=f"Missing required parameter '{name}'",
            )

    return bound_args


async def convert_params(
    handler: Callable[..., Any],
    path_params: dict[str, Any],
    body: Any = None,
    query_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return bind_params(build_plan(handler), path_params, body, query_params)
