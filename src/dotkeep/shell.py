"""Running other programs, and showing paths."""

from __future__ import annotations

import subprocess
from pathlib import Path

HOME = Path.home()


def run(*args: str | Path, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(a) for a in args], cwd=cwd, text=True, capture_output=True)


def out(*args: str | Path, cwd: Path | None = None) -> str:
    """Stdout of a command, or an empty string when it fails."""
    result = run(*args, cwd=cwd)
    return result.stdout.strip() if result.returncode == 0 else ""


def passthrough(*args: str | Path, cwd: Path | None = None) -> bool:
    """Runs a command with the terminal attached, and says whether it succeeded."""
    return subprocess.run([str(a) for a in args], cwd=cwd).returncode == 0


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def tilde(path: Path | str) -> str:
    text, home = str(path), str(HOME)
    return "~" + text[len(home) :] if text == home or text.startswith(home + "/") else text


def expand(text: str) -> str:
    return str(HOME) + text[1:] if text == "~" or text.startswith("~/") else text


class Failure(Exception):
    """Stops a command with a message. dotkeep prints it and exits with the code."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code
