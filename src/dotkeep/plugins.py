"""Plugins: small bash files that capture what chezmoi re-add cannot, and restore it.

A plugin defines capture(), which sync runs, and can define restore(), which restore runs.
Built-in plugins ship in dotkeep/builtin. Your own live in ~/.dotkeep/plugins, and one with the
same name as a built-in replaces it. The config lists which plugins sync runs, in order.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from importlib.resources import as_file, files
from importlib.resources.abc import Traversable
from pathlib import Path

from rich.markup import escape
from rich.status import Status

from dotkeep import ui
from dotkeep.config import Config
from dotkeep.repo import Repo

MARK = "\x1e"
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
BUILTIN = files("dotkeep") / "builtin"
ACTION = re.compile(r"^(capture|restore)\s*\(\)", re.MULTILINE)


@dataclass(frozen=True)
class Plugin:
    name: str
    source: Traversable
    builtin: bool
    summary: str = ""
    requires: tuple[str, ...] = ()
    any: tuple[str, ...] = ()
    settings: tuple[tuple[str, str], ...] = ()
    actions: frozenset[str] = frozenset()

    @property
    def missing(self) -> list[str]:
        """What this machine lacks to run it: each missing required tool, and "one of" the any
        tools when none is installed."""
        missing = [tool for tool in self.requires if shutil.which(tool) is None]
        if self.any and not any(shutil.which(tool) for tool in self.any):
            missing.append("one of " + " or ".join(self.any))
        return missing


def parse(name: str, source: Traversable, builtin: bool) -> Plugin:
    """Reads the header, the comment lines at the top, and which actions the file defines."""
    summary, requires, either = "", tuple[str, ...](), tuple[str, ...]()
    settings: list[tuple[str, str]] = []
    text = source.read_text()
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        key, sep, value = line[1:].partition(":")
        key, value = key.strip(), value.strip()
        if not sep:
            continue
        if key == "summary":
            summary = value
        elif key == "requires":
            requires = tuple(value.split())
        elif key == "any":
            either = tuple(value.split())
        elif key == "setting":
            setting, _, description = value.partition(" ")
            settings.append((setting, description.strip()))
    actions = frozenset(ACTION.findall(text))
    return Plugin(name, source, builtin, summary, requires, either, tuple(settings), actions)


def available(config: Config) -> dict[str, Plugin]:
    """Every plugin by name. Your own replace built-in ones with the same name."""
    found: dict[str, Plugin] = {}
    for entry in sorted(BUILTIN.iterdir(), key=lambda e: e.name):
        if entry.name.endswith(".sh") and NAME.match(entry.name[:-3]):
            found[entry.name[:-3]] = parse(entry.name[:-3], entry, builtin=True)
    if config.plugin_dir.is_dir():
        # The name check also skips the ._ files macOS writes on some drives.
        for path in sorted(config.plugin_dir.glob("*.sh")):
            if NAME.match(path.stem):
                found[path.stem] = parse(path.stem, path, builtin=False)
    return found


def create(config: Config, name: str, summary: str) -> Path:
    path = config.plugin_dir / f"{name}.sh"
    path.parent.mkdir(parents=True, exist_ok=True)
    template = (files("dotkeep") / "data" / "plugin.sh").read_text()
    path.write_text(template.replace("{name}", name).replace("{summary}", summary))
    return path


def run_enabled(config: Config, repo: Repo, skip_encrypted: bool) -> bool:
    """Runs the plugins the config lists, in order. Stops at the first failure, so a broken
    plugin can never commit a half-written list."""
    plugins = available(config)
    if unknown := [name for name in config.plugins if name not in plugins]:
        ui.fail(f"Unknown plugins in {config.file}: {', '.join(unknown)}. See: dotkeep plugin list")
        return False
    for name in config.plugins:
        code = run(config, repo, plugins[name], "capture", skip_encrypted)
        if code != 0:
            ui.fail(f"Plugin {name} failed with exit code {code}. Nothing was committed.")
            return False
    return True


def run(
    config: Config,
    repo: Repo,
    plugin: Plugin,
    action: str,
    skip_encrypted: bool,
    lists: str | None = None,
) -> int:
    """Runs one action of a plugin. A capture shows a spinner. A restore keeps the terminal,
    because installers can ask for a password. lists is the folder to read, this machine's by
    default."""
    if missing := plugin.missing:
        ui.console.print(f"[dim]○ {plugin.name}: skipped, needs {', '.join(missing)}[/]")
        return 0
    if action not in plugin.actions:
        ui.fail(f"{plugin.name} has no {action}() function. See: dotkeep plugin show {plugin.name}")
        return 1
    lists = lists or repo.lists
    (repo.src / lists).mkdir(parents=True, exist_ok=True)
    variables = {
        "SRC": str(repo.src),
        "LISTS": lists,
        "OS": repo.os,
        "HOST": repo.host,
        "SKIP_ENCRYPTED": "true" if skip_encrypted else "false",
    } | config.plugin_env(plugin.name)
    with ExitStack() as stack:
        prelude, script = stack.enter_context(_files(plugin.source))
        status = None
        if action == "capture":
            status = stack.enter_context(ui.console.status(f"[dim]{escape(plugin.name)}[/]"))
        process = subprocess.Popen(
            ["bash", "-c", '. "$1"; . "$2"; "$3"', plugin.name, str(prelude), str(script), action],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=os.environ | variables,
        )
        assert process.stdout is not None
        for line in process.stdout:
            _render(line.rstrip("\n"), status)
        return process.wait()


@contextmanager
def _files(source: Traversable) -> Generator[tuple[Path, Path]]:
    with (
        as_file(files("dotkeep") / "data" / "prelude.sh") as prelude,
        as_file(source) as script,
    ):
        yield prelude, script


def _render(line: str, status: Status | None) -> None:
    """Plugin helpers print one line each, marked with \\x1e. Anything else is shown dimmed."""
    if not line.startswith(MARK):
        ui.console.print(f"  [dim]{escape(line)}[/]")
        return
    kind, *fields = line[1:].split("\t")
    if kind == "step":
        ui.step(fields[0])
        if status:
            status.update(f"[dim]{escape(fields[0])}[/]")
    elif kind == "show":
        ui.show(fields[0], fields[1], fields[2] if len(fields) > 2 else "")
    elif kind == "note":
        ui.note(fields[0])


def useful(config: Config) -> list[Plugin]:
    """Built-in plugins this machine has the tools for, and which are not enabled yet. Only
    plugins that name tools count, so one that always runs is never suggested."""
    return [
        p
        for p in available(config).values()
        if p.builtin and (p.requires or p.any) and not p.missing and p.name not in config.plugins
    ]
