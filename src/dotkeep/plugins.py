"""Plugins: small bash files that record what chezmoi re-add cannot, and restore it.

A plugin has one of two shapes. A list plugin defines list(), which prints what is installed,
and can define install(). dotkeep saves the list and passes install() what the list has and the
machine lacks. Any other plugin defines capture(), which writes its own files, and can define
restore(). Built-in plugins ship in dotkeep/builtin. Your own live in ~/.dotkeep/plugins, and
one with the same name as a built-in replaces it. The config lists which plugins sync runs.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
from collections.abc import Generator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from importlib.resources import as_file, files
from importlib.resources.abc import Traversable
from pathlib import Path

from rich.markup import escape
from rich.status import Status

from dotkeep import guard, ui
from dotkeep.config import Config
from dotkeep.repo import Repo
from dotkeep.shell import run as run_command

MARK = "\x1e"
NAME = re.compile(r"^(?!enabled$)[a-z0-9][a-z0-9-]*$")
BUILTIN = files("dotkeep") / "builtin"
ACTION = re.compile(r"^(list|install|capture|restore)\s*\(\)", re.MULTILINE)
# A capture or list that takes longer is stuck, most often on a prompt nobody can answer.
TIMEOUT = 300
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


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
    files: tuple[str, ...] = ()

    @property
    def missing(self) -> list[str]:
        """What this machine lacks to run it: each missing required tool, and "one of" the any
        tools when none is installed."""
        missing = [tool for tool in self.requires if shutil.which(tool) is None]
        if self.any and not any(shutil.which(tool) for tool in self.any):
            missing.append("one of " + " or ".join(self.any))
        return missing

    @property
    def lists(self) -> bool:
        return "list" in self.actions

    @property
    def list_files(self) -> tuple[str, ...]:
        """Globs for the files the plugin writes to a machine's list folder."""
        return (f"{self.name}.txt",) if self.lists else self.files

    @property
    def can_restore(self) -> bool:
        return ("install" if self.lists else "restore") in self.actions

    @property
    def shape_problem(self) -> str:
        actions = self.actions
        if self.lists and actions & {"capture", "restore"}:
            return "mixes list() with capture() or restore(). Keep one pair."
        if "install" in actions and not self.lists:
            return "defines install() without list()"
        if "restore" in actions and "capture" not in actions:
            return "defines restore() without capture()"
        if not actions & {"list", "capture"}:
            return "defines neither list() nor capture()"
        return ""


def check(plugin: Plugin) -> str:
    """What stops the plugin from running: a bash syntax error or a wrong set of functions."""
    with as_file(plugin.source) as script:
        syntax = run_command("bash", "-n", script)
    if syntax.returncode != 0:
        return syntax.stderr.strip().splitlines()[0]
    return plugin.shape_problem


def parse(name: str, source: Traversable, builtin: bool) -> Plugin:
    """Reads the header, the comment lines at the top, and which actions the file defines."""
    summary, requires, either, owned = "", tuple[str, ...](), tuple[str, ...](), tuple[str, ...]()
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
        elif key == "lists":
            owned = tuple(value.split())
        elif key == "setting":
            setting, _, description = value.partition(" ")
            settings.append((setting, description.strip()))
    actions = frozenset(ACTION.findall(text))
    return Plugin(name, source, builtin, summary, requires, either, tuple(settings), actions, owned)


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
    """Runs a plugin's capture or restore. lists is the folder to read, this machine's by
    default. A capture shows a spinner, cannot read the terminal and stops after TIMEOUT. A
    restore keeps the terminal, because installers can ask for a password."""
    if missing := plugin.missing:
        ui.console.print(f"[dim]○ {plugin.name}: skipped, needs {', '.join(missing)}[/]")
        return 0
    if problem := check(plugin):
        ui.fail(f"{plugin.name} {problem}. See: dotkeep plugin show {plugin.name}")
        return 1
    if action == "restore" and not plugin.can_restore:
        ui.fail(f"{plugin.name} cannot restore. See: dotkeep plugin show {plugin.name}")
        return 1
    lists = lists or repo.lists
    (repo.src / lists).mkdir(parents=True, exist_ok=True)
    env = {
        "SRC": str(repo.src),
        "LISTS": lists,
        "OS": repo.os,
        "HOST": repo.host,
        "SKIP_ENCRYPTED": "true" if skip_encrypted else "false",
    } | config.plugin_env(plugin.name)
    if action == "restore":
        return _install(plugin, env, lists, repo) if plugin.lists else _call(plugin, "restore", env)

    declared = {setting for setting, _ in plugin.settings}
    for key in config.settings.get(plugin.name, {}):
        if key not in declared:
            ui.note(f"plugins.{plugin.name}.{key} is not a setting of {plugin.name}")
    before = guard.snapshot(repo.src)
    with tempfile.TemporaryDirectory() as tmp:
        items = Path(tmp) / "items"
        if plugin.lists:
            ui.step(plugin.summary or plugin.name)
            code = _call(plugin, "list", env, out=items)
        else:
            code = _call(plugin, "capture", env)
        if not _guarded(config, repo, plugin, before):
            return 1
        if code == 0 and plugin.lists:
            code = _save(plugin, items.read_bytes(), repo.src / lists, lists)
    return code


