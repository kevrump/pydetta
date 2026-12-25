import asyncio
from abc import abstractmethod
from collections.abc import Mapping, Sequence
from contextlib import asynccontextmanager
from functools import lru_cache
from inspect import isclass
from typing import Any, AsyncIterator, Optional, get_args, get_origin

from loguru import logger
from pydantic import BaseModel

from pydetta.db.executors.base import DBExecutor, find_placeholders, replace_placeholders, returns_rows
from pydetta.db.transaction import (
    current_transaction,
    end_transaction,
    run_to_completion,
    start_transaction,
)


@lru_cache(maxsize=1024)
def _bind(executor_type: type["PooledExecutor"], sql: str) -> tuple[str, tuple[str, ...]]:
    """Return `sql` in the driver's syntax, and the parameter name for each value to pass."""
    names = find_placeholders(sql)
    if not executor_type.numbered_placeholders:
        numbers = iter(range(1, len(names) + 1))
        return replace_placeholders(sql, lambda name: executor_type.placeholder(next(numbers))), names
    names = tuple(dict.fromkeys(names))
    numbered = {name: executor_type.placeholder(i) for i, name in enumerate(names, start=1)}
    return replace_placeholders(sql, numbered.__getitem__), names


class PooledExecutor(DBExecutor):
    """
    Base class for adding a database.

    It handles transactions, parameters, generated keys and the pool's lifecycle. A
    subclass only says how to open a pool, take a connection from it and run a statement.
    Test it with `pydetta.testing.check_executor`.
    """

    # Whether a name used twice can share one placeholder, like $1 in Postgres
    numbered_placeholders = False
    # Set to False if the database has no INSERT ... RETURNING
    supports_returning = True
    # Set to True if only one transaction may be open at a time
    single_transaction = False
    begin_statement = "BEGIN"

    def __init__(self) -> None:
        self._pool: Any = None
        self._pool_lock = asyncio.Lock()
        self._transaction_lock = asyncio.Lock() if self.single_transaction else None

    # ---- What a database has to provide

    @abstractmethod
    async def open_pool(self) -> Any:
        """Create the connection pool. Called once, before the first statement."""

    @abstractmethod
    async def close_pool(self, pool: Any) -> None:
        """Close the pool and its connections."""

    @abstractmethod
    async def acquire(self, pool: Any) -> Any:
        """Take a connection from the pool. Wait if all are in use."""

    @abstractmethod
    async def release(self, pool: Any, conn: Any) -> None:
        """Give a connection back."""

    @abstractmethod
    async def run(self, conn: Any, sql: str, values: Sequence[Any]) -> Sequence[Mapping[str, Any]]:
        """
        Run one statement and return its rows, or an empty list if it has none.

        Outside a transaction, the statement must be committed right away.
        """

    @staticmethod
    def placeholder(number: int) -> str:
        """Return the driver's placeholder for a value. `number` starts at 1."""
        return "?"

    # ---- What a database may do better

    async def run_many(
        self, conn: Any, sql: str, rows: Sequence[Sequence[Any]], returning: bool
    ) -> Sequence[Mapping[str, Any]]:
        """Run one statement for many rows. Return the resulting rows if `returning` is set."""
        results: list[Mapping[str, Any]] = []
        for values in rows:
            results.extend(await self.run(conn, sql, values))
        return results

    async def command(self, conn: Any, sql: str) -> None:
        """Run BEGIN, COMMIT or ROLLBACK."""
        await self.run(conn, sql, ())

    # ---- Pool

    async def _ensure_pool(self) -> Any:
        if self._pool is None:
            async with self._pool_lock:
                if self._pool is None:
                    self._pool = await self.open_pool()
                    logger.info(f"{type(self).__name__} pool opened")
        return self._pool

    async def start(self) -> None:
        await self._ensure_pool()

    async def stop(self) -> None:
        await self.disconnect()

    async def disconnect(self) -> None:
        if self._pool is not None:
            pool, self._pool = self._pool, None
            await self.close_pool(pool)
            logger.info(f"{type(self).__name__} pool closed")

    @asynccontextmanager
    async def _connection(self) -> AsyncIterator[Any]:
        """Yield the connection of the current transaction, or one from the pool."""
        state = current_transaction(self)
        if state:
            yield state.conn
            return
        pool = await self._ensure_pool()
        conn = await self.acquire(pool)
        try:
            yield conn
        finally:
            await self.release(pool, conn)

    # ---- Transactions

    async def begin(self) -> None:
        if current_transaction(self):
            raise RuntimeError("Transaction already active in this task.")

        if self._transaction_lock:
            await self._transaction_lock.acquire()
        try:
            conn = await self.acquire(await self._ensure_pool())
        except BaseException:
            if self._transaction_lock:
                self._transaction_lock.release()
            raise

        try:
            await self.command(conn, self.begin_statement)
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

    async def _finish_transaction(self, conn: Any, sql: str) -> None:
        try:
            await self.command(conn, sql)
        finally:
            try:
                await self.release(self._pool, conn)
            finally:
                if self._transaction_lock:
                    self._transaction_lock.release()

    async def _abandon_begin(self, conn: Any) -> None:
        try:
            # A cancelled BEGIN may still have reached the database, so undo it.
            # This fails if BEGIN itself failed, and then there is nothing to undo.
            await self._finish_transaction(conn, "ROLLBACK")
        except Exception as exc:
            logger.debug(f"Nothing to roll back: {exc}")

    # ---- Statements

    async def execute_query(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        async with self._connection() as conn:
            bound_sql, values = self._prepare(sql, params)
            return [dict(row) for row in await self.run(conn, bound_sql, values[0] if values else ())]

    async def execute_update(
        self,
        sql: str,
        params: Any = None,
        get_generated_keys: bool = False,
        column_names: Optional[list[str]] = None,
        return_type: Optional[type] = None,
    ) -> Any:
        async with self._connection() as conn:
            sql = self._ensure_returning(sql, get_generated_keys, column_names)
            bound_sql, values = self._prepare(sql, params)
            try:
                rows = await self.run(conn, bound_sql, values[0] if values else ())
                return self._extract_keys(rows, column_names, return_type) if get_generated_keys else None
            except Exception:
                logger.exception(f"Failed to execute update: {sql}")
                raise

    async def execute_batch(
        self,
        sql: str,
        params: list[dict[str, Any]],
        get_generated_keys: bool = False,
        column_names: Optional[list[str]] = None,
        return_type: Optional[type] = None,
    ) -> Any:
        async with self._connection() as conn:
            sql = self._ensure_returning(sql, get_generated_keys, column_names)
            bound_sql, values = self._prepare(sql, params)
            try:
                rows = await self.run_many(conn, bound_sql, values, get_generated_keys)
                return self._extract_keys(rows, column_names, return_type) if get_generated_keys else None
            except Exception:
                logger.exception(f"Failed to execute batch query: {sql}")
                raise

    def _bind_params(self, sql: str, params_list: list[dict[str, Any]]) -> tuple[str, list[list[Any]]]:
        if not params_list:
            return sql, []
        bound_sql, names = _bind(type(self), sql)
        try:
            return bound_sql, [[params[name] for name in names] for params in params_list]
        except KeyError as e:
            raise ValueError(f"Missing value for SQL parameter: {e.args[0]}") from e

    # ---- Generated keys

    def _ensure_returning(self, sql: str, get_generated_keys: bool, column_names: Optional[list[str]]) -> str:
        if not get_generated_keys:
            return sql
        if not self.supports_returning:
            raise NotImplementedError(f"{type(self).__name__} does not support @get_generated_keys.")
        if returns_rows(sql):
            return sql
        return f"{sql} RETURNING {', '.join(column_names) if column_names else '*'}"

    def _no_keys(self, return_type: Any) -> Any:
        """The result if a statement with generated keys changed no rows."""
        return [] if get_origin(return_type) is list else None

    def _guess_key_column(self, row: Mapping[str, Any], target_type: type) -> str:
        """The column to return if none has the declared type."""
        return next(iter(row))

    def _extract_keys(
        self, records: Sequence[Mapping[str, Any]], column_names: Optional[list[str]], return_type: Any
    ) -> Any:
        """Turn the returned rows into what the method declares: keys, dicts or models."""
        if not records:
            return self._no_keys(return_type)
        if return_type is None:
            raise RuntimeError("Functions using @get_generated_keys must declare a return type")

        is_list = get_origin(return_type) is list
        target_type = get_args(return_type)[0] if is_list else return_type
        rows = [dict(record) for record in (records if is_list else records[:1])]
        if column_names:
            rows = [{name: row[name] for name in column_names} for row in rows]

        if get_origin(target_type) is dict or (isclass(target_type) and issubclass(target_type, dict)):
            result = rows
        elif isclass(target_type) and issubclass(target_type, BaseModel):
            result = [target_type(**row) for row in rows]
        elif column_names:
            raise RuntimeError("Multiple returned columns require return type dict or BaseModel")
        else:
            matching = (name for name, value in rows[0].items() if isinstance(value, target_type))
            column = next(matching, None) or self._guess_key_column(rows[0], target_type)
            result = [row[column] for row in rows]
        return result if is_list else result[0]
