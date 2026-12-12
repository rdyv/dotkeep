"""A throwaway machine: its own HOME, a chezmoi repo and a local bare remote."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    not all(shutil.which(t) for t in ("chezmoi", "git", "gitleaks")),
    reason="needs chezmoi, git and gitleaks",
)


@dataclass
class Machine:
    home: Path
    env: dict[str, str]
    src: Path
    remote: Path

    def dotkeep(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "dotkeep", *args],
            env=self.env,
            text=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
        )

    @property
    def config(self) -> Path:
        return self.home / ".dotkeep/config.toml"

    def configure(self, text: str) -> None:
        """Appends TOML to the config that init wrote."""
        self.config.write_text(self.config.read_text() + "\n" + text)

    def remote_files(self) -> str:
        return self.git("show", "--name-only", "--format=", "HEAD", cwd=self.remote)

    def remote_subject(self) -> str:
        return self.git("log", "-1", "--format=%s", cwd=self.remote)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=cwd or self.src,
            env=self.env,
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()


@pytest.fixture
def machine(tmp_path: Path) -> Iterator[Machine]:
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "DOTKEEP_HOME"} | {
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": str(tmp_path / "gitconfig"),
        "NO_COLOR": "1",
        "COLUMNS": "200",
    }
    for key, value in [
        ("user.name", "smoke"),
        ("user.email", "smoke@example.com"),
        ("init.defaultBranch", "main"),
    ]:
        subprocess.run(["git", "config", "--global", key, value], env=env, check=True)
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], env=env, check=True)
    subprocess.run(["chezmoi", "init"], env=env, check=True, capture_output=True)
    src = home / ".local/share/chezmoi"
    m = Machine(home, env, src, remote)
    m.git("remote", "add", "origin", str(remote))
    m.git("commit", "-q", "--allow-empty", "-m", "chore: init")
    m.git("push", "-q", "-u", "origin", "main")
    yield m
