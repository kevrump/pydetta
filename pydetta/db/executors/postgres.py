import asyncio
import re
from functools import lru_cache
from inspect import isclass
from typing import Any, Dict, List, Optional, Type, get_args, get_origin

from loguru import logger
from pydantic import BaseModel

from pydetta.db.executors.base import DBExecutor, find_placeholders, replace_placeholders
from pydetta.db.transaction import (
    current_transaction,
    end_transaction,
    run_to_completion,
    start_transaction,
)

try:
    import asyncpg
    from asyncpg import Record
except ImportError:
    raise ImportError(
        "PostgresExecutor requires the 'asyncpg' package. "
        "Install with `pip install pydetta[postgres]`."
    ) from None


@lru_cache(maxsize=1024)
def _to_positional(sql: str) -> tuple[str, tuple[str, ...]]:
    """
    Rewrite :name placeholders to $1, $2... and return the names in that order.
    A name that is used twice keeps the same number. Cached per SQL string.
    """
    names = tuple(dict.fromkeys(find_placeholders(sql)))
    numbers = {name: f"${i}" for i, name in enumerate(names, start=1)}
    return replace_placeholders(sql, numbers.__getitem__), names


class PostgresExecutor(DBExecutor):
    def __init__(self, dsn: str):  # Change: accept DSN string instead of Pool
        self.dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None
        self._pool_lock: asyncio.Lock = asyncio.Lock()

    async def _ensure_pool(self):
        """Internal helper to ensure pool exists before any operation."""

        if self._pool is not None:
            return self._pool

        async with self._pool_lock:
            if self._pool is None:
                self._pool = await asyncpg.create_pool(self.dsn)
                logger.info("Postgres pool initialized")

    async def begin(self) -> None:
        if current_transaction(self):
            raise RuntimeError("Transaction already active in this task.")

        await self._ensure_pool()
        conn = await self._pool.acquire()
        try:
            await conn.execute("BEGIN")
        except BaseException:
            await run_to_completion(self._pool.release(conn))
            raise
        start_transaction(self, conn)

    async def commit(self) -> None:
        state = end_transaction(self)
        if not state:
            raise RuntimeError("No active transaction to commit.")
        await run_to_completion(self._finish_transaction(state.conn, "COMMIT"))

    async def rollback(self) -> None:
        state = end_transaction(self)
        if state:
            await run_to_completion(self._finish_transaction(state.conn, "ROLLBACK"))

    async def _finish_transaction(self, conn: asyncpg.Connection, sql: str) -> None:
        try:
            await conn.execute(sql)
        finally:
            await self._pool.release(conn)

    async def execute_query(
            self, sql: str, params: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:

        state = current_transaction(self)

        if state:
            return await self._do_execute(state.conn, sql, params)

        await self._ensure_pool()

        async with self._pool.acquire() as conn:
            return await self._do_execute(conn, sql, params)

    async def _do_execute(self, conn: asyncpg.Connection, sql: str, params: Optional[List[Dict[str, Any]]] = None) -> \
            List[Dict[str, Any]]:
        bound_sql, bound_values_list = self._prepare(sql, params)
        if not bound_values_list:
            result = await conn.fetch(sql)
        else:
            result = await conn.fetch(bound_sql, *bound_values_list[0])
        return [dict(r) for r in result]

    async def execute_update(
            self,
            sql: str,
            params: Optional[List[Dict[str, Any]]] = None,
            get_generated_keys: bool = False,
            column_names: list[str] = [],
            return_type: Optional[Type] = None,
    ) -> Optional[int]:

        state = current_transaction(self)
        if state:
            return await self._do_update(state.conn, sql, params, get_generated_keys, column_names, return_type)

        await self._ensure_pool()

        async with self._pool.acquire() as conn:
            return await self._do_update(conn, sql, params, get_generated_keys, column_names, return_type)

    async def _do_update(
            self,
            conn: asyncpg.Connection,
            sql: str,
            params: Optional[List[Dict[str, Any]]],
            get_generated_keys: bool,
            column_names: list[str],
            return_type: Optional[Type],
    ) -> Any:
        sql = self._ensure_returning(sql, get_generated_keys, column_names)
        bound_sql, bound_values_list = self._prepare(sql, params)

        try:
            if not bound_values_list:
                result = await conn.fetch(sql)
            else:
                result = await conn.fetch(bound_sql, *bound_values_list[0])

            if get_generated_keys:
                return self._extract_keys(result, column_names, return_type)

            return None
        except Exception:
            logger.exception(f"Failed to execute update: {sql}")
            raise

    async def execute_batch(
            self,
            sql: str,
            params: List[Dict[str, Any]],
            get_generated_keys: bool = False,
            column_names: list[str] = [],
            return_type: Optional[Type] = None,
    ) -> Optional[List[int]]:

        state = current_transaction(self)

        if state:
            return await self._do_batch(state.conn, sql, params, get_generated_keys, column_names, return_type)

        await self._ensure_pool()

        async with self._pool.acquire() as conn:
            return await self._do_batch(conn, sql, params, get_generated_keys, column_names, return_type)

    async def _do_batch(
            self,
            conn: asyncpg.Connection,
            sql: str,
            params: Optional[List[Dict[str, Any]]],
            get_generated_keys: bool,
            column_names: list[str],
            return_type: Optional[Type],
    ):
        sql = self._ensure_returning(sql, get_generated_keys, column_names)
        bound_sql, bound_values_list = self._prepare(sql, params)

        try:
            stmt = await conn.prepare(bound_sql)
            result = await stmt.fetchmany(bound_values_list)

            if get_generated_keys:
                return self._extract_keys(result, column_names, return_type)

            return None

        except Exception:
            logger.exception(f"Failed to execute batch query: {sql}")
            raise

    def _bind_params(
            self, sql: str, params_list: List[Dict[str, Any]]
    ) -> (str, List[List[Any]]):
        """
        Replace :param placeholders with $1, $2... for Postgres and
        return a list of values for each param dict.
        """
        if not params_list:
            return sql, []

        bound_sql, placeholders = _to_positional(sql)

        bound_values_list = []
        for param_dict in params_list:
            try:
                bound_values_list.append([param_dict[ph] for ph in placeholders])
            except KeyError as e:
                raise ValueError(f"Missing value for SQL parameter: {e.args[0]}") from e

        return bound_sql, bound_values_list

    def _extract_keys(
            self,
            records: list[Record],
            column_names: Optional[list[str]],
            return_type: Optional[Type],
    ) -> Any:
        if not records:
            raise RuntimeError("Expected statement to return values but got none")

        if return_type is None:
            raise RuntimeError(
                "Functions using @get_generated_keys must declare a return type"
            )

        origin = get_origin(return_type)
        is_list = origin is list
        is_dict = origin is dict
        target_type = get_args(return_type)[0] if is_list else return_type

        def record_to_dict(r: Record, cols: Optional[list[str]] = None) -> dict:
            if cols:
                return {c: r[c] for c in cols}
            return dict(r)

        def record_to_model(r: Record, cols: Optional[list[str]] = None):
            data = record_to_dict(r, cols)
            return target_type(**data)

        if column_names:
            if is_list:
                is_dict = get_origin(target_type)
                if is_dict or (isclass(target_type) and issubclass(target_type, dict)):
                    return [record_to_dict(r, column_names) for r in records]
                if issubclass(target_type, BaseModel):
                    return [record_to_model(r, column_names) for r in records]

                raise RuntimeError(
                    "Multiple returned columns require return type dict or BaseModel"
                )
            else:

                r = records[0]

                if is_dict or (isclass(return_type) and issubclass(return_type, dict)):
                    return record_to_dict(r, column_names)

                if isclass(return_type) and issubclass(return_type, BaseModel):
                    return return_type(**record_to_dict(r, column_names))

                raise RuntimeError(
                    "Multiple returned columns require return type dict or BaseModel"
                )

        first = records[0]

        if target_type is dict:
            return [dict(r) for r in records] if is_list else dict(first)

        if issubclass(target_type, BaseModel):
            return (
                [target_type(**dict(r)) for r in records]
                if is_list
                else target_type(**dict(first))
            )

        def infer_column(rec: Record):
            for col, value in rec.items():
                if isinstance(value, target_type):
                    return col
            raise RuntimeError(
                f"Could not infer generated key column for return type {target_type}"
            )

        column = infer_column(first)

        if is_list:
            return [r[column] for r in records]

        return first[column]

    def _ensure_returning(
            self,
            sql: str,
            get_generated_keys: bool,
            column_names: Optional[tuple[str, ...]],
    ) -> str:
        if not get_generated_keys:
            return sql

        # Already has RETURNING
        if re.search(r"\breturning\b", sql, re.IGNORECASE):
            return sql

        if column_names:
            cols = ", ".join(column_names)
            return f"{sql} RETURNING {cols}"

        return f"{sql} RETURNING *"


    async def start(self) -> None:
        await self._ensure_pool()

    async def stop(self) -> None:
        await self.disconnect()

    async def disconnect(self):
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("Postgres executor pool cleared")
