def bind_resource(binder, resource_class):
    """
    Registers the class in the DI container.
    The RestApplication will later scan the binder's mappings
    to find this class.
    """
    binder.bind(resource_class)

    setattr(resource_class, "__pydetta_resource__", True)