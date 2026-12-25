import pytest

from pydetta.di import Injector, Module


class Shape:
    pass


class Circle(Shape):
    pass


@pytest.mark.parametrize(
    ("key", "value"), [("format", "json"), (str, "test"), (int, 0), (str, ""), (bool, False), ("path", "os.path")]
)
def test_bound_values_come_back_unchanged(key, value):
    class Values(Module):
        def configure(self, binder):
            binder.bind(key, value)

    result = Injector([Values()]).get(key)
    assert result == value and type(result) is type(value)


def test_an_implementation_can_still_be_named_as_text():
    class Shapes(Module):
        def configure(self, binder):
            binder.bind(Shape, f"{__name__}.Circle")

    assert type(Injector([Shapes()]).get(Shape)).__name__ == "Circle"
