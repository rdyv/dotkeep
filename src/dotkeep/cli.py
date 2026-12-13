"""The dotkeep command. Each command loads the config and repo, then calls one module."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib.metadata import version as package_version
from importlib.resources import files
from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape
from rich.prompt import Confirm, Prompt
from rich.syntax import Syntax

from dotkeep import config, daemon, doctor, health, keys, plugins, ui
from dotkeep import sync as flows
from dotkeep.config import Config, ConfigError
from dotkeep.repo import Repo, gpg_key, missing_tools, open_repo
from dotkeep.shell import Failure, lines, out, passthrough, run, tilde

VERSION = package_version("dotkeep")
DAILY = "Daily"
SETUP = "Setup"
FILES = "Files: thin wrappers around chezmoi"

app = typer.Typer(
    rich_markup_mode="rich",
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)
plugin_app = typer.Typer(help="List, enable and write the plugins that sync runs.")
app.add_typer(plugin_app, name="plugin", rich_help_panel="Plugins")


@dataclass(frozen=True)
class Context:
    config: Config
    repo: Repo


def load() -> Context:
    if missing := missing_tools():
        raise Failure(f"dotkeep needs {', '.join(missing)}")
    try:
        settings = config.load()
    except ConfigError as error:
        raise Failure(str(error)) from None
    repo = open_repo(settings)
    if repo is None:
        raise Failure("No dotfiles repo yet. Run: dotkeep init --new, or dotkeep init <repo>")
    return Context(settings, repo)


@app.callback(invoke_without_command=True)
def root(ctx: typer.Context) -> None:
    """Back up this machine's config to Git, and restore it on another machine,
    on macOS and Linux."""
    if ctx.invoked_subcommand is None:
        guide()


@app.command(rich_help_panel=SETUP)
def init(
    repo: Annotated[
        str | None,
        typer.Argument(
            help="Your dotfiles repo. On a new machine: clone and apply it first, then restore "
            "and turn on the daemon. With --new: the name of the repo to create, default dotfiles."
        ),
    ] = None,
    new: Annotated[
        bool, typer.Option("--new", help="Create a private repo on GitHub with gh, and use it.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Restore without asking.")] = False,
) -> None:
    """Install the pre-commit hook and write the config. Run once per machine."""
    if new:
        create(repo or "dotfiles")
    elif repo:
        clone(repo)
    c = load()
    if not c.repo.git("remote", "get-url", "origin"):
        raise Failure(f"{tilde(c.repo.src)} has no origin remote. Add one first.")

    ui.step(f"Pre-commit hook in {tilde(c.repo.src)}/.githooks")
    hook = c.repo.src / ".githooks/pre-commit"
    if hook.exists():
        ui.note("exists, kept")
    else:
        hook.parent.mkdir(exist_ok=True)
        hook.write_text((files("dotkeep") / "data" / "pre-commit").read_text())
        hook.chmod(0o755)
        ui.show(1, ".githooks/pre-commit", "written")
    # chezmoi skips dot folders in the source, so the hook never lands in $HOME. git config is
    # not cloned, so every machine runs init once.
    run("git", "config", "core.hooksPath", ".githooks", cwd=c.repo.src)

    ui.step(f"Config in {tilde(c.config.file)}")
    if config.create(c.config):
        ui.show(1, tilde(c.config.file), "written")
        suggest_plugins(config.load())
    else:
        ui.note("exists, kept")
    if shutil.which("gitleaks") is None:
        ui.note("Install gitleaks: the hook blocks every commit without it.")
    if not c.repo.git("rev-parse", "--abbrev-ref", "@{u}"):
        first_push(c.repo)
    if repo and not new:
        set_up(load(), yes)
        return

    ui.console.print("\n[bold]Next[/]")
    ui.console.print(
        ui.grid(
            [
                ("dotkeep config --edit", "set the folders to watch, and more"),
                ("dotkeep plugin list", "see what else sync can capture"),
                ("dotkeep doctor", "check the setup"),
                ("dotkeep sync --dry-run", "see what sync would commit"),
                ("dotkeep sync", "capture, commit and push"),
                ("dotkeep daemon on", "do it in the background"),
            ]
        )
    )


def create(name: str) -> None:
    """A private repo on GitHub for your first machine, made with gh, and the source directory
    that uses it. A run that stopped after this is picked up by dotkeep init."""
    if missing := missing_tools():
        raise Failure(f"dotkeep needs {', '.join(missing)}")
    if shutil.which("gh") is None:
        raise Failure("init --new needs the GitHub CLI. Install it: brew install gh")
    if run("gh", "auth", "status").returncode != 0:
        raise Failure("Sign in to GitHub first: gh auth login")
    existing = open_repo(config.load())
    if existing and existing.git("remote", "get-url", "origin"):
        raise Failure(f"{tilde(existing.src)} already has a remote. Run: dotkeep init")
    if existing is None:
        ui.step("Creating the source directory")
        if not passthrough("chezmoi", "init"):
            raise Failure("chezmoi init failed. The output above says why.")
    src = out("chezmoi", "source-path")
    ui.step(f"Creating the private repo {name} on GitHub")
    if not passthrough(
        "gh", "repo", "create", name, "--private", "--source", src, "--remote", "origin"
    ):
        raise Failure("gh repo create failed. The output above says why.")


def first_push(repo: Repo) -> None:
    """Commits what init wrote and pushes it, so sync has a branch to pull from and push to."""
    ui.step("First push")
    if repo.status():
        run("git", "add", "-A", cwd=repo.src)
        if not passthrough("git", "commit", "-q", "-m", "chore: start dotkeep", cwd=repo.src):
            raise Failure("The first commit failed. The output above says why.")
    if not passthrough("git", "push", "-q", "-u", "origin", "HEAD", cwd=repo.src):
        raise Failure("The first push failed. The output above says why.")
    ui.show(1, repo.git("rev-parse", "--abbrev-ref", "@{u}"), "pushed")


def clone(repo: str) -> None:
    """chezmoi init, then apply, with the terminal attached: the repo's scripts and templates can
    ask questions. Between the two, the SSH and GPG keys are put in place. A run that stopped for a
    key picks up where it left off, because the clone is reused when its origin is the same repo.
    Applying restores ~/.dotkeep too, so the config and plugins arrive with the files."""
    if missing := missing_tools():
        raise Failure(
            f"dotkeep needs {', '.join(missing)}. brew install rdyv/tap/dotkeep brings both."
        )
    try:
        existing = open_repo(config.load())
    except ConfigError:
        existing = None
    if existing is None:
        keys.ensure_ssh(repo)
        ui.step(f"Cloning {repo}")
        if not passthrough("chezmoi", "init", repo):
            raise Failure("chezmoi init failed. The output above says why.")
    elif existing.git("remote", "get-url", "origin") != repo:
        raise Failure(
            f"chezmoi already has {tilde(existing.src)}. Run dotkeep init without a repo."
        )
    keys.ensure_gpg()
    ui.step("Applying to $HOME")
    if not passthrough("chezmoi", "apply"):
        raise Failure("chezmoi apply failed. The output above says why.")


def set_up(c: Context, yes: bool) -> None:
    """The rest of a new machine: install what another machine's lists record, then sync in the
    background. A failed restore still turns the daemon on, and dotkeep restore can run again."""
    hosts = flows.known_hosts(c.config, c.repo)
    if c.repo.host in hosts or len(hosts) == 1:
        host = c.repo.host if c.repo.host in hosts else hosts[0]
    elif hosts and sys.stdin.isatty():
        host = Prompt.ask("Install from which machine's lists?", choices=hosts, console=ui.console)
    else:
        host = ""
    ui.console.print()
    if host:
        try:
            flows.restore(c.config, c.repo, [], host, yes)
        except Failure as error:
            ui.fail(str(error))
    else:
        ui.note("No lists to restore from. Later: dotkeep restore --from HOST")
    daemon.turn_on(c.config)
    ui.ok(f"Daemon on: sync at login and every {c.config.interval_hours}h")


def suggest_plugins(settings: Config) -> None:
    """Offers the built-in plugins this machine has the tools for. Asks once on a terminal,
    and only prints the command otherwise."""
    found = plugins.useful(settings)
    if not found:
        return
    ui.step("Plugins this machine has the tools for")
    ui.console.print(ui.grid([(p.name, escape(p.summary)) for p in found]))
    names = [p.name for p in found]
    if not sys.stdin.isatty():
        ui.console.print(f"  [dim]Enable them with: dotkeep plugin add {' '.join(names)}[/]")
        return
    if Confirm.ask("  Enable them?", default=True, console=ui.console):
        config.set_plugins(settings, [*settings.plugins, *names])
        ui.ok(f"Sync runs: {', '.join([*settings.plugins, *names])}")


@app.command("doctor", rich_help_panel=SETUP)
def doctor_command() -> None:
    """Check the tools, repo, hook, config and plugins that sync relies on."""
    if not doctor.run():
        raise typer.Exit(1)


@app.command(rich_help_panel=SETUP)
def restore(
    names: Annotated[
        list[str] | None, typer.Argument(help="Plugins to restore. Default: the enabled ones.")
    ] = None,
    host: Annotated[
        str | None, typer.Option("--from", help="Use another machine's lists.", metavar="HOST")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Install without asking.")] = False,
) -> None:
    """Install what the lists record: packages, extensions, repos. Shows the plan first."""
    c = load()
    flows.restore(c.config, c.repo, names or [], host or c.repo.host, yes)


@app.command(rich_help_panel=DAILY)
def sync(
    message: Annotated[str | None, typer.Argument(help="Commit subject.")] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Commit without asking.")] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", "-n", help="Capture and show the changes, no commit.")
    ] = False,
    background: Annotated[bool, typer.Option(hidden=True)] = False,
) -> None:
    """Capture drift, commit, pull --rebase, push, then apply other machines' changes."""
    c = load()
    flows.sync(c.config, c.repo, message, yes, background, dry_run)


