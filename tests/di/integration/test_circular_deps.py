import pytest
from pydetta.di import Injector, inject, singleton, Module
from pydetta.di.errors import CircularDependencyError


class NodeB:
    @inject
    def __init__(self, a: 'NodeA'):
        self.a = a


class NodeA:
    @inject
    def __init__(self, b: NodeB):
        self.b = b


def test_circular_dependency_raises_custom_error():

    injector = Injector([])

    with pytest.raises(CircularDependencyError) as excinfo:
        injector.get(NodeA)

    assert "NodeA -> NodeB -> NodeA" in str(excinfo.value)


@singleton
class NodeB:
    @inject
    def __init__(self, a: 'NodeA'):
        self.a = a

@singleton
class NodeA:
    @inject
    def __init__(self, b: NodeB):
        self.b = b

def test_singleton_circular_dependency_still_fails():

    injector = Injector([])

    with pytest.raises(CircularDependencyError) as excinfo:
        injector.get(NodeA)

    assert "NodeA -> NodeB -> NodeA" in str(excinfo.value)


def test_circular_modules_dont_crash():
    class ModuleA(Module):
        def configure(self, binder):
            self.install(ModuleB())

    class ModuleB(Module):
        def configure(self, binder):
            self.install(ModuleA())

    # This should not raise a RecursionError
    injector = Injector([ModuleA()])