"""What needs attention, for dotkeep status and dotkeep fix."""

from __future__ import annotations

from dotkeep.config import Config
from dotkeep.repo import Repo
from dotkeep.shell import lines, run

# A failed run stops counting once a later run of one of these kinds succeeds.
RESOLVED_BY = {
    "sync": ("sync", "daemon"),
    "update": ("update", "daemon"),
    "daemon": ("daemon", "sync"),
}


def open_failure(config: Config, kind: str) -> bool:
    """True when the last run of this kind failed and no later run fixed it. Records start with
    a sortable "YYYY-MM-DD HH:MM" stamp."""
    last = config.last(kind)
    if "failed" not in last:
        return False
    for other in RESOLVED_BY[kind]:
        record = config.last(other)
        if other != kind and record != "never" and "failed" not in record:
            if record[:16] >= last[:16]:
                return False
    return True


def rebase_stuck(repo: Repo) -> bool:
    git_dir = repo.src / ".git"
    return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()


def waiting_scripts() -> int:
    return len(lines(run("chezmoi", "status", "--include", "scripts").stdout))


def problems(config: Config, repo: Repo) -> list[str]:
    """Each thing dotkeep fix can repair. Ahead and behind compare with the last fetch."""
    found: list[str] = []
    if rebase_stuck(repo):
        found.append("a pull was left half done")
    if ahead := int(repo.git("rev-list", "--count", "@{u}..HEAD") or 0):
        found.append(f"{ahead} commits not pushed")
    if behind := int(repo.git("rev-list", "--count", "HEAD..@{u}") or 0):
        found.append(f"{behind} commits from other machines not applied")
    if scripts := waiting_scripts():
        found.append(f"{scripts} restore scripts waiting")
    for kind in RESOLVED_BY:
        if open_failure(config, kind):
            found.append(f"last {kind} {config.last(kind)[18:]}")
    return found