@app.command(rich_help_panel=DAILY)
def status() -> None:
    """Last runs, drift, ahead and behind, and whether the daemon is on."""
    c = load()
    repo = c.repo
    ui.step(f"dotkeep on {repo.host} ({repo.os} {os.uname().machine})")
    fetched = run("git", "fetch", "-q", cwd=repo.src).returncode == 0
    branch = repo.git("rev-parse", "--abbrev-ref", "HEAD")
    ahead = repo.git("rev-list", "--count", "@{u}..HEAD") or "?"
    behind = repo.git("rev-list", "--count", "HEAD..@{u}") or "?"
    offline = "" if fetched else " [dim](offline)[/]"
    rows = [
        ("repo", f"{branch}, {ahead} ahead, {behind} behind{offline}"),
        ("lists", repo.lists + ("" if (repo.src / repo.lists).is_dir() else " [dim](none yet)[/]")),
        ("plugins", ", ".join(c.config.plugins) or "[dim]none[/]"),
        (
            "daemon",
            f"[green]on[/], at login and every {c.config.interval_hours}h"
            if daemon.enabled()
            else "[yellow]off[/], turn on with: dotkeep daemon on",
        ),
    ]
    for kind in ("sync", "daemon"):
        last = escape(c.config.last(kind))
        if health.open_failure(c.config, kind):
            last = f"[red]{last}[/]"
        elif "failed" in last:
            last = f"[dim]{last}, fixed by a later run[/]"
        rows.append((f"last {kind}", last))
    ui.console.print(ui.grid(rows), "")

    ui.step("Drift between $HOME and the repo")
    # Unstripped: the first line can start with a space, and the code is two columns wide.
    drift = lines(run("chezmoi", "status").stdout)
    for line in drift[:15]:
        ui.console.print(f"  [yellow]{escape(line[:2])}[/] {escape(line[3:])}")
    if drift:
        ui.console.print(
            "  [dim]M changed, A missing, R chezmoi script waiting. "
            "dotkeep sync captures and applies them.[/]"
        )
    else:
        ui.console.print("  [dim]none[/]")

    if c.config.log.exists():
        ui.step(f"Last background runs ({tilde(c.config.log)})")
        keep = ("=== ", "failed", "Pushed", "Nothing to push", "waiting", "locked")
        log = c.config.log.read_text().splitlines()
        for line in [line for line in log if any(k in line for k in keep)][-8:]:
            ui.console.print(f"  [dim]{escape(line)}[/]")

    ui.console.print()
    if problems := health.problems(c.config, repo):
        ui.step("Needs attention")
        for problem in problems:
            ui.console.print(f"  [red]✗[/] {escape(problem)}")
        ui.console.print("  Fix all: [cyan]dotkeep fix[/]")
    else:
        ui.ok("All good")


