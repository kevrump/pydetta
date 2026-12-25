from pydetta.di.decorators import inject
from pydetta.di.decorators.inject import ATTR_INJECT


def test_inject_metadata():
    class Service:
        pass

    class Controller:
        @inject
        def __init__(self, service: Service, name: str = "default"):
            self.service = service
            self.name = name

    # Check if metadata exists on the __init__ method
    metadata = getattr(Controller.__init__, ATTR_INJECT)

    assert "service" in metadata
    assert metadata["service"] == Service
    # Note: 'name' is also in metadata even if it has a default
    assert "name" in metadata
