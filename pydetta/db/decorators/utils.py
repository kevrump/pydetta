from pydetta.db.executors.base import DBExecutor


def discover_executor(func_name: str, args: tuple, kwargs: dict) -> DBExecutor:
    """
    Centralized discovery logic to find a DBExecutor in function arguments
    or within the 'self' instance of a class method.
    """
    executor = None
    for arg in args:
        if isinstance(arg, DBExecutor):
            executor = arg
            break
        if hasattr(arg, '__dict__'):
            for attr_val in arg.__dict__.values():
                if isinstance(attr_val, DBExecutor):
                    executor = attr_val
                    break
        if executor:
            break

    if not executor:
        for val in kwargs.values():
            if isinstance(val, DBExecutor):
                executor = val
                break

    if not executor:
        raise RuntimeError(
            f"Complete DI Failure: Function '{func_name}' was called "
            "without a DBExecutor instance. Ensure the executor is injected "
            "into the class or passed as an argument."
        )

    return executor