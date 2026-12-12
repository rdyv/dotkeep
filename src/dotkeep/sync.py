"""sync takes $HOME into the repo and pushes. update pulls and applies the repo to $HOME.
restore installs what a machine's lists record."""

from __future__ import annotations

import filecmp
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from rich.markup import escape
from rich.prompt import Confirm, Prompt

from dotkeep import health, plugins, ui
from dotkeep.config import Config
from dotkeep.repo import Repo
from dotkeep.shell import HOME, Failure, lines, out, passthrough, run, tilde


def sync(
    config: Config,
    repo: Repo,
    message: str | None,
    yes: bool,
    background: bool,
    dry_run: bool = False,
) -> None:
    """A dry run captures into the repo and shows the changes, but never commits or pushes. It
    also leaves symlinks in $HOME alone."""
    if not dry_run:
        if not repo.hook_active():
            raise Failure(f"No pre-commit hook in {tilde(repo.src)}. Run: dotkeep init")
        if url := repo.public_push_url():
            raise Failure(f"{url} is a public repo. dotkeep only pushes to private ones.")
    skip_encrypted = background and not repo.gpg_unlocked()

    if not dry_run:
        restore_symlinks()
    readd(repo, skip_encrypted)
    track_settings(config)
    if not plugins.run_enabled(config, repo, skip_encrypted):
        config.record("sync", "failed: plugin")
        raise Failure("Fix the plugin, or remove it from sync.plugins.")

    changes = repo.status()
    ui.console.print()
    if dry_run:
        if changes:
            ui.changes(changes)
        ui.console.print(f"[dim]Dry run: nothing committed. The changes stay in {repo.src}.[/]")
        return
    if changes:
        ui.changes(changes)
        if templates := untracked_templates(repo):
            ui.console.print(f"\n[dim]Not captured automatically (templates): {templates}[/]")
        ui.console.print()
        commit(config, repo, message or ask_message(config, repo, yes or background))
    push(config, repo, background)


def restore_symlinks() -> None:
    """A tool that saves through a symlink by writing a fresh file replaces the link with a copy,
    and re-add cannot see that. An unchanged copy is safe to turn back into the link."""
    ui.step("Checking tracked symlinks")
    links = lines(out("chezmoi", "managed", "--include", "symlinks"))
    for rel in links:
        target = HOME / rel
        if not target.is_file() or target.is_symlink():
            continue
        dest = Path(out("chezmoi", "cat", str(target)))
        dest = dest if dest.is_absolute() else target.parent / dest
        if dest.is_file() and filecmp.cmp(target, dest, shallow=False):
            run("chezmoi", "apply", "--force", str(target))
            ui.console.print(f"  [green]restored[/] symlink ~/{escape(rel)}")
        else:
            ui.fail(f"~/{rel} is a file now and differs from {dest}, merge by hand")
    ui.show(len(links), "tracked symlinks")


def readd(repo: Repo, skip_encrypted: bool) -> None:
    ui.step("Re-adding modified files")
    command = ["chezmoi", "re-add"] + (["--exclude", "encrypted"] if skip_encrypted else [])
    if not passthrough(*command):
        raise Failure("chezmoi re-add failed")
    if skip_encrypted:
        ui.note("GPG key locked, encrypted files skipped")
    ui.show(repo.tracked_files(), "tracked files")


def track_settings(config: Config) -> None:
    """The config and your plugins travel with your dotfiles, so every machine runs the same."""
    if not config.tracked:
        return
    ui.step("Backing up dotkeep settings")
    if not passthrough("chezmoi", "add", *config.tracked):
        raise Failure(f"chezmoi add {tilde(config.root)} failed")
    for path in config.tracked:
        count = len(list(path.glob("*.sh"))) if path.is_dir() else 1
        ui.show(count, tilde(path))


def untracked_templates(repo: Repo) -> str:
    """Templates cannot be reversed, so re-add skips them and they need capturing by hand."""
    found = [
        str(p.relative_to(repo.src))
        for p in repo.src.rglob("*.tmpl")
        if not p.relative_to(repo.src).parts[0].startswith(".") and not p.name.startswith("run_")
    ]
    return ", ".join(sorted(found))


def ask_message(config: Config, repo: Repo, yes: bool) -> str:
    default = config.message.format(host=repo.host, date=date.today())
    if yes:
        return default
    if not sys.stdin.isatty():
        raise Failure("Non-interactive, re-run with --yes to commit.")
    try:
        return Prompt.ask("Commit message", default=default, console=ui.console)
    except (KeyboardInterrupt, EOFError):
        raise Failure(f"Aborted. Left uncommitted in {tilde(repo.src)}", code=0) from None


def commit(config: Config, repo: Repo, message: str) -> None:
    run("git", "add", "-A", cwd=repo.src)
    if not passthrough("git", "commit", "-q", "-m", message, cwd=repo.src):
        config.record("sync", "failed: commit rejected by the pre-commit hook")
        raise Failure("Commit rejected. Fix what the hook reported above, then re-run.")


# A background run retries this often, this many seconds apart, so a network blip heals itself.
RETRIES = 2
RETRY_WAIT = 30


