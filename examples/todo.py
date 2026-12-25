"""
A small to-do API with a SQLite database.

    uvicorn todo:app
"""
from pydantic import BaseModel

from pydetta.config import load_config
from pydetta.db import DatabaseModule
from pydetta.db.decorators import get_generated_keys, query, update
from pydetta.db.executors import DBExecutor
from pydetta.di import Managed, Module, inject, singleton
from pydetta.rest import RestApplication, bind_resource, delete, get, post, put, resource
from pydetta.rest.exceptions import HTTPException


class Config(BaseModel):
    database_url: str = "sqlite:///todos.db"


class NewTodo(BaseModel):
    title: str
    done: bool = False


class Todo(NewTodo):
    id: int


# SQL lives next to the method that runs it, like in JDBI
@singleton
class TodoDAO(Managed):
    @inject
    def __init__(self, db: DBExecutor):
        self.db = db

    async def start(self):  # Runs when the server starts
        await self.create_table()

    @update("CREATE TABLE IF NOT EXISTS todos (id INTEGER PRIMARY KEY, title TEXT NOT NULL, done BOOLEAN NOT NULL)")
    async def create_table(self): ...

    @query("SELECT * FROM todos ORDER BY id")
    async def all(self) -> list[Todo]: ...

    @query("SELECT * FROM todos WHERE id = :id")
    async def find(self, id: int) -> Todo | None: ...

    @update("INSERT INTO todos (title, done) VALUES (:title, :done)")
    @get_generated_keys("id", "title", "done")
    async def add(self, todo: NewTodo) -> Todo: ...

    @update("UPDATE todos SET title = :title, done = :done WHERE id = :id")
    async def save(self, id: int, todo: NewTodo): ...

    @update("DELETE FROM todos WHERE id = :id")
    async def remove(self, id: int): ...


# Resources get what they need through the constructor, like in Guice and Dropwizard
@resource("/todos")
class TodoResource:
    @inject
    def __init__(self, todos: TodoDAO):
        self.todos = todos

    @get("/")
    async def index(self):
        return await self.todos.all()

    @get("/{id}")
    async def show(self, id: int):
        todo = await self.todos.find(id)
        if todo is None:
            raise HTTPException(404, "No such to-do")
        return todo

    @post("/")
    async def create(self, todo: NewTodo):
        return await self.todos.add(todo), 201

    @put("/{id}")
    async def replace(self, id: int, todo: NewTodo):
        await self.todos.save(id, todo)
        return await self.show(id)

    @delete("/{id}")
    async def destroy(self, id: int):
        await self.todos.remove(id)


# Modules decide what gets injected
class TodoModule(Module):
    def __init__(self, config: Config):
        super().__init__()
        self.config = config

    def configure(self, binder):
        self.install(DatabaseModule(self.config.database_url))
        bind_resource(binder, TodoResource)


app = RestApplication()
app.add_modules(TodoModule(load_config(Config)))  # APP_DATABASE_URL overrides the default
app.enable_health()