@app.command(rich_help_panel=DAILY)
def fix() -> None:
    """Repair what a failed run left: push, pull, apply and run waiting scripts."""
    c = load()
    flows.fix(c.config, c.repo)
    ui.ok("All good")


@app.command("daemon", rich_help_panel=DAILY)
def daemon_command(
    action: Annotated[str, typer.Argument(help="on or off.", metavar="on|off")],
) -> None:
    """Sync at login and on an interval, in the background."""
    c = load()
    if action == "on":
        daemon.turn_on(c.config)
        every = c.config.interval_hours
        ui.ok(f"Daemon on: sync at login and every {every}h. Check: dotkeep status")
    elif action == "off":
        daemon.turn_off()
        ui.ok("Daemon off")
    elif action == "run":
        daemon.run_scheduled(c.config, c.repo.src)
    else:
        raise Failure("usage: dotkeep daemon on|off")


@app.command("config", rich_help_panel=SETUP)
def config_command(
    edit: Annotated[bool, typer.Option("--edit", "-e", help="Open it in $EDITOR.")] = False,
) -> None:
    """Show the config file, or edit it."""
    c = load()
    config.create(c.config)
    if edit:
        editor = os.environ.get("EDITOR", "vi").split()
        raise typer.Exit(subprocess.run([*editor, str(c.config.file)]).returncode)
    ui.console.print(f"[dim]{tilde(c.config.file)}[/]\n")
    ui.console.print(Syntax(c.config.file.read_text(), "toml", theme="ansi_dark"))


