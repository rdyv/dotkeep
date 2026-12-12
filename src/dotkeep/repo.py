"""The chezmoi source repo: git and chezmoi calls, and the checks that make unattended
commits safe."""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotkeep.config import Config
from dotkeep.shell import lines, out, run


@dataclass(frozen=True)
class Repo:
    src: Path
    host: str
    os: str
    lists: str

    def git(self, *args: str) -> str:
        return out("git", *args, cwd=self.src)

    def status(self) -> str:
        """git status --porcelain, unstripped: the first line can start with a space."""
        return run(
            "git", "status", "--porcelain", "--untracked-files=all", cwd=self.src
        ).stdout.rstrip("\n")

    def tracked_files(self) -> int:
        return len(lines(out("chezmoi", "managed", "--include", "files")))

    def hook_active(self) -> bool:
        hooks = Path(self.git("config", "core.hooksPath") or ".git/hooks")
        hook = (hooks if hooks.is_absolute() else self.src / hooks) / "pre-commit"
        return hook.is_file() and os.access(hook, os.X_OK)

    def push_remote(self) -> str:
        """The remote git push uses: the branch's pushRemote or upstream, else origin."""
        target = self.git("rev-parse", "--abbrev-ref", "@{push}")
        names = sorted(lines(self.git("remote")), key=len, reverse=True)
        return next((n for n in names if target.startswith(n + "/")), "origin")

    def public_push_url(self) -> str:
        """The first push URL of the push remote that anyone can clone, or "".

        An anonymous clone check succeeds only for a public repo. It ignores the user's git
        config, whose credential helpers and insteadOf rewrites would log in."""
        urls = lines(self.git("remote", "get-url", "--push", "--all", self.push_remote()))
        return next((url for url in urls if _anonymous_clone(public_url(url))), "")

    def encrypted_sample(self) -> Path | None:
        return next((p for p in self.src.rglob("encrypted_*.asc") if ".git" not in p.parts), None)

    def has_encrypted(self) -> bool:
        return self.encrypted_sample() is not None

    def gpg_unlocked(self) -> bool:
        """A background run must never open a pinentry window, so it checks gpg-agent first."""
        sample = self.encrypted_sample()
        if sample is None:
            return True
        unlock = ("gpg", "--batch", "--quiet", "--pinentry-mode", "error", "--decrypt", sample)
        return run(*unlock).returncode == 0


def _anonymous_clone(url: str) -> bool:
    if not url:
        return False
    anonymous = {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "true",
        "SSH_ASKPASS": "true",
    }
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", url],
            env=os.environ | anonymous,
            capture_output=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def gpg_key() -> tuple[str, str]:
    """chezmoi's encryption key and its expiry date, when there is one."""
    key = out("chezmoi", "execute-template", "{{ .chezmoi.config.gpg.recipient }}")
    if not key:
        return "", ""
    for line in out("gpg", "--list-keys", "--with-colons", key).splitlines():
        fields = line.split(":")
        if fields[0] == "pub" and len(fields) > 6 and fields[6]:
            return key, datetime.fromtimestamp(int(fields[6])).strftime("%Y-%m-%d")
    return key, ""


def public_url(remote: str) -> str:
    """The anonymous https form of an ssh or https remote, or "" for a local path."""
    if match := re.match(r"^(?:ssh://)?[^@/]+@([^:/]+)[:/](.+)$", remote):
        return f"https://{match[1]}/{match[2]}"
    if match := re.match(r"^https?://(?:[^@/]+@)?(.+)$", remote):
        return f"https://{match[1]}"
    return ""


def missing_tools() -> list[str]:
    return [tool for tool in ("chezmoi", "git") if shutil.which(tool) is None]


def host_name(config: Config) -> str:
    """The config's host, then chezmoi's host value, then the hostname."""
    if config.host:
        return config.host
    host = out("chezmoi", "execute-template", "{{ .host }}")
    if host and host != "<no value>":
        return host
    return platform.node().split(".")[0].lower()


def open_repo(config: Config) -> Repo | None:
    src = out("chezmoi", "source-path")
    if not src or not Path(src).is_dir():
        return None
    host = host_name(config)
    return Repo(
        src=Path(src),
        host=host,
        os=platform.system().lower(),
        lists=config.lists.format(host=host),
    )
