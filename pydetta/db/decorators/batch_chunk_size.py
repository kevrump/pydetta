def batch_chunk_size(size: int):
    def decorator(func):
        original_func = func
        while hasattr(original_func, "__wrapped__"):
            original_func = original_func.__wrapped__
        original_func._batch_chunk_size = size
        return func

    return decorator
