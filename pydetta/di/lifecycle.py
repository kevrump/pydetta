class Managed:
    """
    Something with a lifecycle, such as a connection pool or an HTTP client.

    A RestApplication starts the @singleton instances its resources need when the server
    starts, and stops them in reverse order when it shuts down.
    """

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def health_check(self) -> None:
        """Raise an exception if this does not work. Used by RestApplication.enable_health()."""
