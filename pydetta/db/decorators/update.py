from functools import wraps
from typing import Callable, get_type_hints

from pydetta.db.decorators.utils import discover_executor
from pydetta.db.executors.base import DBExecutor
from pydetta.db.parsing import resolve_query_params


def update(sql: str):
    sql_upper = sql.strip().upper()
    if any(sql_upper.startswith(prefix) for prefix in ["SELECT", "WITH"]):
        raise ValueError("The @update decorator only supports INSERT, UPDATE, or DELETE.")

    def decorator(func: Callable):
        hints = None

        @wraps(func)
        async def wrapper(*args, **kwargs):
            nonlocal hints
            executor = discover_executor(func.__name__, args, kwargs)

            params = resolve_query_params(func, args, kwargs)
            sql_params = {
                k: v for k, v in params.items()
                if not isinstance(v, DBExecutor)
            }
            get_generated_keys = getattr(func, "_get_generated_keys", False)
            column_names = getattr(func, "_column_names", None)

            if hints is None:
                hints = get_type_hints(func)
            return_type = hints.get("return") if get_generated_keys else None

            return await executor.execute_update(
                sql,
                params=sql_params,
                get_generated_keys=get_generated_keys,
                column_names=column_names,
                return_type=return_type,
            )

        return wrapper

    return decorator