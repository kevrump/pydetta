import json
import os
import tomllib
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from pydetta.di import Module

C = TypeVar("C", bound=BaseModel)


def load_config(model: type[C], path: str | Path | None = None, env_prefix: str = "APP_") -> C:
    """
    Load settings into a Pydantic model.

    Values come from a .toml, .json or .yml file (.yml needs PyYAML) and from environment
    variables, which win. Two underscores go one level deeper: APP_DATABASE__URL sets
    `database.url`.
    """
    values = _read_file(Path(path)) if path else {}
    for name, value in os.environ.items():
        if name.startswith(env_prefix):
            _set(values, name.removeprefix(env_prefix).lower().split("__"), value)
    return model.model_validate(values)


def _read_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".toml":
        return tomllib.loads(text)
    if suffix == ".json":
        return json.loads(text)
    if suffix in (".yml", ".yaml"):
        try:
            import yaml
        except ImportError:
            raise ImportError("YAML config needs PyYAML. Install it with `pip install pyyaml`.") from None
        return yaml.safe_load(text) or {}
    raise ValueError(f"Unknown config format: {path.name}. Use .toml, .json or .yml.")


def _set(values: dict[str, Any], keys: list[str], value: str) -> None:
    *parents, last = keys
    for key in parents:
        if not isinstance(values.get(key), dict):
            values[key] = {}
        values = values[key]
    values[last] = value


class ConfigModule(Module):
    """Makes a config object injectable by its class."""

    def __init__(self, config: BaseModel):
        super().__init__()
        self.config = config

    def configure(self, binder):
        binder.bind(type(self.config), self.config)
