import subprocess
import sys

import pytest

BLOCK = "import sys\nfor name in {blocked!r}: sys.modules[name] = None\n"


def run(blocked, code):
    return subprocess.run([sys.executable, "-c", BLOCK.format(blocked=blocked) + code], capture_output=True, text=True)


@pytest.mark.parametrize(
    ("blocked", "code"),
    [
        (["asyncpg", "aiosqlite"], "from pydetta.db.decorators import query, transactional"),
        (["asyncpg"], "from pydetta.db.executors import SQLiteExecutor; SQLiteExecutor()"),
        (["aiosqlite"], "from pydetta.db.executors import PostgresExecutor; PostgresExecutor('dsn')"),
    ],
)
def test_works_without_the_other_drivers(blocked, code):
    result = run(blocked, code)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("driver", "executor", "extra"),
    [("asyncpg", "PostgresExecutor", "postgres"), ("aiosqlite", "SQLiteExecutor", "sqlite")],
)
def test_missing_driver_says_what_to_install(driver, executor, extra):
    result = run([driver], f"from pydetta.db.executors import {executor}")
    assert f"pip install pydetta[{extra}]" in result.stderr
