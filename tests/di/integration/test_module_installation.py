from pydetta.di import Injector, Module, Binder


class AuthLibraryModule(Module):
    """Simulating an external installable module."""

    def configure(self, binder: Binder):
        binder.bind("auth_key", to="secret_123")


class MainAppModule(Module):
    def configure(self, binder: Binder):
        # This is where we need to implement the 'install' logic
        self.install(AuthLibraryModule())
        binder.bind("app_name", to="MyCoolApp")


def test_nested_module_resolution():
    # We need to update our Module class to support .install()
    # so that the Injector sees the whole tree.
    injector = Injector([MainAppModule()])

    assert injector.get("auth_key") == "secret_123"
    assert injector.get("app_name") == "MyCoolApp"