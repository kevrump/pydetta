import re
from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any, Callable, Optional

from pydetta.di.lifecycle import Managed


# Text that can contain a colon without being a placeholder comes first, so it is skipped
_SQL_TOKEN = re.compile(
    r"""
      \b[eE]'(?:[^'\\]|\\.|'')*'         # Postgres E'...' string
    | '(?:[^']|'')*'                      # string
    | "(?:[^"]|"")*"                      # quoted identifier
    | (?<!\w)\$(?P<tag>\w*)\$.*?\$(?P=tag)\$  # Postgres $$...$$ string
    | --[^\n]*                            # line comment
    | /\*.*?\*/                           # block comment
    | (?<![\w:]):(?P<name>[^\W\d]\w*)     # :name, but not ::type or [1:2]
    """,
    re.VERBOSE | re.DOTALL,
)


@lru_cache(maxsize=1024)
def find_placeholders(sql: str) -> tuple[str, ...]:
    """Return the :name placeholders in `sql`, in order. Cached per SQL string."""
    return tuple(m["name"] for m in _SQL_TOKEN.finditer(sql) if m["name"])


def replace_placeholders(sql: str, replacement: Callable[[str], str]) -> str:
    """Replace each :name placeholder in `sql` with `replacement(name)`."""
    return _SQL_TOKEN.sub(lambda m: replacement(m["name"]) if m["name"] else m[0], sql)


def returns_rows(sql: str) -> bool:
    """Whether a statement already has a RETURNING clause."""
    return re.search(r"\breturning\b", sql, re.IGNORECASE) is not None


class DBExecutor(Managed, ABC):
    """
    Abstract base class for all database executors.

    Executors are intent-aware:
    - Queries return rows
    - Updates may return generated keys
    - Batches execute multiple updates efficiently

    Concrete implementations (SQLite, Postgres, Supabase, etc.)
    must implement all methods below.
    """

    @abstractmethod
    async def execute_query(
            self,
            sql: str,
            params: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        """
        Execute a SELECT-style query and return rows.

        Args:
            sql: SQL query string with named placeholders (e.g. :id).
            params: Optional dictionary of parameters.

        Returns:
            A list of dictionaries, one per row.
            An empty list if no rows match.
        """
        raise NotImplementedError

    @abstractmethod
    async def execute_update(
            self,
            sql: str,
            params: dict[str, Any],
            *,
            get_generated_keys: bool = False,
            column_names: list[str] = [],
            return_type: Optional[type] = None,
    ) -> Optional[int]:
        """
        Execute an INSERT / UPDATE / DELETE statement.

        Args:
            sql: SQL statement with named placeholders.
            params: Dictionary of parameters.
            get_generated_keys: Whether to return generated keys for each row.
            column_names: List of column names to return
            return_type: Return type of the returned value

        Returns:
            - The generated key if return_keys=True and supported
            - None otherwise

        Notes:
            - If return_keys=True but the backend does not support it,
              implementations should raise NotImplementedError.
        """
        raise NotImplementedError

    @abstractmethod
    async def execute_batch(
            self,
            sql: str,
            params: list[dict[str, Any]],
            *,
            get_generated_keys: bool = False,
            column_names: list[str] = [],
            return_type: Optional[type] = None,
    ) -> Optional[list[Any]]:
        """
        Execute a batch of INSERT / UPDATE / DELETE statements.

        Args:
            sql: SQL statement with named placeholders.
            params: List of parameter dictionaries.
            get_generated_keys: Whether to return generated keys for each row.
            column_names: List of column names to return
            return_type: Return type of the returned value

        Returns:
            - A list of generated keys if supported and requested
            - None otherwise

        Notes:
            - Some backends (e.g. SQLite) do NOT support batch key retrieval.
            - Implementations must explicitly document limitations.
        """
        raise NotImplementedError

    @abstractmethod
    def _bind_params(
            self,
            sql: str,
            params_list: list[dict[str, Any]],
    ) -> tuple[str, list[list[Any]]]:
        """
        Convert named SQL parameters (:param) into backend-specific
        placeholders and produce ordered value lists.

        Args:
            sql: SQL string with named placeholders.
            params_list: List of parameter dictionaries.

        Returns:
            (bound_sql, bound_values_list)

        Raises:
            ValueError: If a required parameter is missing.
        """
        raise NotImplementedError

    @abstractmethod
    async def begin(self) -> None:
        """
        Begin a database transaction.

        After calling this, all subsequent statements must execute
        within the same transaction until commit() or rollback().
        """
        raise NotImplementedError

    @abstractmethod
    async def commit(self) -> None:
        """
        Commit the current transaction.
        """
        raise NotImplementedError

    @abstractmethod
    async def rollback(self) -> None:
        """
        Roll back the current transaction.
        """
        raise NotImplementedError

    async def health_check(self) -> None:
        await self.execute_query("SELECT 1")

    def _prepare(
            self, sql: str, params: Optional[list[dict[str, Any]]] = None,
    ) -> (str, list[list[Any]]):
        if params is None:
            return sql, []
        param_list = params if isinstance(params, list) else [params]
        return self._bind_params(sql, param_list)
