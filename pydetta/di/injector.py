import inspect
import sys
from pydoc import locate
from types import UnionType
from typing import Type, Any, Dict, Tuple, TypeVar, Set, List, Union, get_args, get_origin

from pydetta.di.binding import Binder
from pydetta.di.decorators.inject import ATTR_INJECT
from pydetta.di.decorators.provides import ATTR_PROVIDES
from pydetta.di.decorators.singleton import ATTR_SINGLETON
from pydetta.di.errors import CircularDependencyError, DuplicateBindingError
from pydetta.di.lifecycle import Managed
from pydetta.di.module import Module

T = TypeVar("T")


def _module_state(module: Module) -> dict:
    """A comparable copy of a module's attributes, including modules it already installed."""
    state = dict(vars(module))
    state["_sub_modules"] = [
        (type(sub), _module_state(sub)) for sub in getattr(module, "_sub_modules", [])
    ]
    return state


class Injector:
    def __init__(self, modules: List[Module]):
        self._stack: List[Type] = []
        self._binder = Binder()
        self._singletons: Dict[Type, Any] = {}
        self._provider_methods: Dict[Type, Any] = {}

        # Installed modules by class, each with its state before configure() ran
        self._installed: Dict[Type[Module], List[Tuple[Module, dict]]] = {}
        # What the installed modules of each class bind or provide
        self._module_keys: Dict[Type[Module], Set[Any]] = {}

        for module in modules:
            self._install_module(module)

    def get(self, cls: Type[T]) -> T:
        """Resolves a class or interface to its implementation."""
        # 1. Determine implementation (Mapping)
        target = self._binder.mappings.get(cls, cls)

        if isinstance(target, str) and cls in self._binder.mappings:
            # Text that was bound is a value, unless it names an implementation of `cls`
            located = locate(target) if inspect.isclass(cls) and cls is not str else None
            if not (inspect.isclass(located) and issubclass(located, cls)):
                return target
            target = located
        elif isinstance(target, str):
            if self._stack:
                parent_cls = self._stack[-1]
                module_ctx = sys.modules[parent_cls.__module__]
                target = getattr(module_ctx, target, target)
            if isinstance(target, str):
                target = locate(target) or target

        if cls in self._binder.mappings and not inspect.isclass(target):
            # An instance was bound. It may be unhashable, so it can't be looked up below
            if cls not in self._provider_methods:
                return target
            target = cls

        # 2. Check Singleton Cache
        if cls in self._singletons:
            return self._singletons[cls]

        # Also check if the target implementation is cached as a singleton
        if target in self._singletons:
            return self._singletons[target]

        if target in self._stack:
            raise CircularDependencyError(list(self._stack) + [target])

        self._stack.append(target)
        try:
            # 3. Priority: Check if a @provides method exists for either the interface or implementation
            provider_method = self._provider_methods.get(cls) or self._provider_methods.get(target)

            if provider_method:
                instance = self._call_provider(provider_method)
                source = provider_method
            elif inspect.isclass(target):
                # 4. Fallback: Build via constructor (Guarded against primitives)
                instance = self._build_from_constructor(target)
                source = target
            else:
                return target

            # 5. Cache Singleton if decorated
            if getattr(source, ATTR_SINGLETON, False):
                self._singletons[cls] = instance
                if cls != target:
                    self._singletons[target] = instance

            return instance
        finally:
            self._stack.pop()

    def managed(self) -> List[Managed]:
        """Return the singletons created so far that have a lifecycle, oldest first."""
        unique = {id(obj): obj for obj in self._singletons.values() if isinstance(obj, Managed)}
        return list(unique.values())

    def _install_module(self, module: Module):
        """Recursively configures modules and sub-modules."""

        module_type = type(module)
        state = _module_state(module)
        installed = self._installed.setdefault(module_type, [])
        # Several modules may install the same one, so an identical copy is skipped
        if any(module == other or state == other_state for other, other_state in installed):
            return
        installed.append((module, state))

        mappings = dict(self._binder.mappings)
        providers = dict(self._provider_methods)

        module.configure(self._binder)

        self._scan_for_providers(module)

        self._check_conflicts(module_type, mappings, self._binder.mappings)
        self._check_conflicts(module_type, providers, self._provider_methods)

        for sub_module in getattr(module, "_sub_modules", []):
            self._install_module(sub_module)

    def _check_conflicts(self, module_type: Type[Module], before: dict, after: dict) -> None:
        """Refuse two differently configured copies of a module that bind the same type."""
        changed = {key for key, value in after.items() if key not in before or before[key] is not value}
        keys = self._module_keys.setdefault(module_type, set())
        for key in changed & keys:
            raise DuplicateBindingError(module_type, key)
        keys |= changed

    def _use_default(self, param: inspect.Parameter, param_type: Any) -> bool:
        """
        Whether to leave `param` to its default value. Something bound or provided is
        always injected, and so is a class of the app. Values such as int, Path or
        datetime are not, since building an empty one is never what was meant.
        """
        if param.default is inspect.Parameter.empty or self._is_registered(param_type):
            return False
        return not inspect.isclass(param_type) or param_type.__module__.split(".")[0] in sys.stdlib_module_names

    def _is_registered(self, cls: Any) -> bool:
        return cls in self._binder.mappings or cls in self._provider_methods

    def _registered_member(self, param_type: Any) -> Any:
        """For `X | None`, return X if it is bound or provided."""
        if get_origin(param_type) in (Union, UnionType) and not self._is_registered(param_type):
            for member in get_args(param_type):
                if self._is_registered(member):
                    return member
        return param_type

    def _evaluate(self, param_type: Any, module_name: str) -> Any:
        """Turn an annotation written as a string into the type it names, if possible."""
        if not isinstance(param_type, str) or self._is_registered(param_type):
            return param_type
        try:
            return eval(param_type, vars(sys.modules[module_name]))
        except Exception:
            return param_type

    def _resolve_params(
            self, params: Dict[str, Any], signature: inspect.Signature, module_name: str
    ) -> Dict[str, Any]:
        resolved = {}
        for name, param_type in params.items():
            param = signature.parameters[name]
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            param_type = self._registered_member(self._evaluate(param_type, module_name))
            if not self._use_default(param, param_type):
                resolved[name] = self.get(param_type)
        return resolved

    def _call_provider(self, method):
        """Executes a @provides method, injecting its parameters."""
        sig = inspect.signature(method)
        params = {
            name: p.annotation
            for name, p in sig.parameters.items()
            if name != 'self' and p.annotation is not inspect.Parameter.empty
        }
        return method(**self._resolve_params(params, sig, method.__module__))

    def _build_from_constructor(self, target: Type[T]) -> T:
        """Instantiates a class by injecting its __init__ arguments."""
        init_method = getattr(target, "__init__", None)
        params = getattr(init_method, ATTR_INJECT, {})

        sig = inspect.signature(target)
        if not params:
            params = {
                name: p.annotation
                for name, p in sig.parameters.items()
                if p.annotation is not inspect.Parameter.empty
            }

        return target(**self._resolve_params(params, sig, target.__module__))

    def _scan_for_providers(self, module: Module):
        """Finds all methods decorated with @provides in a module."""
        for _, method in inspect.getmembers(module, predicate=inspect.ismethod):
            if getattr(method, ATTR_PROVIDES, False):
                sig = inspect.signature(method)
                return_type = sig.return_annotation

                if return_type is inspect.Signature.empty:
                    raise TypeError(
                        f"Provider '{method.__name__}' in {type(module).__name__} missing return type hint.")

                self._provider_methods[return_type] = method
