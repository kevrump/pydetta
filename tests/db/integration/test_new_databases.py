import asyncio
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pydetta.db import DatabaseModule, module
from pydetta.db.executors import DBExecutor, PooledExecutor, PostgresExecutor, SQLiteExecutor
from pydetta.di import Injector
from pydetta.testing import check_executor

sys.path.append(str(Path(__file__).parents[3] / "examples"))


def dsn(postgresql, port=None):
    info = postgresql.info
    return f"postgresql://{info.user}@{info.host}:{port or info.port}/{info.dbname}"


@pytest.fixture
def pooler(postgresql, tmp_path):
    """PgBouncer without prepared statements, like Supabase's transaction pooler."""
    if not shutil.which("pgbouncer"):
        pytest.skip("pgbouncer is not installed")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    info = postgresql.info
    config = tmp_path / "pgbouncer.ini"
    config.write_text(
        f"[databases]\n* = host={info.host} port={info.port} user={info.user}\n"
        f"[pgbouncer]\nlisten_addr = 127.0.0.1\nlisten_port = {port}\nunix_socket_dir =\nauth_type = any\n"
        "pool_mode = transaction\ndefault_pool_size = 3\nmax_prepared_statements = 0\n"
    )
    process = subprocess.Popen(["pgbouncer", "-q", str(config)])
    for _ in range(50):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.1)
    yield f"postgresql://{info.user}@127.0.0.1:{port}/{info.dbname}"
    process.terminate()
    process.wait()


@pytest.mark.asyncio
async def test_built_in_databases_pass_the_check(postgresql, tmp_path):
    await check_executor(SQLiteExecutor())
    await check_executor(SQLiteExecutor(str(tmp_path / "a.db")))
    await check_executor(PostgresExecutor(dsn(postgresql)))


@pytest.mark.asyncio
async def test_postgres_behind_a_transaction_pooler(pooler):
    executor = PostgresExecutor(f"{pooler}?pgbouncer=true")
    assert executor.transaction_pooler
    await check_executor(executor)


@pytest.mark.asyncio
async def test_many_queries_at_once_behind_a_transaction_pooler(pooler):
    # Different statements on more connections than the pooler has to Postgres
    executor = PostgresExecutor(pooler, transaction_pooler=True, min_size=10, max_size=10)

    async def ask(i: int):
        rows = await executor.execute_query(f"SELECT :v::int + {i % 7} AS n", {"v": i})
        assert rows == [{"n": i + i % 7}]

    await asyncio.gather(*(ask(i) for i in range(1000)))
    await executor.stop()


@pytest.mark.asyncio
async def test_example_database_works_by_url():
    pytest.importorskip("duckdb")
    import duckdb_database

    executor = Injector([DatabaseModule("duckdb:///")]).get(DBExecutor)
    assert isinstance(executor, duckdb_database.DuckDBExecutor)
    await check_executor(executor)


@pytest.mark.asyncio
async def test_check_finds_a_broken_executor():
    class ForgetsRollback(SQLiteExecutor):
        async def command(self, conn, sql):
            await super().command(conn, sql.replace("ROLLBACK", "COMMIT"))

    with pytest.raises(AssertionError, match="rolled back"):
        await check_executor(ForgetsRollback())


@pytest.mark.parametrize(
    ("url", "pooler", "options"),
    [
        ("postgresql://u:p@localhost/db", False, {}),
        ("postgresql://postgres:p@db.abc.supabase.co:5432/postgres", False, {"ssl": "require"}),
        ("postgresql://postgres.abc:p@aws-0-eu.pooler.supabase.com:5432/postgres", False, {"ssl": "require"}),
        (
            "postgresql://postgres.abc:p@aws-0-eu.pooler.supabase.com:6543/postgres",
            True,
            {"ssl": "require", "statement_cache_size": 0},
        ),
        ("postgresql://u:p@db.abc.supabase.co/postgres?sslmode=verify-full", False, {}),
        ("postgresql://u:p@notsupabase.co:6543/db", False, {}),
        ("postgresql://u:p@a:1,b:2/db", False, {}),
    ],
)
def test_supabase_urls_need_no_extra_settings(url, pooler, options):
    executor = PostgresExecutor(url)
    assert (executor.dsn, executor.transaction_pooler, executor.pool_options) == (url, pooler, options)


def test_postgres_options():
    executor = PostgresExecutor("postgresql://u:p%40@h/db?a=1&pgbouncer=true", max_size=3)
    assert executor.dsn == "postgresql://u:p%40@h/db?a=1"
    assert executor.pool_options == {"statement_cache_size": 0, "max_size": 3}


def test_a_package_can_add_a_database(monkeypatch):
    class Entry:
        def load(self):
            return lambda url: SQLiteExecutor(url)

    monkeypatch.setattr(module, "_databases", dict(module._databases))
    monkeypatch.setattr(module, "entry_points", lambda group, name: [Entry()] if name == "plugin" else [])
    assert Injector([DatabaseModule("plugin://x")]).get(DBExecutor).db_path == "plugin://x"
    with pytest.raises(ValueError, match="Unknown database other://") as error:
        DatabaseModule("other://user:secret@host")
    assert "secret" not in str(error.value)


def test_missing_returning_support_is_explained():
    class NoReturning(SQLiteExecutor):
        supports_returning = False

    with pytest.raises(NotImplementedError, match="get_generated_keys"):
        NoReturning()._ensure_returning("INSERT", True, None)
    assert issubclass(NoReturning, PooledExecutor)
