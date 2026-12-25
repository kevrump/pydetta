from functools import wraps
from itertools import islice
from typing import get_type_hints

from pydantic import BaseModel

from pydetta.db.decorators.utils import discover_executor
from pydetta.db.executors.base import DBExecutor
from pydetta.db.parsing import resolve_query_params


def batch(sql: str):
    DEFAULT_CHUNK_SIZE = 50

    def decorator(func):
        hints = get_type_hints(func)
        return_type = hints.get("return")

        @wraps(func)
        async def wrapper(*args, **kwargs):
            executor = discover_executor(func.__name__, args, kwargs)

            params = resolve_query_params(func, args, kwargs)

            iterable_keys = [
                k for k, v in params.items() if isinstance(v, (list, tuple))
            ]
            if not iterable_keys:
                raise ValueError("@batch requires at least one iterable parameter")

            iterable_key = iterable_keys[0]
            items = params[iterable_key]

            extra_params = {k: v for k, v in params.items() if k != iterable_key and not isinstance(v, DBExecutor)}

            chunk_size = getattr(func, "_batch_chunk_size", DEFAULT_CHUNK_SIZE)
            get_generated_keys = getattr(func, "_get_generated_keys", False)
            column_names = getattr(func, "_column_names", None)

            batch_return_type = return_type if get_generated_keys else None

            it = iter(items)
            final_response = [] if get_generated_keys else None

            while True:
                chunk = list(islice(it, chunk_size))
                if not chunk:
                    break

                flat_chunk = []
                for item in chunk:
                    item_data = item.model_dump() if isinstance(item, BaseModel) else item
                    if not isinstance(item_data, dict):
                        raise ValueError("Batch items must be dict or Pydantic BaseModel")

                    if extra_params:
                        item_data = {**item_data, **extra_params}

                    flat_chunk.append(item_data)

                result = await executor.execute_batch(
                    sql,
                    params=flat_chunk,
                    get_generated_keys=get_generated_keys,
                    column_names=column_names,
                    return_type=batch_return_type,
                )

                if get_generated_keys and result:
                    final_response.extend(result)

            return final_response

        return wrapper

    return decorator