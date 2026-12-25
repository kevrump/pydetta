from pydetta.di import Module, Binder, Injector, singleton, inject


class DBExecutor:
    def __init__(self, dsn: str):
        self.dsn = dsn


@singleton
class UserRepo:
    @inject
    def __init__(self, executor: DBExecutor):
        self.executor = executor


class UserService:
    @inject
    def __init__(self, repo: UserRepo):
        self.repo = repo


class DataModule(Module):
    def configure(self, binder: Binder):
        binder.bind(DBExecutor, to=DBExecutor(dsn="sqlite:///:memory:"))


class AppModule(Module):
    def configure(self, binder: Binder):
        self.install(DataModule())


def test_simplified_app_wiring():
    injector = Injector([AppModule()])

    service = injector.get(UserService)

    assert service.repo.executor.dsn == "sqlite:///:memory:"

    assert service.repo is injector.get(UserRepo)
