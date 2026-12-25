from abc import ABC, abstractmethod
from typing import List, TypeVar

from pydetta.di.binding import Binder

T = TypeVar("T")

class Module(ABC):
    def __init__(self):
        self._sub_modules: list['Module'] = []

    @abstractmethod
    def configure(self, binder: Binder):
        pass

    def install(self, module: 'Module'):
        """Records a sub-module dependency without executing it yet."""
        if not isinstance(module, Module):
            raise TypeError(f"Expected Module, got {type(module)}")
        self._sub_modules.append(module)