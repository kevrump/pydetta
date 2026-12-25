from typing import Type, Any, Dict, Union

class Binder:
    """
    A simple registry that maps interfaces/classes to their
    implementations or specific instances.
    """
    def __init__(self):
        # Maps a Type (Interface/Class) to another Type or an Instance
        self.mappings: Dict[Type, Any] = {}

    def bind(self, interface: Type, to: Union[Type, Any] = None):
        """
        Registers a binding.
        If 'to' is not provided, it binds the interface to itself
        (useful for concrete classes).
        """
        self.mappings[interface] = interface if to is None else to