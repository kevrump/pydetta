from pydetta.db.executors import DBExecutor
from pydetta.di import Module, provides, singleton


class DatabaseModule(Module):
    """
    Provides a DBExecutor for a database URL:

        postgresql://user:password@host:5432/name
        sqlite:///relative/path.db
        sqlite:////absolute/path.db
        sqlite:///:memory:
    """

    def __init__(self, url: str):
        super().__init__()
        if not url.startswith(("sqlite:///", "postgresql://", "postgres://")):
            scheme = url.partition("://")[0] if "://" in url else "none"
            raise ValueError(f"Database URL must start with sqlite:/// or postgresql://, but its scheme is {scheme}")
        self.url = url

    def configure(self, binder):
        pass

    @provides
    @singleton
    def provide_executor(self) -> DBExecutor:
        if self.url.startswith("sqlite:///"):
            from pydetta.db.executors import SQLiteExecutor

            return SQLiteExecutor(self.url.removeprefix("sqlite:///") or ":memory:")

        from pydetta.db.executors import PostgresExecutor

        return PostgresExecutor(self.url)
