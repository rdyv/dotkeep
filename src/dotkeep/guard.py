"""What a plugin may change in the chezmoi source. sync commits whatever is left there, so each
capture is checked before the next plugin runs, and what breaks a rule is undone."""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

from dotkeep.shell import run

Snapshot = dict[str, tuple[str, int, int]]


def snapshot(src: Path) -> Snapshot:
    """Each changed or new file with its git status, modification time and size. The time and
    size show a second change to a file that was already changed."""
    found: Snapshot = {}
    status = run("git", "status", "--porcelain=v1", "-z", "--untracked-files=all", cwd=src)
    entries = iter(status.stdout.split("\0"))
    for entry in entries:
        if not entry:
            continue
        code, path = entry[:2], entry[3:]
        if code[0] in "RC":
            next(entries, None)
        stat = (src / path).stat() if (src / path).exists() else None
        found[path] = (code, stat.st_mtime_ns, stat.st_size) if stat else (code, 0, -1)
    return found


def changed(before: Snapshot, after: Snapshot) -> list[str]:
    return sorted({p for p in after if before.get(p) != after[p]} | (before.keys() - after.keys()))


def broken_rules(
    src: Path, paths: list[str], own: str, others: str, writes: bool
) -> list[tuple[str, str]]:
    """Each changed path that breaks a rule, with the rule. own is this machine's list folder
    and others a glob for every machine's. writes is False for a list plugin: dotkeep saves what
    list() prints, so the plugin itself changes nothing."""
    depth = len(Path(others).parts)
    broken: list[tuple[str, str]] = []
    for path in paths:
        folder = "/".join(Path(path).parts[:depth])
        if not writes:
            broken.append((path, "list() may not write to the repo"))
        elif not (src / path).exists():
            broken.append((path, "plugins may not delete files"))
        elif Path(path).parts[0].startswith(".chezmoi"):
            broken.append((path, "this file belongs to chezmoi"))
        elif fnmatch(folder, others) and folder != own:
            broken.append((path, "this is another machine's list folder"))
    return broken


def undo(src: Path, before: Snapshot, paths: list[str]) -> list[str]:
    """Puts back each path as the last commit has it, or removes it when the commit lacks it.
    A path that was already changed before the plugin ran cannot be put back, so it is returned
    for you to check."""
    kept: list[str] = []
    for path in paths:
        if path in before:
            kept.append(path)
        elif run("git", "cat-file", "-e", f"HEAD:{path}", cwd=src).returncode == 0:
            run("git", "restore", "--source=HEAD", "--staged", "--worktree", "--", path, cwd=src)
        else:
            (src / path).unlink(missing_ok=True)
    return kept
