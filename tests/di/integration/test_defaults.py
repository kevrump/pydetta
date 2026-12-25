from datetime import timedelta
from pathlib import Path
from typing import Optional

from pydetta.di import Injector, Module, inject, provides


class Service:
    pass


class Bound:
    pass


class Plain:
    def __init__(
        self,
        service: Service = None,
        retries: int = 5,
        path: Path = Path("/data"),
        timeout: timedelta = timedelta(seconds=3),
        name: str | None = None,
        bound: Optional[Bound] = None,
        text: "int" = 7,
    ):
        self.service, self.retries, self.path = service, retries, path
        self.timeout, self.name, self.bound, self.text = timeout, name, bound, text


class Decorated:
    @inject
    def __init__(self, service: Service, retries: int = 5):
        self.service, self.retries = service, retries


class Settings(Module):
    def configure(self, binder):
        binder.bind(int, 9)
        binder.bind(Bound)


def test_defaults_are_used_when_nothing_is_bound():
    plain = Injector([]).get(Plain)
    assert isinstance(plain.service, Service)
    assert (plain.retries, plain.path, plain.timeout) == (5, Path("/data"), timedelta(seconds=3))
    assert (plain.name, plain.bound, plain.text) == (None, None, 7)

    decorated = Injector([]).get(Decorated)
    assert isinstance(decorated.service, Service)
    assert decorated.retries == 5


def test_bindings_win_over_defaults():
    injector = Injector([Settings()])
    assert injector.get(Plain).retries == 9
    assert injector.get(Decorated).retries == 9
    assert isinstance(injector.get(Plain).bound, Bound)


def test_provider_parameters_can_have_defaults():
    class Result:
        def __init__(self, value):
            self.value = value

    class Providing(Module):
        def configure(self, binder):
            pass

        @provides
        def result(self, retries: int = 5) -> Result:
            return Result(retries)

    assert Injector([Providing()]).get(Result).value == 5
