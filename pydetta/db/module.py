from importlib.metadata import entry_points
from typing import Callable

from pydetta.db.executors import DBExecutor
from pydetta.di import Module, provides, singleton


def _sqlite(url: str) -> DBExecutor:
    from pydetta.db.executors import SQLiteExecutor

    if not url.startswith("sqlite:///"):
        raise ValueError("A SQLite URL must start with sqlite:///")
    return SQLiteExecutor(url.removeprefix("sqlite:///") or ":memory:")


def _postgres(url: str) -> DBExecutor:
    from pydetta.db.executors import PostgresExecutor

    return PostgresExecutor(url)


_databases: dict[str, Callable[[str], DBExecutor]] = {
    "sqlite": _sqlite,
    "postgresql": _postgres,
    "postgres": _postgres,
}


def register_database(scheme: str, create: Callable[[str], DBExecutor]) -> None:
    """
    Make `DatabaseModule("scheme://...")` work for another database.

    `create` gets the whole URL and returns the executor. It can be the executor's class.
    A package can also do this with an entry point in the group `pydetta.databases`.
    """
    _databases[scheme.lower()] = create


def _find_database(url: str) -> Callable[[str], DBExecutor]:
    scheme, separator, _ = url.partition("://")
    if not separator:
        raise ValueError("A database URL must look like scheme://...")  # Never show the URL: it has a password
    scheme = scheme.lower()
    if scheme not in _databases:
        for entry_point in entry_points(group="pydetta.databases", name=scheme):
            _databases[scheme] = entry_point.load()
    if scheme not in _databases:
        known = ", ".join(sorted(_databases))
        raise ValueError(f"Unknown database {scheme}://. Known: {known}. Add others with register_database().")
    return _databases[scheme]


class DatabaseModule(Module):
    """
    Provides a DBExecutor for a database URL:

        postgresql://user:password@host:5432/name
        sqlite:///relative/path.db
        sqlite:////absolute/path.db
        sqlite:///:memory:

    Supabase works with the postgresql:// URLs from its Connect dialog.
    """

    def __init__(self, url: str):
        super().__init__()
        self._create = _find_database(url)
        self.url = url

    def configure(self, binder):
        pass

    @provides
    @singleton
    def provide_executor(self) -> DBExecutor:
        return self._create(self.url)
