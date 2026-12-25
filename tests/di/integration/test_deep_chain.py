import pytest
from pydetta.di import Module, Binder, Injector, singleton, inject


@singleton
class Configuration:
    def __init__(self):
        self.env = "test"


class Database:
    @inject
    def __init__(self, config: Configuration):
        self.config = config


class UserRepository:
    @inject
    def __init__(self, db: Database):
        self.db = db


class AuthService:
    @inject
    def __init__(self, repo: UserRepository):
        self.repo = repo


def test_deep_recursive_resolution():
    # No bindings needed for concrete classes!
    injector = Injector([])
    auth_service = injector.get(AuthService)

    assert isinstance(auth_service.repo.db.config, Configuration)
    assert auth_service.repo.db.config.env == "test"

    # Verify singleton identity at the bottom of the chain
    config_direct = injector.get(Configuration)
    assert auth_service.repo.db.config is config_direct