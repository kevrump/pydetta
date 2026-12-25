from typing import TYPE_CHECKING

from .base import DBExecutor
from .pooled import PooledExecutor

if TYPE_CHECKING:
    from .postgres import PostgresExecutor
    from .sqlite import SQLiteExecutor

__all__ = ["DBExecutor", "PooledExecutor", "PostgresExecutor", "SQLiteExecutor"]


def __getattr__(name: str):
    # Import each executor on first use, so only its own driver has to be installed
    if name == "PostgresExecutor":
        from .postgres import PostgresExecutor

        return PostgresExecutor
    if name == "SQLiteExecutor":
        from .sqlite import SQLiteExecutor

        return SQLiteExecutor
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
