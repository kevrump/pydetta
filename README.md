# pydetta

A small web framework for Python that brings its own dependency injection and SQL layer, so the parts fit together from the start. It is inspired by Dropwizard, Guice and JDBI from the Java world.

- **Dependency injection like Guice:** modules, providers, singletons and constructor injection
- **SQL like JDBI:** write plain SQL, get typed results, no ORM
- **A fast web layer:** resource classes, typed parameters and Pydantic models, on any ASGI server
- **The glue:** typed config, transactions, connection pools that open and close with the app, and health checks

> **Status: alpha.** The API can still change between versions. See [what is missing](#what-is-missing).

## Quick start

Pydetta needs Python 3.11 or newer. It is not on PyPI yet, so install it from GitHub:

```bash
pip install "pydetta[sqlite] @ git+https://github.com/kevrump/pydetta" uvicorn
```

Save this as `app.py`:

```python
from pydantic import BaseModel

from pydetta.db import DatabaseModule
from pydetta.db.decorators import get_generated_keys, query, update
from pydetta.db.executors import DBExecutor
from pydetta.di import Managed, Module, inject, singleton
from pydetta.rest import RestApplication, bind_resource, get, post, resource


class NewUser(BaseModel):
    name: str


class User(NewUser):
    id: int


@singleton
class UserDAO(Managed):
    @inject
    def __init__(self, db: DBExecutor):
        self.db = db

    async def start(self):  # Runs when the server starts
        await self.create_table()

    @update("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    async def create_table(self): ...

    @query("SELECT * FROM users ORDER BY id")
    async def all(self) -> list[User]: ...

    @update("INSERT INTO users (name) VALUES (:name)")
    @get_generated_keys("id", "name")
    async def add(self, user: NewUser) -> User: ...


@resource("/users")
class UserResource:
    @inject
    def __init__(self, users: UserDAO):
        self.users = users

    @get("/")
    async def index(self):
        return await self.users.all()

    @post("/")
    async def create(self, user: NewUser):
        return await self.users.add(user), 201


class AppModule(Module):
    def configure(self, binder):
        self.install(DatabaseModule("sqlite:///app.db"))
        bind_resource(binder, UserResource)


app = RestApplication()
app.add_modules(AppModule())
app.enable_health()
```

Run it and try it out:

```bash
uvicorn app:app

curl localhost:8000/users --json '{"name": "Ada"}'   # {"name": "Ada", "id": 1}
curl localhost:8000/users                            # [{"name": "Ada", "id": 1}]
curl localhost:8000/health                           # {"status": "ok", "checks": {"SQLiteExecutor": "ok"}}
```

[`examples/todo.py`](examples/todo.py) is a complete app with all HTTP methods and config.

## Database

The return type decides what you get back:

```python
@query("SELECT * FROM users WHERE id = :id")
async def find(self, id: int) -> User | None: ...

@query("SELECT count(*) FROM users")
async def count(self) -> int: ...

@batch("INSERT INTO users (name) VALUES (:name)")
async def add_all(self, users: list[NewUser]): ...
```

`@transactional` commits when the method returns, and rolls back on any error or if the task is cancelled:

```python
@transactional
async def move(self, source: int, target: int, amount: int):
    await self.withdraw(source, amount)
    await self.deposit(target, amount)
```

`DatabaseModule` takes a `sqlite:///file.db` or `postgresql://user:password@host/name` URL. Install the driver you need with `pydetta[sqlite]`, `pydetta[postgres]` or `pydetta[all]`.

### Supabase

Supabase is Postgres, so copy a connection string from its **Connect** dialog:

```python
DatabaseModule("postgresql://postgres.PROJECT:PASSWORD@HOST.pooler.supabase.com:6543/postgres")
```

Pydetta then requires SSL, and turns off prepared statements on port 6543, where Supabase's transaction pooler doesn't support them. For PgBouncer elsewhere, add `?pgbouncer=true` to the URL. This covers the database only, not Supabase's auth, storage or realtime.

### Add your own database

Extend `PooledExecutor` and say how to open a pool, use a connection and run a statement. Transactions, parameters, generated keys and health checks are already taken care of:

```python
class MyExecutor(PooledExecutor):
    def __init__(self, url: str):
        super().__init__()
        self.url = url

    async def open_pool(self): ...
    async def close_pool(self, pool): ...
    async def acquire(self, pool): ...
    async def release(self, pool, conn): ...
    async def run(self, conn, sql, values): ...  # Returns the rows as dicts

register_database("mydb", MyExecutor)  # Now DatabaseModule("mydb://...") works
```

[`examples/duckdb_database.py`](examples/duckdb_database.py) is a complete one in about 50 lines. To test yours, call `await check_executor(MyExecutor(url))` from `pydetta.testing`, which tries out queries, batches, concurrent transactions and cancellation.

## Dependency injection

Classes are built from their constructor's type hints. Use a module when something needs more than that:

```python
class MailModule(Module):
    def configure(self, binder):
        binder.bind(Mailer, SmtpMailer)  # Interface to implementation

    @provides
    @singleton
    def client(self, config: Config) -> SmtpClient:
        return SmtpClient(config.smtp_host)
```

A singleton that extends `Managed` can have `start`, `stop` and `health_check` methods. The app starts the ones your resources need in the order they were created, and stops them in reverse.

## Config

```python
class Config(BaseModel):
    smtp_host: str
    database_url: str = "sqlite:///app.db"

config = load_config(Config, "config.toml")
app.add_modules(ConfigModule(config), AppModule())
```

Both come from `pydetta.config`. Environment variables win over the file: `APP_DATABASE_URL` sets `database_url`, and two underscores go one level deeper. JSON files work too, and so does YAML if PyYAML is installed.

## Web

```python
@get("/users/{id}/posts")
async def posts(self, id: int, limit: int = 20, tag: str | None = None): ...
```

Parameters come from the path, the query string or the body, and wrong values are answered with a 422. Return a model, dict, list, string or bytes, add a status code with `return body, 201`, or raise `HTTPException`.

A middleware sees every request:

```python
class Timing(BaseMiddleware):
    async def __call__(self, request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        response.headers.append((b"x-time", f"{time.perf_counter() - started:.4f}".encode()))
        return response

app.add_middleware(Timing())
```

It receives the complete response, so nothing is streamed. ASGI middleware classes work as well.

## Benchmarks

Requests per second, higher is better:

| | pydetta | Starlette | Litestar | FastAPI |
|---|---:|---:|---:|---:|
| Small JSON response | **19,432** | 13,796 | 13,682 | 8,452 |
| Path and query parameters | **17,526** | 12,421 | 11,595 | 7,175 |
| Validated JSON body | **14,974** | 11,573 | 9,781 | 7,283 |
| One row from Postgres | **6,420** | 6,153 | 5,453 | 4,470 |

Each framework ran in the same Docker image with one CPU core, 512 MB of memory and one uvicorn worker. Postgres and the load generator (`wrk`, 64 connections) ran in separate containers on the other core. The numbers are the median of four rounds on a 2-core cloud machine.

Keep in mind when you read them:

- Each app has 50 other routes, which slows down Starlette and FastAPI because they check routes one by one. [Without them](benchmarks/results-no-other-routes.md), pydetta's lead over Starlette shrinks to 8 to 22%, and the two are about equal with Postgres.
- Real apps spend most of their time in the database and their own code, so the difference will be smaller.
- The other frameworks do more. FastAPI and Litestar also generate OpenAPI docs, for example.
- They were run by pydetta's authors. Run them yourself with Docker and Python: `python benchmarks/run.py`

See the [latency and versions](benchmarks/results.md) and the [apps that were measured](benchmarks/apps).

## What is missing

- OpenAPI docs
- Request scope and named bindings in the dependency injection
- WebSockets, file uploads and streaming responses
- Migrations, authentication and metrics
- Ready-made support for more databases, such as MySQL

## Development

The tests start their own Postgres, so its server programs (`pg_ctl`) must be installed.

```bash
uv sync
uv run pytest
```

## License

[Apache 2.0](LICENSE)
