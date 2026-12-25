import pytest
from pydetta.di import Module, Binder


class MyModule(Module):
    def configure(self, binder: Binder):
        binder.bind(str, to="module_bound")


def test_module_configures_binder():
    binder = Binder()
    module = MyModule()
    module.configure(binder)
    assert binder.mappings[str] == "module_bound"


def test_abstract_module_raises_not_implemented():
    # ABC raises TypeError during instantiation if abstract methods are missing
    with pytest.raises(TypeError, match="Can't instantiate abstract class Module"):
        Module()