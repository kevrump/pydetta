from abc import ABC, abstractmethod

from pydetta.di import Module, Binder, Injector, inject


class MessageService(ABC):
    @abstractmethod
    def send(self, msg: str): pass


class EmailService(MessageService):
    def send(self, msg: str): return f"Email: {msg}"


class NotificationManager:
    @inject
    def __init__(self, messenger: MessageService):
        self.messenger = messenger


class InfrastructureModule(Module):
    def configure(self, binder: Binder):
        binder.bind(MessageService, to=EmailService)


def test_interface_to_implementation_resolution():
    injector = Injector([InfrastructureModule()])
    manager = injector.get(NotificationManager)

    assert isinstance(manager.messenger, EmailService)
    assert manager.messenger.send("Hello") == "Email: Hello"