from pydetta.di.decorators.provides import ATTR_PROVIDES
from pydetta.di.decorators import provides

def test_provides_metadata():
    class WebModule:
        @provides
        def provide_response(self) -> str:
            return "ok"

    assert getattr(WebModule.provide_response, ATTR_PROVIDES) is True