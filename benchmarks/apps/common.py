import os

from pydantic import BaseModel

DSN = "postgresql://bench@postgres/postgres"
SELECT_USER = "SELECT id, name, email FROM users WHERE id = $1"
# Registered before the measured ones, like in a real app
OTHER_ROUTES = int(os.getenv("OTHER_ROUTES", "50"))


class Item(BaseModel):
    name: str
    price: float
    tags: list[str] = []


class User(BaseModel):
    id: int
    name: str
    email: str
