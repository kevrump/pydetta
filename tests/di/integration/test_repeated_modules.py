import pytest

from pydetta.di import Injector, Module, provides
from pydetta.di.errors import DuplicateBindingError


class Database:
    def __init__(self, url):
        self.url = url


class BindModule(Module):
    def __init__(self, key, value):
        super().__init__()
        self.key, self.value = key, value

    def configure(self, binder):
        binder.bind(self.key, self.value)


class DatabaseModule(Module):
    def __init__(self, url):
        self.url = url

    def configure(self, binder):
        pass

    @provides
    def database(self) -> Database:
        return Database(self.url)


class Installer(Module):
    def __init__(self, *modules):
        super().__init__()
        for module in modules:
            self.install(module)

    def configure(self, binder):
        pass


def test_same_module_with_different_settings_is_installed_twice():
    injector = Injector([BindModule("a", "1"), BindModule("b", "2")])
    assert (injector.get("a"), injector.get("b")) == ("1", "2")


def test_modules_installed_in_the_constructor_count_as_settings():
    injector = Injector([Installer(BindModule("a", "1")), Installer(BindModule("b", "2"))])
    assert (injector.get("a"), injector.get("b")) == ("1", "2")


def test_identical_copies_are_installed_once():
    assert Injector([DatabaseModule("x"), DatabaseModule("x")]).get(Database).url == "x"


@pytest.mark.parametrize(
    "modules",
    [
        (DatabaseModule("x"), DatabaseModule("y")),
        (BindModule("a", "1"), BindModule("a", "2")),
    ],
)
def test_conflicting_copies_are_refused(modules):
    with pytest.raises(DuplicateBindingError, match="installed twice with different settings"):
        Injector(list(modules))


def test_a_different_module_can_still_override_a_binding():
    class TestOverrides(Module):
        def configure(self, binder):
            binder.bind("a", "override")

    assert Injector([BindModule("a", "1"), TestOverrides()]).get("a") == "override"