@plugin_app.command("list")
def plugin_list() -> None:
    """Every plugin, and which ones sync runs."""
    c = load()
    found = plugins.available(c.config)
    rows: list[tuple[str, str]] = []
    for name, plugin in found.items():
        if name in c.config.plugins:
            mark = f"[green]{c.config.plugins.index(name) + 1}[/]"
        else:
            mark = "[dim]|[/]"
        origin = "" if plugin.builtin else " [dim](yours)[/]"
        needs = f" [yellow](needs {', '.join(plugin.missing)})[/]" if plugin.missing else ""
        if problem := plugins.check(plugin):
            needs += f" [red]({escape(problem)})[/]"
        rows.append((name, f"{mark} {escape(plugin.summary)}{origin}{needs}"))
    ui.console.print(ui.grid(rows))
    ui.console.print(
        "\n[dim]Numbers show the run order. Enable one with: dotkeep plugin add <name>[/]"
    )


@plugin_app.command("add")
def plugin_add(names: Annotated[list[str], typer.Argument(help="Plugin names.")]) -> None:
    """Run plugins during sync. They run after the ones already enabled."""
    c = load()
    found = plugins.available(c.config)
    if unknown := [n for n in names if n not in found]:
        raise Failure(f"No plugin named {', '.join(unknown)}. See: dotkeep plugin list")
    enabled = c.config.plugins + [n for n in names if n not in c.config.plugins]
    config.set_plugins(c.config, enabled)
    ui.ok(f"Sync runs: {', '.join(enabled)}")
    for name in names:
        for setting, description in found[name].settings:
            ui.note(f"{name} reads plugins.{name}.{setting}: {description}")


@plugin_app.command("remove")
def plugin_remove(names: Annotated[list[str], typer.Argument(help="Plugin names.")]) -> None:
    """Stop running plugins during sync, and delete their lists from this machine's folder.
    Other machines keep theirs. dotkeep sync commits the deletion."""
    c = load()
    enabled = [n for n in c.config.plugins if n not in names]
    config.set_plugins(c.config, enabled)
    ui.ok(f"Sync runs: {', '.join(enabled) or 'no plugins'}")
    found = plugins.available(c.config)
    folder = c.repo.src / c.repo.lists
    for name in names:
        for pattern in found[name].list_files if name in found else ():
            for path in sorted(folder.glob(pattern)):
                path.unlink()
                ui.show(1, f"{c.repo.lists}/{path.name}", "deleted")


@plugin_app.command("show")
def plugin_show(name: Annotated[str, typer.Argument()]) -> None:
    """A plugin's summary, settings and source."""
    c = load()
    plugin = plugins.available(c.config).get(name)
    if plugin is None:
        raise Failure(f"No plugin named {name}. See: dotkeep plugin list")
    rows = [("summary", escape(plugin.summary))]
    rows.append(("source", "built in" if plugin.builtin else tilde(str(plugin.source))))
    rows.append(("enabled", "yes" if name in c.config.plugins else "no"))
    rows.append(("shape", "list() and install()" if plugin.lists else "capture() and restore()"))
    rows.append(("restore", "yes" if plugin.can_restore else "no"))
    if problem := plugins.check(plugin):
        rows.append(("problem", f"[red]{escape(problem)}[/]"))
    if plugin.requires:
        rows.append(("requires", " ".join(plugin.requires)))
    if plugin.any:
        rows.append(("any of", " ".join(plugin.any)))
    for setting, description in plugin.settings:
        rows.append((f"plugins.{name}.{setting}", escape(description)))
    ui.console.print(ui.grid(rows), "")
    ui.console.print(Syntax(plugin.source.read_text(), "bash", theme="ansi_dark"))


