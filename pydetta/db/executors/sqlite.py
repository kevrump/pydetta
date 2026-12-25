import asyncio
import os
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
    import aiosqlite
except ImportError:
    raise ImportError(
        "SQLiteExecutor requires the 'aiosqlite' package. "
        "Install with `pip install pydetta[sqlite]`."
    ) from None

from pydetta.db.sqlite import SQLitePool


@lru_cache(maxsize=1024)
def _to_qmark(sql: str) -> str:
    """Rewrite :name placeholders to ?. Cached per SQL string."""
    return replace_placeholders(sql, lambda name: "?")


class SQLiteExecutor(DBExecutor):
    """
    Async SQLite executor using aiosqlite.
    Supports RETURNING clause (SQLite 3.35+) and complex key extraction.
    """

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path

        self._pool: Optional[SQLitePool] = None
        self._pool_lock: asyncio.Lock = asyncio.Lock()
        self._write_lock: asyncio.Lock = asyncio.Lock()

    async def _ensure_pool(self):
        """Internal helper to ensure pool exists before any operation."""

        if self._pool is not None:
            return self._pool

        async with self._pool_lock:
            if self._pool is None:
                self._pool = SQLitePool(db_path=self.db_path)
                logger.info(f"SQLite pool initialized")
            return None

    async def connect(self) -> None:
        """
        No-op for the executor as the connection is managed externally.
        Used for interface compatibility.
        """
        pass

    async def begin(self) -> None:
        if current_transaction(self):
            raise RuntimeError("Transaction already active in this task.")

        await self._write_lock.acquire()
        try:
            await self._ensure_pool()
            conn = await self._pool.acquire()
        except BaseException:
            self._write_lock.release()
            raise

        try:
            await conn.execute("BEGIN IMMEDIATE")
        except BaseException:
            await run_to_completion(self._abandon_begin(conn))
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

    async def _finish_transaction(self, conn: aiosqlite.Connection, sql: str) -> None:
        try:
            await conn.execute(sql)
        finally:
            try:
                await self._pool.release(conn)
            finally:
                self._write_lock.release()

    async def _abandon_begin(self, conn: aiosqlite.Connection) -> None:
        try:
            # A cancelled BEGIN can still run on the connection's thread, so undo it.
            # This fails if BEGIN itself failed, and then there is nothing to undo.
            await self._finish_transaction(conn, "ROLLBACK")
        except aiosqlite.Error:
            pass

    async def execute_query(
            self, sql: str, params: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        state = current_transaction(self)

        if state:
            return await self._do_execute(state.conn, sql, params)

        await self._ensure_pool()

        async with self._pool.acquire() as conn:
            return await self._do_execute(conn, sql, params)

    async def _do_execute(self, conn: aiosqlite.Connection, sql: str, params: Optional[List[Dict[str, Any]]]) -> List[
        Dict[str, Any]]:
        bound_sql, bound_values_list = self._prepare(sql, params)

        p = bound_values_list[0] if bound_values_list else ()
        # One trip to the connection's thread instead of three (execute, fetch, close)
        rows = await conn.execute_fetchall(bound_sql, p)
        return [dict(r) for r in rows]

    async def execute_update(
            self,
            sql: str,
            params: Optional[List[Dict[str, Any]]] = None,
            get_generated_keys: bool = False,
            column_names: list[str] = [],
            return_type: Optional[Type] = None,
    ) -> Any:
        state = current_transaction(self)
        if state:
            return await self._do_update(state.conn, sql, params, get_generated_keys, column_names, return_type)

        await self._ensure_pool()
        async with self._pool.acquire() as conn:
            return await self._do_update(conn, sql, params, get_generated_keys, column_names, return_type)

    async def _do_update(
            self,
            conn: aiosqlite.Connection,
            sql: str,
            params: Optional[List[Dict[str, Any]]],
            get_generated_keys: bool,
            column_names: list[str],
            return_type: Optional[Type],
    ) -> Any:
        sql = self._ensure_returning(sql, get_generated_keys, column_names)
        bound_sql, bound_values_list = self._prepare(sql, params)
        p = bound_values_list[0] if bound_values_list else ()

        try:
            rows = await conn.execute_fetchall(bound_sql, p)
            if get_generated_keys:
                return self._extract_keys(rows, column_names, return_type)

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
    ) -> Any:
        state = current_transaction(self)

        if state:
            return await self._do_batch(state.conn, sql, params, get_generated_keys, column_names, return_type)

        await self._ensure_pool()
        async with self._pool.acquire() as conn:
            return await self._do_batch(conn, sql, params, get_generated_keys, column_names, return_type)

    async def _do_batch(
            self,
            conn: aiosqlite.Connection,
            sql: str,
            params: Optional[List[Dict[str, Any]]],
            get_generated_keys: bool,
            column_names: list[str],
            return_type: Optional[Type],
    ):
        sql = self._ensure_returning(sql, get_generated_keys, column_names)
        bound_sql, bound_values_list = self._prepare(sql, params)

        try:
            if get_generated_keys:
                all_rows = []
                for p_set in bound_values_list:
                    all_rows.extend(await conn.execute_fetchall(bound_sql, p_set))
                return self._extract_keys(all_rows, column_names, return_type)

            await conn.executemany(bound_sql, bound_values_list)
            return None

        except Exception:
            logger.exception(f"Failed to execute batch query: {sql}")
            raise

    def _bind_params(
            self, sql: str, params_list: List[Dict[str, Any]]
    ) -> (str, List[List[Any]]):
        if not params_list:
            return sql, []

        placeholders = find_placeholders(sql)
        # Convert :name to ? for SQLite
        bound_sql = _to_qmark(sql)

        bound_values_list = []
        for param_dict in params_list:
            try:
                bound_values_list.append([param_dict[ph] for ph in placeholders])
            except KeyError as e:
                raise ValueError(f"Missing value for SQL parameter: {e.args[0]}") from e

        return bound_sql, bound_values_list

    def _ensure_returning(
            self,
            sql: str,
            get_generated_keys: bool,
            column_names: Optional[list[str]],
    ) -> str:
        if not get_generated_keys:
            return sql

        if re.search(r"\breturning\b", sql, re.IGNORECASE):
            return sql

        if column_names:
            cols = ", ".join(column_names)
            return f"{sql} RETURNING {cols}"

        return f"{sql} RETURNING *"

    def _extract_keys(
            self,
            records: list[aiosqlite.Row],
            column_names: Optional[list[str]],
            return_type: Optional[Type],
    ) -> Any:
        """
        Ported logic from PostgresExecutor to handle complex types and Pydantic.
        """
        if not records:
            return [] if get_origin(return_type) is list else None

        if return_type is None:
            raise RuntimeError("Functions using @get_generated_keys must declare a return type")

        origin = get_origin(return_type)
        is_list = origin is list
        target_type = get_args(return_type)[0] if is_list else return_type

        def record_to_dict(r: aiosqlite.Row, cols: Optional[list[str]] = None) -> dict:
            if cols:
                return {c: r[c] for c in cols}
            return dict(r)

        def record_to_model(r: aiosqlite.Row, cols: Optional[list[str]] = None):
            data = record_to_dict(r, cols)
            return target_type(**data)

        # Handling multiple columns (Dict or Pydantic)
        if column_names:
            if is_list:
                is_target_dict = get_origin(target_type) is dict or (
                        isclass(target_type) and issubclass(target_type, dict))
                if is_target_dict:
                    return [record_to_dict(r, column_names) for r in records]
                if isclass(target_type) and issubclass(target_type, BaseModel):
                    return [record_to_model(r, column_names) for r in records]
                raise RuntimeError("Multiple returned columns require return type list[dict] or list[BaseModel]")
            else:
                r = records[0]
                is_ret_dict = get_origin(return_type) is dict or (
                        isclass(return_type) and issubclass(return_type, dict))
                if is_ret_dict:
                    return record_to_dict(r, column_names)
                if isclass(return_type) and issubclass(return_type, BaseModel):
                    return return_type(**record_to_dict(r, column_names))
                raise RuntimeError("Multiple returned columns require return type dict or BaseModel")

        # Handling single column or inferred column
        first = records[0]
        if target_type is dict:
            return [dict(r) for r in records] if is_list else dict(first)

        if isclass(target_type) and issubclass(target_type, BaseModel):
            return [target_type(**dict(r)) for r in records] if is_list else target_type(**dict(first))

        # Scalar inference
        def infer_column(rec: aiosqlite.Row):
            for col in rec.keys():
                # SQLite is loosely typed, so we check if the value can be cast or matches
                if isinstance(rec[col], target_type):
                    return col
            return rec.keys()[0]  # Fallback to first column

        column = infer_column(first)
        if is_list:
            return [r[column] for r in records]
        return first[column]

    async def start(self) -> None:
        await self._ensure_pool()

    async def stop(self) -> None:
        await self.disconnect()

    async def health_check(self) -> None:
        is_file = self.db_path not in ("", ":memory:") and not self.db_path.startswith("file:")
        if is_file and not os.path.exists(self.db_path):
            # Open connections keep working on a deleted file, but the data is lost
            raise FileNotFoundError(self.db_path)
        # Unlike SELECT 1, this reads the database file
        await self.execute_query("SELECT count(*) FROM sqlite_master")

    async def disconnect(self):
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("SQLite Pool was cleared")
