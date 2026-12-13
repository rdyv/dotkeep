"""~/.dotkeep: the config file, your plugins, state and logs, all in one folder."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

import tomlkit

from dotkeep.shell import HOME, expand

Settings = dict[str, Any]

MOVED = {"sync.plugins": "plugins.enabled", "sync.message": "sync.commit_message", "auto": "daemon"}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    root: Path
    plugins: list[str] = field(default_factory=lambda: ["watch"])
    lists: str = ".dotkeep/hosts/{host}"
    commit_message: str = "chore: sync {host} {date}"
    host: str = ""
    interval_hours: int = 6
    settings: dict[str, Settings] = field(default_factory=lambda: {})

    @property
    def file(self) -> Path:
        return self.root / "config.toml"

    @property
    def plugin_dir(self) -> Path:
        return self.root / "plugins"

    @property
    def state_dir(self) -> Path:
        return self.root / "state"

    @property
    def log(self) -> Path:
        return self.root / "logs" / "daemon.log"

    @property
    def tracked(self) -> list[Path]:
        """What chezmoi keeps of this folder. State and logs belong to one machine."""
        return [p for p in (self.file, self.plugin_dir) if p.exists()]

    def record(self, kind: str, message: str) -> None:
        """Remembers how the last sync, update or daemon run ended, for dotkeep status."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        (self.state_dir / f"last-{kind}").write_text(f"{stamp}  {message}\n")

    def last(self, kind: str) -> str:
        path = self.state_dir / f"last-{kind}"
        return path.read_text().strip() if path.exists() else "never"

    def plugin_env(self, name: str) -> dict[str, str]:
        """[plugins.<name>] settings as PLUGIN_<KEY> variables. Lists become one item per line."""
        env: dict[str, str] = {}
        for key, value in self.settings.get(name, {}).items():
            items: list[Any] = value if isinstance(value, list) else [value]  # pyright: ignore[reportUnknownVariableType]
            text = "\n".join(_text(item) for item in items)
            env["PLUGIN_" + key.upper().replace("-", "_")] = text
        return env


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return expand(str(value))


def root() -> Path:
    return Path(os.environ.get("DOTKEEP_HOME") or HOME / ".dotkeep")


def load(base: Path | None = None) -> Config:
    base = base or root()
    path = base / "config.toml"
    if not path.exists():
        return Config(root=base)
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path}: {error}") from None
    for old, new in MOVED.items():
        table, _, key = old.rpartition(".")
        if key in (data.get(table, {}) if table else data):
            raise ConfigError(f"{path}: {old} is now {new}")
    sync: Settings = data.get("sync", {})
    daemon: Settings = data.get("daemon", {})
    plugins: Settings = dict(data.get("plugins", {}))
    defaults = Config(root=base)
    enabled = _strings(plugins.pop("enabled", defaults.plugins), "plugins.enabled")
    for name, value in plugins.items():
        if not isinstance(value, dict):
            raise ConfigError(f"{path}: plugins.{name} must be a [plugins.{name}] table")
    return Config(
        root=base,
        plugins=enabled,
        lists=str(sync.get("lists", defaults.lists)),
        commit_message=str(sync.get("commit_message", defaults.commit_message)),
        host=str(data.get("host", "")),
        interval_hours=int(daemon.get("interval_hours", defaults.interval_hours)),
        settings=plugins,
    )


def _strings(value: Any, key: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):  # pyright: ignore[reportUnknownVariableType]
        raise ConfigError(f"{key} must be a list of plugin names")
    return list(value)  # pyright: ignore[reportUnknownArgumentType]


def create(config: Config) -> bool:
    """Writes the commented default config. Returns False when one exists."""
    if config.file.exists():
        return False
    config.root.mkdir(parents=True, exist_ok=True)
    config.file.write_text((files("dotkeep") / "data" / "config.toml").read_text())
    return True


def set_plugins(config: Config, names: list[str]) -> None:
    """Rewrites plugins.enabled and keeps the rest of the file, comments included."""
    create(config)
    document = tomlkit.parse(config.file.read_text())
    document.setdefault("plugins", tomlkit.table())["enabled"] = names
    config.file.write_text(tomlkit.dumps(document))  # pyright: ignore[reportUnknownMemberType]
