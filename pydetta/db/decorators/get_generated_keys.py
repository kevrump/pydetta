def get_generated_keys(*args):
    def decorator(func):
        original_func = func
        while hasattr(original_func, "__wrapped__"):
            original_func = original_func.__wrapped__
        original_func._get_generated_keys = True
        original_func._column_names = list(args)
        return func

    return decorator
