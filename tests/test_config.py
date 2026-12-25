import pytest
from pydantic import BaseModel, ValidationError

from pydetta.config import ConfigModule, load_config
from pydetta.di import Injector


class Database(BaseModel):
    url: str
    size: int = 5


class Config(BaseModel):
    name: str = "app"
    database: Database


@pytest.mark.parametrize(
    ("file", "text"),
    [
        ("c.toml", '[database]\nurl = "a"\nsize = 7'),
        ("c.json", '{"database": {"url": "a", "size": 7}}'),
    ],
)
def test_file_and_environment(tmp_path, monkeypatch, file, text):
    path = tmp_path / file
    path.write_text(text)
    assert load_config(Config, path) == Config(database=Database(url="a", size=7))

    monkeypatch.setenv("APP_DATABASE__URL", "from-env")
    monkeypatch.setenv("APP_NAME", "other")
    assert load_config(Config, path) == Config(name="other", database=Database(url="from-env", size=7))
    assert load_config(Config).database.size == 5


def test_invalid_config_is_refused(tmp_path):
    with pytest.raises(ValidationError):
        load_config(Config)
    with pytest.raises(ValueError, match="Unknown config format"):
        (tmp_path / "c.ini").write_text("")
        load_config(Config, tmp_path / "c.ini")


def test_config_can_be_injected():
    config = Config(database=Database(url="a"))

    class Service:
        def __init__(self, config: Config):
            self.config = config

    assert Injector([ConfigModule(config)]).get(Service).config is config
