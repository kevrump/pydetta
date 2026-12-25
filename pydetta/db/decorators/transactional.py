from functools import wraps

from pydetta.db.decorators.utils import discover_executor


def transactional(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        executor = discover_executor(func.__name__, args, kwargs)

        await executor.begin()
        try:
            result = await func(*args, **kwargs)
            await executor.commit()
            return result
        except BaseException:
            # BaseException, because a cancelled task raises CancelledError
            await executor.rollback()
            raise

    return wrapper
