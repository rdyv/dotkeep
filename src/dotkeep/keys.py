"""The keys a new machine needs before chezmoi can clone and decrypt the repo: an SSH key the
remote accepts, and the GPG key the repo encrypts with. Neither is in the repo, so dotkeep asks
for the files and installs them."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from rich.prompt import Prompt

from dotkeep import ui
from dotkeep.repo import gpg_key
from dotkeep.shell import HOME, Failure, expand, passthrough, run

SSH = HOME / ".ssh"
SSH_URL = re.compile(r"^(ssh://|[^@/:]+@[^:/]+:)")


def ensure_ssh(repo: str) -> None:
    """Loads the keys in ~/.ssh into the agent, or copies one in first, until git can read the
    repo. ssh-add asks for the passphrase, and stores it in the Keychain on macOS."""
    if not SSH_URL.match(repo) or _can_read(repo):
        return
    ui.step(f"SSH access to {repo}")
    keys = _private_keys()
    if not keys:
        path = _ask_file(
            "Path to your SSH private key, such as /Volumes/usb/id_ed25519",
            f"No SSH key in {SSH}. Copy one there, then run this again.",
        )
        SSH.mkdir(mode=0o700, exist_ok=True)
        target = SSH / path.name
        shutil.copyfile(path, target)
        target.chmod(0o600)
        ui.show(1, f"~/.ssh/{path.name}", "copied")
        keys = [target]
    passthrough(
        *(["ssh-add", "--apple-use-keychain"] if sys.platform == "darwin" else ["ssh-add"]), *keys
    )
    if not _can_read(repo):
        raise Failure(f"SSH still cannot read {repo}. Check with: ssh -T git@github.com")
    ui.ok("SSH can read the repo")


def ensure_gpg() -> None:
    """Imports the secret key chezmoi encrypts with, when this machine lacks it, and trusts it
    fully, so chezmoi encrypt works without a prompt."""
    key, _ = gpg_key()
    if not key or _has_secret(key):
        return
    ui.step(f"GPG key {key}")
    if shutil.which("gpg") is None:
        raise Failure("The repo encrypts with GPG. Install gpg, then run this again.")
    path = _ask_file(
        "Path to the exported secret key, such as /Volumes/usb/secret-key.asc",
        f"This machine lacks the secret key {key}. Import it with gpg --import, then run this "
        "again.",
    )
    if not passthrough("gpg", "--import", path):
        raise Failure(f"gpg could not import {path}.")
    if not _has_secret(key):
        raise Failure(f"{path} does not hold the secret key {key}.")
    fingerprints = [
        line.split(":")[9]
        for line in run("gpg", "--list-keys", "--with-colons", key).stdout.splitlines()
        if line.startswith("fpr:")
    ]
    if fingerprints:
        trust = "".join(f"{fingerprint}:6:\n" for fingerprint in fingerprints[:1])
        subprocess.run(["gpg", "--import-ownertrust"], input=trust, text=True, capture_output=True)
    ui.ok(f"GPG key {key} imported and trusted")


def _can_read(repo: str) -> bool:
    """git ls-remote with an SSH that never prompts. A new host key is accepted, so the clone
    after it does not stop at a yes or no question."""
    env = os.environ | {
        "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", repo], env=env, capture_output=True, timeout=30
        )
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def _private_keys() -> list[Path]:
    if not SSH.is_dir():
        return []
    return [
        path
        for path in sorted(SSH.glob("id_*"))
        if path.suffix != ".pub" and path.is_file() and "PRIVATE KEY" in _first_line(path)
    ]


def _first_line(path: Path) -> str:
    try:
        with path.open(errors="replace") as file:
            return file.readline()
    except OSError:
        return ""


def _has_secret(key: str) -> bool:
    return run("gpg", "--list-secret-keys", key).returncode == 0


def _ask_file(question: str, hint: str) -> Path:
    """Asks until the answer is a file. Without a terminal, stops with what to do instead."""
    if not sys.stdin.isatty():
        raise Failure(hint)
    while True:
        answer = Prompt.ask(f"{question}, or Enter to stop", default="", console=ui.console)
        if not answer:
            raise Failure(hint)
        path = Path(expand(answer.strip()))
        if path.is_file():
            return path
        ui.note(f"{path} is not a file")