@plugin_app.command("new")
def plugin_new(
    name: Annotated[str, typer.Argument(help="Lowercase letters, digits and dashes.")],
    summary: Annotated[str, typer.Option(help="One line on what it captures.")] = "",
) -> None:
    """Write your own plugin from a template, and enable it."""
    c = load()
    if not plugins.NAME.match(name):
        raise Failure("Use lowercase letters, digits and dashes for the name, and not enabled.")
    if (c.config.plugin_dir / f"{name}.sh").exists():
        raise Failure(f"{tilde(c.config.plugin_dir / f'{name}.sh')} already exists.")
    path = plugins.create(c.config, name, summary or f"What {name} captures")
    if name not in c.config.plugins:
        config.set_plugins(c.config, [*c.config.plugins, name])
    ui.ok(f"Created {tilde(path)} and enabled it")
    ui.console.print(f"[dim]Fill in list() and install(), then: dotkeep plugin run {name}[/]")


@plugin_app.command("run")
def plugin_run(name: Annotated[str, typer.Argument()]) -> None:
    """Run one plugin's list() or capture() on its own. Nothing is committed."""
    c = load()
    plugin = plugins.available(c.config).get(name)
    if plugin is None:
        raise Failure(f"No plugin named {name}. See: dotkeep plugin list")
    code = plugins.run(c.config, c.repo, plugin, "capture", skip_encrypted=False)
    if code != 0:
        raise Failure(f"{name} failed with exit code {code}.")
    changed = run("git", "status", "--porcelain", "--", c.repo.lists, cwd=c.repo.src).stdout
    if changed.strip():
        ui.console.print()
        ui.changes(changed.rstrip("\n"))
    ui.console.print("[dim]Not committed. dotkeep sync commits it.[/]")


def chezmoi(*args: str | Path) -> None:
    """Runs chezmoi with the terminal attached, and exits with its result."""
    load()
    raise typer.Exit(0 if passthrough("chezmoi", *args) else 1)


@app.command(rich_help_panel=FILES)
def add(
    paths: Annotated[list[Path], typer.Argument(help="Files or folders to track.")],
    secret: Annotated[bool, typer.Option("--secret", help="Store them encrypted.")] = False,
) -> None:
    """Track files. They go up with the next sync."""
    chezmoi("add", *(["--encrypt"] if secret else []), *paths)


@app.command(rich_help_panel=FILES)
def forget(paths: Annotated[list[Path], typer.Argument()]) -> None:
    """Stop tracking files. The files in $HOME stay."""
    chezmoi("forget", *paths)


@app.command(rich_help_panel=FILES)
def edit(paths: Annotated[list[Path], typer.Argument()]) -> None:
    """Edit the tracked copy, then apply it."""
    chezmoi("edit", "--apply", *paths)


@app.command(rich_help_panel=FILES)
def diff() -> None:
    """What sync would apply to $HOME."""
    chezmoi("diff")


@app.command("ls", rich_help_panel=FILES)
def list_files() -> None:
    """Every tracked file."""
    chezmoi("managed", "--include", "files")


@app.command("cd", rich_help_panel=FILES)
def shell() -> None:
    """Open a shell in the chezmoi source repo."""
    c = load()
    ui.console.print(f"[dim]Shell in {tilde(c.repo.src)}, exit to return.[/]")
    os.chdir(c.repo.src)
    program = os.environ.get("SHELL", "bash")
    os.execvp(program, [program])


@app.command(rich_help_panel="Secrets: a thin wrapper around pass")
def secret(
    action: Annotated[str, typer.Argument(metavar="[ls|show|copy|add|rm]")] = "ls",
    name: Annotated[str | None, typer.Argument()] = None,
) -> None:
    """List, show, copy (clears in 45s), add or remove a secret in the pass store."""
    commands = {
        "ls": ["ls"],
        "show": ["show"],
        "copy": ["show", "-c"],
        "add": ["insert", "--multiline", "--force"],
        "rm": ["rm"],
    }
    if action not in commands:
        raise Failure("usage: dotkeep secret [ls|show|copy|add|rm] <name>")
    if shutil.which("pass") is None:
        raise Failure("dotkeep secret needs pass: https://www.passwordstore.org")
    raise typer.Exit(0 if passthrough("pass", *commands[action], *([name] if name else [])) else 1)


