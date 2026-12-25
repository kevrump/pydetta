from pydetta.di import Injector, Module, Binder, singleton, inject
from pydetta.di import provides


class Database: pass


class Engine:
    @inject
    def __init__(self, db: Database):
        self.db = db


class MockModule(Module):
    def configure(self, binder: Binder):
        binder.bind(Database, Database)


def test_injector_resolves_recursive_dependencies():
    injector = Injector([MockModule()])
    engine = injector.get(Engine)

    assert isinstance(engine, Engine)
    assert isinstance(engine.db, Database)


def test_injector_respects_singleton_metadata():
    @singleton
    class Cache: pass

    class CacheModule(Module):
        def configure(self, binder: Binder):
            binder.bind(Cache, Cache)

    injector = Injector([CacheModule()])
    instance_one = injector.get(Cache)
    instance_two = injector.get(Cache)

    assert instance_one is instance_two


def test_injector_returns_direct_instance_bindings():
    class ConfigModule(Module):
        def configure(self, binder: Binder):
            binder.bind(str, to="database_url")

    injector = Injector([ConfigModule()])
    assert injector.get(str) == "database_url"


def test_injector_resolves_provider_methods():
    class Auth:
        def __init__(self, token: str):
            self.token = token

    class AuthModule(Module):
        def configure(self, binder: Binder):
            binder.bind(str, to="secret-token")

        @provides
        def provide_auth(self, token: str) -> Auth:
            return Auth(token)

    injector = Injector([AuthModule()])
    auth = injector.get(Auth)

    assert isinstance(auth, Auth)
    assert auth.token == "secret-token"


def test_injector_singleton_provider():
    class ConnectionPool: pass

    class DbModule(Module):
        def __init__(self):
            self.count = 0

        def configure(self, binder: Binder):
            pass

        @provides
        @singleton
        def provide_pool(self) -> ConnectionPool:
            self.count += 1
            return ConnectionPool()

    module = DbModule()
    injector = Injector([module])

    pool1 = injector.get(ConnectionPool)
    pool2 = injector.get(ConnectionPool)

    assert pool1 is pool2
    assert module.count == 1  # Method was only called once