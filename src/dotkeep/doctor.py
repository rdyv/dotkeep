"""dotkeep doctor: every check that sync, update and daemon rely on, in one list."""

from __future__ import annotations

import shutil

from dotkeep import config, daemon, plugins, ui
from dotkeep.config import Config, ConfigError
from dotkeep.repo import Repo, open_repo
from dotkeep.shell import tilde

REQUIRED = {"chezmoi": "tracks the files", "git": "commits and pushes"}
OPTIONAL = {
    "gitleaks": "the pre-commit hook blocks every commit without it",
    "gpg": "encrypts secrets and the Claude MCP servers",
    "pass": "dotkeep secret",
}


def run() -> bool:
    """Prints each check. Returns False when one would make sync or update fail."""
    failed = False

    def check(state: bool | None, name: str, detail: str) -> None:
        nonlocal failed
        failed = failed or state is False
        ui.check(state, name, detail)

    ui.step("Tools")
    for tool, why in REQUIRED.items():
        check(shutil.which(tool) is not None, tool, why)
    for tool, why in OPTIONAL.items():
        found = shutil.which(tool) is not None
        check(found if tool == "gitleaks" else (True if found else None), tool, why)

    ui.step("Config")
    try:
        settings = config.load()
        detail = tilde(settings.file) if settings.file.exists() else "defaults, run dotkeep init"
        check(True if settings.file.exists() else None, "config", detail)
    except ConfigError as error:
        check(False, "config", str(error))
        settings = Config(root=config.root())

    repo = open_repo(settings) if shutil.which("chezmoi") else None
    ui.step("Repo")
    if repo is None:
        check(False, "source", "no chezmoi source directory, run: chezmoi init")
        return not failed
    check(True, "source", tilde(repo.src))
    _repo_checks(repo, check)

    ui.step("Plugins")
    found = plugins.available(settings)
    for name in settings.plugins:
        plugin = found.get(name)
        if plugin is None:
            check(False, name, "unknown, remove it from plugins.enabled")
        elif problem := plugins.check(plugin):
            check(False, name, problem)
        elif plugin.missing:
            check(None, name, f"skipped, needs {', '.join(plugin.missing)}")
        else:
            check(True, name, plugin.summary)

    ui.step("Background")
    every = settings.interval_hours
    check(
        True if daemon.enabled() else None,
        "daemon",
        f"on, every {every}h" if daemon.enabled() else "off",
    )
    if repo.has_encrypted():
        unlocked = repo.gpg_unlocked()
        detail = "unlocked" if unlocked else "locked, background runs skip encrypted files"
        check(True if unlocked else None, "gpg key", detail)
    return not failed


def _repo_checks(repo: Repo, check: ui.Check) -> None:
    origin = repo.git("remote", "get-url", "origin")
    check(bool(origin), "origin", origin or "none, add one with: git remote add origin <url>")
    upstream = repo.git("rev-parse", "--abbrev-ref", "@{u}")
    check(bool(upstream), "upstream", upstream or "none, run: git push -u origin HEAD")
    if origin:
        public = repo.public_push_url()
        check(not public, "private", f"{public} is public" if public else "push remote is private")
    check(
        repo.hook_active(),
        "hook",
        "pre-commit hook on" if repo.hook_active() else "run: dotkeep init",
    )
