import pytest
from pydetta.rest.app import RestApplication
from pydetta.rest import get, bind_resource
from pydetta.di import Module, inject


class GreetingService:
    def get_message(self):
        return "Hello from DI"


class HelloResource:
    @inject
    def __init__(self, service: GreetingService):
        self.service = service

    @get("/hello")
    async def say_hello(self):
        return {"message": self.service.get_message()}


class HelloModule(Module):
    def configure(self, binder):
        bind_resource(binder, HelloResource)


@pytest.mark.asyncio
async def test_full_rest_injection_cycle():
    # Setup App
    app = RestApplication()
    app.add_modules(HelloModule())

    # Initialize DI and Router (normally done in run() or lifespan)
    app.initialize()

    # Mock ASGI scope for GET /hello
    scope = {
        'type': 'http',
        'method': 'GET',
        'path': '/hello'
    }

    # Track responses
    sent_messages = []

    async def mock_send(message):
        sent_messages.append(message)

    async def mock_receive():
        return {'type': 'http.request'}

    # 3. Call the App (The actual ASGI invocation)
    await app(scope, mock_receive, mock_send)

    # 4. Assertions
    assert sent_messages[0]['status'] == 200
    assert b"Hello from DI" in sent_messages[1]['body']