import pytest

from pydetta.db.executors import PostgresExecutor, SQLiteExecutor


@pytest.mark.parametrize(
    ("sql", "expected", "names"),
    [
        ("a = :id AND b = :id_type", "a = $1 AND b = $2", ("id", "id_type")),
        ("a = :id OR b = :id", "a = $1 OR b = $1", ("id",)),
        ("SELECT :id::text", "SELECT $1::text", ("id",)),
        ("SELECT '12:30', ':id', 'it''s :id', :id", "SELECT '12:30', ':id', 'it''s :id', $1", ("id",)),
        (r"SELECT E'\' :no', :id", r"SELECT E'\' :no', $1", ("id",)),
        ('SELECT "a:b", :id', 'SELECT "a:b", $1', ("id",)),
        ("SELECT $$ :no $$, $x$ :no $x$, :id", "SELECT $$ :no $$, $x$ :no $x$, $1", ("id",)),
        ("SELECT :id -- :no\n, :b /* :no */", "SELECT $1 -- :no\n, $2 /* :no */", ("id", "b")),
        ("SELECT tags[1:2], :id", "SELECT tags[1:2], $1", ("id",)),
        ("IN (:a,:b)", "IN ($1,$2)", ("a", "b")),
    ],
)
def test_only_real_placeholders_are_replaced(sql, expected, names):
    params = {name: i for i, name in enumerate(names)}
    bound, values = PostgresExecutor("unused")._bind_params(sql, [params])
    assert (bound, values) == (expected, [list(range(len(names)))])


def test_sqlite_repeats_the_value_of_a_repeated_placeholder():
    bound, values = SQLiteExecutor()._bind_params("a = :id OR b = :id OR c = ':id'", [{"id": 7}])
    assert (bound, values) == ("a = ? OR b = ? OR c = ':id'", [[7, 7]])


@pytest.mark.asyncio
async def test_colons_on_a_real_database(executor):
    await executor.execute_update("INSERT INTO users (name) VALUES (:name)", {"name": "12:30"})
    rows = await executor.execute_query(
        "SELECT name FROM users WHERE name = '12:30' AND (name = :name OR name = :name_two OR name = :name)",
        {"name": "12:30", "name_two": "x"},
    )
    assert rows == [{"name": "12:30"}]


@pytest.mark.asyncio
async def test_postgres_cast(postgres_executor):
    assert await postgres_executor.execute_query("SELECT :id::int AS n", {"id": 5}) == [{"n": 5}]
