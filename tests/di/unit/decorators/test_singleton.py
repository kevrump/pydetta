from pydetta.di.decorators import singleton
from pydetta.di.decorators.singleton import ATTR_SINGLETON


def test_singleton_metadata():
    @singleton
    class Database:
        pass

    assert getattr(Database, ATTR_SINGLETON) is True