def _guarded(config: Config, repo: Repo, plugin: Plugin, before: guard.Snapshot) -> bool:
    paths = guard.changed(before, guard.snapshot(repo.src))
    others = config.lists.format(host="*")
    broken = guard.broken_rules(repo.src, paths, repo.lists, others, writes=not plugin.lists)
    if not broken:
        return True
    ui.fail(f"{plugin.name} changed what a plugin may not change:")
    for path, rule in broken:
        ui.errors.print(f"  {escape(path)} [dim]({escape(rule)})[/]")
    kept = guard.undo(repo.src, before, [path for path, _ in broken])
    if kept:
        ui.errors.print(f"Undid the rest. Check these by hand: {escape(', '.join(kept))}")
    else:
        ui.errors.print("Undid those changes.")
    return False


def _items(data: bytes) -> list[str]:
    """What list() printed: one item per line, sorted, without blanks and repeats. Raises
    ValueError for output that cannot be a list."""
    try:
        text = data.decode()
    except UnicodeDecodeError:
        raise ValueError("printed bytes that are not UTF-8 text") from None
    items: set[str] = set()
    for number, line in enumerate(text.splitlines(), 1):
        item = line.strip()
        if CONTROL.search(item):
            raise ValueError(f"printed a control character on line {number}: {item!r}")
        if item:
            items.add(item)
    return sorted(items)


def _save(plugin: Plugin, data: bytes, folder: Path, lists: str) -> int:
    """Writes what list() printed to <name>.txt. An empty list never replaces a full one: that
    is far more often a broken tool than a machine where everything was uninstalled."""
    path, shown = folder / f"{plugin.name}.txt", f"{lists}/{plugin.name}.txt"
    try:
        items = _items(data)
    except ValueError as error:
        ui.fail(f"{plugin.name}: list() {error}. Nothing was saved.")
        return 1
    saved = _items(path.read_bytes()) if path.exists() else []
    if not items and saved:
        ui.fail(
            f"{plugin.name}: list() printed nothing, but {shown} has {len(saved)} items, "
            "so it was kept. If you removed them all, delete the file."
        )
        return 1
    text = "".join(f"{item}\n" for item in items)
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
    ui.show(len(items), shown)
    return 0


def _install(plugin: Plugin, env: dict[str, str], lists: str, repo: Repo) -> int:
    """Passes install() the saved items that list() does not print, then runs list() again to
    check that each one is there now."""
    path = repo.src / lists / f"{plugin.name}.txt"
    if not path.exists():
        return 0
    ui.step(f"Installing: {plugin.summary or plugin.name}")
    try:
        wanted = _items(path.read_bytes())
        missing = [item for item in wanted if item not in _listed(plugin, env)]
        if missing:
            _call(plugin, "install", env, args=missing)
        still = [item for item in missing if item not in _listed(plugin, env)]
    except ValueError as error:
        ui.fail(f"{plugin.name}: {error}")
        return 1
    ui.show(len(missing) - len(still), "installed")
    if still:
        ui.fail(f"{plugin.name}: still missing after install(): {', '.join(still)}")
        return 1
    return 0


def _listed(plugin: Plugin, env: dict[str, str]) -> set[str]:
    with tempfile.TemporaryDirectory() as tmp:
        items = Path(tmp) / "items"
        if _call(plugin, "list", env, out=items) != 0:
            raise ValueError("list() failed")
        return set(_items(items.read_bytes()))


def _call(
    plugin: Plugin,
    function: str,
    env: dict[str, str],
    args: list[str] | None = None,
    out: Path | None = None,
) -> int:
    """Runs one function of the plugin in its own bash, and renders what it prints. out takes
    stdout instead, for list(). Only install() and restore() can use the terminal. The others
    run in their own session, so a prompt fails at once instead of waiting forever, and they
    are stopped after TIMEOUT."""
    attended = function in ("install", "restore")
    script = '. "$1"; . "$2"; out=$3; shift 3; if [[ $out ]]; then "$@" > "$out"; else "$@"; fi'
    with ExitStack() as stack:
        prelude, source = stack.enter_context(_files(plugin.source))
        status = None
        if not attended:
            status = stack.enter_context(ui.console.status(f"[dim]{escape(plugin.name)}[/]"))
        process = subprocess.Popen(
            ["bash", "-c", script, plugin.name, prelude, source, str(out or ""), function]
            + (args or []),
            stdin=None if attended else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=os.environ | env,
            start_new_session=not attended,
        )
        stopped = threading.Event()

        def stop() -> None:
            stopped.set()
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)

        timer = threading.Timer(TIMEOUT, stop)
        if not attended:
            timer.start()
        try:
            assert process.stdout is not None
            for line in process.stdout:
                _render(line.rstrip("\n"), status)
            code = process.wait()
        finally:
            timer.cancel()
            if not attended and process.poll() is None:
                stop()
    if stopped.is_set():
        ui.fail(
            f"{plugin.name}: {function}() ran longer than {TIMEOUT // 60} minutes and was stopped"
        )
        return 1
    return code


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
