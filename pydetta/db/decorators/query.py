import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import wraps
from inspect import isclass
from typing import Callable, get_type_hints, get_origin, get_args
from uuid import UUID

from pydantic import BaseModel, TypeAdapter

from pydetta.db.executors.base import DBExecutor
from pydetta.db.parsing import resolve_query_params
from pydetta.db.decorators.utils import discover_executor
from pydetta.typing_utils import unwrap_optional

SCALAR_TYPES = (int, float, str, bool, bytes, datetime, date, time, timedelta, Decimal, UUID)


def _rows_to_models(adapter: TypeAdapter, model: type[BaseModel], rows: list[dict]) -> list:
    """Validate all rows in one call. On failure, go row by row for the usual error."""
    try:
        return adapter.validate_python(rows)
    except Exception:
        return [model(**row) for row in rows]


def query(sql: str):
    """
    Decorator to execute a read-only SQL query using the discovered DI executor.
    Supports mapping to Pydantic models, to single values such as int (the first column),
    or returning raw dicts.
    """
    sql_clean = sql.strip().lower()
    if not re.match(r"^(--.*\n\s*)*(select|with)\b", sql_clean, re.IGNORECASE):
        raise ValueError("@query can only be used with SELECT statements.")

    def decorator(func: Callable):
        hints = get_type_hints(func)
        # `-> User | None` maps like `-> User`, which already gives None for no rows
        return_type, _ = unwrap_optional(hints.get("return"))
        inner = get_args(return_type)[0] if get_origin(return_type) is list and get_args(return_type) else return_type
        scalar = TypeAdapter(inner) if inner in SCALAR_TYPES else None
        list_adapter = None

        @wraps(func)
        async def wrapper(*args, **kwargs):
            nonlocal list_adapter
            executor = discover_executor(func.__name__, args, kwargs)

            params = resolve_query_params(func, args, kwargs)

            sql_params = {k: v for k, v in params.items() if not isinstance(v, DBExecutor)}

            rows = await executor.execute_query(sql, params=sql_params)

            if not return_type:
                return rows

            origin = get_origin(return_type)

            if scalar:
                values = [next(iter(row.values())) for row in (rows if origin is list else rows[:1])]
                values = [None if v is None else scalar.validate_python(v) for v in values]
                return values if origin is list else (values[0] if values else None)

            if origin is list:
                inner_type = get_args(return_type)[0]
                if isclass(inner_type) and issubclass(inner_type, BaseModel):
                    if inner_type.__init__ is not BaseModel.__init__:
                        return [inner_type(**row) for row in rows]
                    if list_adapter is None:
                        list_adapter = TypeAdapter(return_type)
                    return _rows_to_models(list_adapter, inner_type, rows)
                return rows

            if isclass(return_type) and issubclass(return_type, BaseModel):
                return return_type(**rows[0]) if rows else None

            return rows

        return wrapper

    return decorator