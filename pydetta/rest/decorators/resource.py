def resource(path: str = ""):
    def decorator(cls):
        # Normalize: ensure path starts with / and ends without it
        prefix = "/" + path.strip("/") if path.strip("/") else ""
        setattr(cls, "__pydetta_resource__", True)
        setattr(cls, "__pydetta_path_prefix__", prefix)
        return cls
    return decorator