def push(config: Config, repo: Repo, background: bool = False) -> None:
    """Other machines push too, so rebase onto them first. Their lists live in their own
    folders, so a conflict means both machines changed the same tracked file."""
    retries = RETRIES if background else 0
    before = repo.git("rev-parse", "@{u}")
    pull(config, repo, "sync", retries=retries)
    after = repo.git("rev-parse", "@{u}")
    incoming = int(repo.git("rev-list", "--count", f"{before}..{after}") or 0)
    ahead = int(repo.git("rev-list", "--count", "@{u}..HEAD") or 0)
    if ahead:
        pushed = run("git", "push", "-q", cwd=repo.src)
        for _ in range(retries):
            if pushed.returncode == 0:
                break
            time.sleep(RETRY_WAIT)
            pushed = run("git", "push", "-q", cwd=repo.src)
        if pushed.returncode != 0:
            reason = last_line(pushed.stderr)
            config.record("sync", f"failed: push, {reason}")
            raise Failure(f"Push failed: {reason}")
        head = repo.git("rev-parse", "--short", "HEAD")
        ui.ok(f"Pushed [bold]{head}[/]")
        config.record("sync", f"ok, pushed {head}")
    else:
        ui.console.print("[dim]Nothing changed.[/]")
        config.record("sync", "ok, nothing changed")
    if incoming:
        ui.note(f"{incoming} new commits from other machines. Run: dotkeep update")


def pull(config: Config, repo: Repo, kind: str, *options: str, retries: int = 0) -> None:
    """Rebases onto the remote. A conflict names the files and never retries. Any other failure,
    such as a network or login error, is retried, then reported with git's own words."""
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(RETRY_WAIT)
        result = run("git", "pull", "--rebase", "-q", *options, cwd=repo.src)
        if result.returncode == 0:
            return
        conflicts = lines(repo.git("diff", "--name-only", "--diff-filter=U"))
        if health.rebase_stuck(repo):
            run("git", "rebase", "--abort", cwd=repo.src)
        if conflicts:
            config.record(kind, f"failed: pull conflict in {', '.join(conflicts)}")
            raise Failure(
                f"Pull failed: another machine changed {', '.join(conflicts)}. "
                f"Resolve it in {repo.src}, then re-run."
            )
        if attempt == retries:
            reason = last_line(result.stderr)
            config.record(kind, f"failed: pull, {reason}")
            raise Failure(f"Pull failed: {reason}")


def last_line(text: str) -> str:
    """The last non-empty line of git's error output: the one that names the cause."""
    return next(reversed(lines(text)), "no output from git")


def update(config: Config, repo: Repo, background: bool) -> None:
    ui.step("Pulling other machines' changes")
    before = repo.git("rev-parse", "HEAD")
    pull(config, repo, "update", "--autostash", retries=RETRIES if background else 0)
    ui.show(repo.git("rev-list", "--count", f"{before}..HEAD") or 0, "new commits")

    # chezmoi scripts can install apps and ask for sudo, so a background run applies files only.
    ui.step("Applying to $HOME")
    apply = ["chezmoi", "apply"]
    if background:
        apply.append("--exclude=scripts" if repo.gpg_unlocked() else "--exclude=scripts,encrypted")
    if subprocess.run(apply, stdin=subprocess.DEVNULL).returncode != 0:
        config.record("update", "failed: chezmoi apply")
        raise Failure("Apply failed. Run dotkeep update in a terminal to see why.")
    pending = len(lines(out("chezmoi", "status", "--include", "scripts")))
    if background and pending:
        ui.note(f"{pending} restore scripts waiting. Run: dotkeep update")
        config.record("update", f"ok, {pending} restore scripts waiting")
    else:
        config.record("update", "ok")
        ui.ok("Up to date")


def restore(config: Config, repo: Repo, names: list[str], host: str, yes: bool) -> None:
    """Shows the plan, asks once, then runs each plugin's restore(). One failure does not stop
    the rest: a new machine wants as much installed as possible."""
    found = plugins.available(config)
    names = names or config.plugins
    if unknown := [n for n in names if n not in found]:
        raise Failure(f"No plugin named {', '.join(unknown)}. See: dotkeep plugin list")
    lists = config.lists.format(host=host)
    if not (repo.src / lists).is_dir():
        others = ", ".join(known_hosts(config, repo)) or "none yet"
        raise Failure(f"No lists in {lists}. Hosts with lists: {others}. Pick one with --from.")
    chosen = [found[n] for n in names if "restore" in found[n].actions]
    if not chosen:
        raise Failure(f"None of {', '.join(names)} can restore. See: dotkeep plugin list")

    ui.step(f"Restore from {lists}")
    rows = [
        (p.name, f"[yellow]skipped, needs {', '.join(p.missing)}[/]" if p.missing else p.summary)
        for p in chosen
    ]
    ui.console.print(ui.grid(rows), "")
    if not yes:
        if not sys.stdin.isatty():
            raise Failure("Non-interactive, re-run with --yes to restore.")
        if not Confirm.ask("Install these?", default=True, console=ui.console):
            raise Failure("Nothing restored.", code=0)

    failed = [
        p.name
        for p in chosen
        if plugins.run(config, repo, p, "restore", skip_encrypted=False, lists=lists) != 0
    ]
    ui.console.print()
    if failed:
        raise Failure(f"Restore failed for {', '.join(failed)}. The output above says why.")
    ui.ok("Restored")


def known_hosts(config: Config, repo: Repo) -> list[str]:
    """Machines with lists in the repo. Assumes {host} is the last part of sync.lists."""
    return [p.name for p in sorted(repo.src.glob(config.lists.format(host="*"))) if p.is_dir()]


def fix(config: Config, repo: Repo) -> None:
    """Repairs what a failed run leaves behind: a half-done pull, commits not pushed, other
    machines' commits not applied and restore scripts waiting. A real conflict still stops it,
    because only you know which side to keep."""
    if health.rebase_stuck(repo):
        ui.step("Aborting a half-done pull")
        run("git", "rebase", "--abort", cwd=repo.src)
    sync(config, repo, None, yes=True, background=False)
    ui.console.print()
    update(config, repo, background=False)
    if remaining := health.problems(config, repo):
        raise Failure(f"Still needs attention: {'; '.join(remaining)}")