@app.command(rich_help_panel="More")
def version() -> None:
    """Print the version."""
    ui.console.print(f"dotkeep {VERSION}")


@app.command("help", rich_help_panel="More")
def guide() -> None:
    """This setup, how to start on a new machine, and every command."""
    c = load()
    repo_url = c.repo.git("remote", "get-url", "origin") or "<repo url>"
    key, expires = gpg_key()
    key = key or "<gpg key id>"
    p = ui.console.print

    p(f"[bold]dotkeep[/] {VERSION}")
    p("[dim]Back up this machine's config to Git, and restore it on another machine[/]\n")
    p(
        ui.grid(
            [
                ("Dotkeep config", tilde(c.config.file)),
                ("Synced repo path", tilde(c.repo.src)),
                ("Synced repo remote", f"{escape(repo_url)} [dim](private, must stay private)[/]"),
                ("GPG key", key + (f" [dim](expires {expires})[/]" if expires else "")),
                ("This machine", f"{escape(c.repo.host)}, {c.repo.os}"),
                (
                    "Installed apps",
                    f"{escape(c.repo.lists)} [dim](Brewfile, tools, extensions. "
                    "dotkeep restore installs them)[/]",
                ),
                ("Daemon log", tilde(c.config.log)),
            ]
        ),
        "",
    )

    p("[bold]GETTING STARTED[/] [dim](a new machine, macOS or Linux)[/]")
    setup = [
        (
            "1. Bring the SSH and GPG private keys, such as on a USB drive. init asks for them.",
            [
                f"gpg --export-secret-keys --armor {key} > secret-key.asc   [dim]# old machine[/]",
                "cp ~/.ssh/id_ed25519 /Volumes/usb/   [dim]# old machine[/]",
            ],
        ),
        (
            "2. Install dotkeep, which brings chezmoi and gitleaks.",
            ["brew install rdyv/tap/dotkeep"],
        ),
        (
            "3. Clone and apply the repo, install its lists, and sync in the background.",
            [f"dotkeep init {escape(repo_url)}"],
        ),
    ]
    for title, commands in setup:
        p(f"  [dim]{title}[/]")
        for command in commands:
            p(f"  [cyan]{command}[/]", soft_wrap=True)
        p()

    p("[bold]DAILY[/]")
    p(
        ui.grid(
            [
                ('dotkeep sync ["msg"] [-y]', "capture, commit, pull --rebase, push, apply"),
                ("dotkeep sync --dry-run", "capture and show the changes, no commit"),
                ("dotkeep status", "last runs, drift, ahead/behind, daemon"),
                ("dotkeep fix", "repair what a failed run left, in one go"),
                ("dotkeep daemon on|off", f"sync at login and every {c.config.interval_hours}h"),
            ]
        )
    )
    p()
    p("[bold]FILES AND SECRETS[/] [dim](thin wrappers around chezmoi and pass)[/]")
    p(
        ui.grid(
            [
                ("dotkeep add [--secret] <file>", "track, encrypted with --secret"),
                ("dotkeep forget|edit <file>", "stop tracking, or edit and apply"),
                ("dotkeep diff|ls|cd", "pending changes, tracked files, shell in the repo"),
                ("dotkeep secret [ls|show|copy|add|rm]", "the pass store, copy clears in 45s"),
            ]
        ),
        "",
    )

    p("[bold]PLUGINS AND CONFIG[/]")
    p(
        ui.grid(
            [
                ("dotkeep plugin list", "every plugin, and which ones sync runs"),
                ("dotkeep plugin add|remove <name>", "run a plugin during sync, or stop"),
                ("dotkeep plugin show <name>", "its settings and source"),
                ("dotkeep plugin new <name>", "write your own from a template"),
                ("dotkeep plugin run <name>", "run one alone, without committing"),
                ("dotkeep config [--edit]", "show or edit the config"),
                ("dotkeep doctor", "check tools, repo, hook, config and plugins"),
            ]
        ),
    )
    p("\n[dim]Options for any command: dotkeep <command> --help[/]")


def main() -> None:
    if sys.platform == "win32":
        ui.fail("dotkeep runs on macOS and Linux only.")
        raise SystemExit(1)
    try:
        app()
    except Failure as failure:
        if failure.code:
            ui.fail(str(failure))
        else:
            ui.console.print(str(failure))
        raise SystemExit(failure.code) from None
