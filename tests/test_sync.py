"""sync, restore and the daemon end to end, and the checks that make unattended commits
safe."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import Machine


def test_sync_end_to_end(machine: Machine) -> None:
    refused = machine.dotkeep("sync", "--yes")
    assert refused.returncode == 1
    assert "dotkeep init" in refused.stderr

    assert machine.dotkeep("init").returncode == 0
    assert machine.config.exists()
    watched = machine.home / ".config/git"
    watched.mkdir(parents=True)
    (watched / "config").write_text("[core]\n")

    synced = machine.dotkeep("sync", "--yes", "chore: first sync")
    assert synced.returncode == 0, synced.stdout + synced.stderr
    assert "Pushed" in synced.stdout
    assert machine.remote_subject() == "chore: first sync"
    files = machine.remote_files()
    assert "dot_config/git/config" in files
    assert "dot_dotkeep/config.toml" in files
    assert "state" not in files and "logs" not in files

    status = machine.dotkeep("status")
    assert status.returncode == 0
    assert "last sync" in status.stdout and "pushed" in status.stdout
    assert machine.dotkeep("help").returncode == 0


def test_init_new_creates_the_repo_and_pushes(machine: Machine) -> None:
    shutil.rmtree(machine.src)
    remote = machine.home / "new.git"
    stubs = machine.home / "bin"
    stubs.mkdir()
    (stubs / "gh").write_text(
        "#!/bin/sh\n"
        '[ "$1" = auth ] && exit 0\n'
        f'echo "$3" > {machine.home}/created\n'
        f'git init -q --bare {remote} && git -C "$6" remote add origin {remote}\n'
    )
    (stubs / "gh").chmod(0o755)
    machine.env["PATH"] = f"{stubs}:{machine.env['PATH']}"

    result = machine.dotkeep("init", "--new")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (machine.home / "created").read_text() == "dotfiles\n"
    assert machine.git("log", "-1", "--format=%s", cwd=remote) == "chore: start dotkeep"
    assert ".githooks/pre-commit" in machine.git("ls-tree", "-r", "--name-only", "HEAD", cwd=remote)
    assert machine.git("rev-parse", "--abbrev-ref", "@{u}") == "origin/main"
    again = machine.dotkeep("init", "--new")
    assert again.returncode == 1 and "already has a remote" in again.stderr


def test_default_message_uses_config(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    text = machine.config.read_text().replace(
        'commit_message = "chore: sync {host} {date}"', 'commit_message = "backup from {host}"'
    )
    machine.config.write_text(text.replace('host = ""', 'host = "box"'))
    assert machine.dotkeep("sync", "--yes").returncode == 0
    assert machine.remote_subject() == "backup from box"
    assert ".dotkeep/hosts/box" in machine.dotkeep("status").stdout


def test_big_file_blocked(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    watched = machine.home / ".config/git"
    watched.mkdir(parents=True)
    (watched / "big").write_bytes(b"\0" * 2_000_000)
    blocked = machine.dotkeep("sync", "--yes")
    assert blocked.returncode == 1
    assert "Commit blocked" in blocked.stdout + blocked.stderr
    assert machine.remote_subject() == "chore: init"


def test_failing_plugin_stops_sync(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert machine.dotkeep("plugin", "new", "broken").returncode == 0
    plugin = machine.home / ".dotkeep/plugins/broken.sh"
    plugin.write_text("capture() {\n    false\n}\n")
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 1
    assert "broken failed" in result.stderr
    assert machine.remote_subject() == "chore: init"


def test_public_remote_refused(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.git("remote", "set-url", "origin", "https://github.com/git/git.git")
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 1
    assert "public repo" in result.stderr


def test_broken_config_is_reported(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.configure("[sync\n")
    result = machine.dotkeep("status")
    assert result.returncode == 1
    assert "config.toml" in result.stderr


def test_file_wrappers(machine: Machine) -> None:
    note = machine.home / ".notes"
    note.write_text("hello\n")
    assert machine.dotkeep("add", str(note)).returncode == 0
    assert ".notes" in machine.dotkeep("ls").stdout
    assert (machine.src / "dot_notes").read_text() == "hello\n"


def test_secret_rejects_unknown_action(machine: Machine) -> None:
    result = machine.dotkeep("secret", "steal")
    assert result.returncode == 1
    assert "usage" in result.stderr


def test_dry_run_commits_nothing(machine: Machine) -> None:
    watched = machine.home / ".config/git"
    watched.mkdir(parents=True)
    (watched / "config").write_text("[core]\n")
    machine.config.parent.mkdir()
    machine.config.write_text(
        '[plugins]\nenabled = ["watch"]\n[plugins.watch]\npaths = ["~/.config/git"]\n'
    )

    result = machine.dotkeep("sync", "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "dot_config/git/config" in result.stdout
    assert "nothing committed" in result.stdout
    assert machine.remote_subject() == "chore: init"


def test_sync_applies_other_machines_changes(machine: Machine, tmp_path: Path) -> None:
    assert machine.dotkeep("init").returncode == 0
    other = tmp_path / "other"
    machine.git("clone", "-q", str(machine.remote), str(other), cwd=tmp_path)
    (other / "dot_hello").write_text("from the other machine\n")
    machine.git("add", "dot_hello", cwd=other)
    machine.git("commit", "-q", "-m", "feat: hello", cwd=other)
    machine.git("push", "-q", cwd=other)

    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (machine.home / ".hello").read_text() == "from the other machine\n"
    assert "ok" in (machine.home / ".dotkeep/state/last-sync").read_text()


def test_daemon_run_logs_and_records(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    result = machine.dotkeep("daemon", "run")
    assert result.returncode == 0, result.stdout + result.stderr
    log = (machine.home / ".dotkeep/logs/daemon.log").read_text()
    assert log.startswith("=== ")
    assert "Nothing to push" in log or "Pushed" in log
    assert "ok" in (machine.home / ".dotkeep/state/last-daemon").read_text()
    assert not (machine.home / ".dotkeep/state/lock").exists()


def test_daemon_on_writes_the_schedule(machine: Machine, tmp_path: Path) -> None:
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for tool in ("launchctl", "systemctl"):
        stub = stubs / tool
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o755)
    machine.env["PATH"] = f"{stubs}{os.pathsep}{machine.env['PATH']}"

    assert machine.dotkeep("daemon", "on").returncode == 0
    if sys.platform == "darwin":
        plist = machine.home / "Library/LaunchAgents/dotkeep.daemon.plist"
        assert "<integer>21600</integer>" in plist.read_text()
        assert f"<string>{stubs}:" in plist.read_text()
        assert subprocess.run(["plutil", "-lint", str(plist)], capture_output=True).returncode == 0
    else:
        timer = machine.home / ".config/systemd/user/dotkeep.timer"
        assert "OnUnitActiveSec=21600s" in timer.read_text()
        service = machine.home / ".config/systemd/user/dotkeep.service"
        assert f"Environment=PATH={stubs}:" in service.read_text()
    assert "at login and every 6h" in machine.dotkeep("status").stdout
    assert machine.dotkeep("daemon", "off").returncode == 0
    assert "off" in machine.dotkeep("status").stdout


def test_restore_runs_restore_functions(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    plugin = machine.home / ".dotkeep/plugins/greet.sh"
    plugin.parent.mkdir()
    plugin.write_text(
        "capture() {\n"
        '    echo hi > "$SRC/$LISTS/greet.txt"\n'
        "}\n"
        "restore() {\n"
        '    cp "$SRC/$LISTS/greet.txt" "$HOME/greeted"\n'
        '    show 1 "greeted from $LISTS"\n'
        "}\n"
    )
    text = machine.config.read_text().replace('enabled = ["watch"]', 'enabled = ["watch", "greet"]')
    machine.config.write_text(text.replace('host = ""', 'host = "old"'))
    assert machine.dotkeep("sync", "--yes").returncode == 0
    machine.config.write_text(machine.config.read_text().replace('host = "old"', 'host = "new"'))

    missing = machine.dotkeep("restore", "--yes")
    assert missing.returncode == 1
    assert "Hosts with lists: old" in missing.stderr

    asked = machine.dotkeep("restore", "--from", "old")
    assert asked.returncode == 1
    assert "--yes" in asked.stderr

    restored = machine.dotkeep("restore", "--from", "old", "--yes")
    assert restored.returncode == 0, restored.stdout + restored.stderr
    assert "greet" in restored.stdout and "Restored" in restored.stdout
    assert (machine.home / "greeted").read_text() == "hi\n"


def test_doctor_reports_setup(machine: Machine) -> None:
    before = machine.dotkeep("doctor")
    assert before.returncode == 1
    assert "dotkeep init" in before.stdout

    assert machine.dotkeep("init").returncode == 0
    after = machine.dotkeep("doctor")
    assert after.returncode == 0, after.stdout + after.stderr
    assert "✓ hook" in after.stdout and "✓ upstream" in after.stdout


@pytest.mark.skipif(shutil.which("brew") is None, reason="needs a tool a built-in plugin requires")
def test_init_suggests_plugins(machine: Machine) -> None:
    result = machine.dotkeep("init")
    assert result.returncode == 0
    assert "Enable them with: dotkeep plugin add" in result.stdout
    assert "brew" in result.stdout


def test_pull_failure_says_why(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.git("remote", "set-url", "origin", str(machine.remote) + "-gone")
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 1
    assert "Pull failed:" in result.stderr
    assert "another machine" not in result.stderr
    assert "failed: pull," in (machine.home / ".dotkeep/state/last-sync").read_text()


def test_pull_conflict_names_the_file(machine: Machine, tmp_path: Path) -> None:
    assert machine.dotkeep("init").returncode == 0
    note = machine.home / ".notes"
    note.write_text("first\n")
    assert machine.dotkeep("add", str(note)).returncode == 0
    assert machine.dotkeep("sync", "--yes").returncode == 0

    other = tmp_path / "other"
    machine.git("clone", "-q", str(machine.remote), str(other), cwd=tmp_path)
    (other / "dot_notes").write_text("theirs\n")
    machine.git("commit", "-q", "-am", "chore: theirs", cwd=other)
    machine.git("push", "-q", cwd=other)

    note.write_text("ours\n")
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 1
    assert "another machine changed dot_notes" in result.stderr
    assert not (machine.src / ".git/rebase-merge").exists()


def test_fix_repairs_a_failed_run(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert "All good" in machine.dotkeep("status").stdout

    url = str(machine.remote)
    machine.git("remote", "set-url", "origin", url + "-gone")
    watched = machine.home / ".config/git"
    watched.mkdir(parents=True)
    (watched / "config").write_text("[core]\n")
    assert machine.dotkeep("sync", "--yes", "chore: left behind").returncode == 1
    (machine.home / ".dotkeep/state/last-daemon").write_text("2000-01-01 00:00  failed in sync\n")
    machine.git("remote", "set-url", "origin", url)

    status = machine.dotkeep("status").stdout
    assert "commits not pushed" in status and "last sync" in status
    assert "Fix all: dotkeep fix" in status

    fixed = machine.dotkeep("fix")
    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    assert machine.remote_subject() == "chore: left behind"
    status = machine.dotkeep("status").stdout
    assert "All good" in status
    assert "fixed by a later run" in status


def test_background_pull_retries(machine: Machine, monkeypatch: pytest.MonkeyPatch) -> None:
    from dotkeep import sync
    from dotkeep.config import Config
    from dotkeep.repo import Repo

    results = iter([1, 1, 0])

    def fake_run(*args: object, cwd: object = None) -> subprocess.CompletedProcess[str]:
        code = next(results) if "pull" in args else 0
        return subprocess.CompletedProcess(list(map(str, args)), code, "", "fatal: offline")

    monkeypatch.setattr(sync, "run", fake_run)

    def no_wait(seconds: float) -> None:
        pass

    monkeypatch.setattr(sync.time, "sleep", no_wait)
    repo = Repo(src=machine.src, host="box", os="darwin", lists=".dotkeep/hosts/box")
    config = Config(root=machine.home / ".dotkeep")
    sync.pull(config, repo, retries=2)

    results = iter([1, 1, 1])
    with pytest.raises(sync.Failure, match="fatal: offline"):
        sync.pull(config, repo, retries=2)


def test_init_with_repo_sets_up_a_new_machine(machine: Machine, tmp_path: Path) -> None:
    assert machine.dotkeep("init").returncode == 0
    (machine.home / ".hello").write_text("hello\n")
    assert machine.dotkeep("add", str(machine.home / ".hello")).returncode == 0
    assert machine.dotkeep("plugin", "new", "fake").returncode == 0
    plugin = machine.home / ".dotkeep/plugins/fake.sh"
    plugin.write_text(
        '# summary: fake\nlist() {\n    cat "$HOME/installed" 2>/dev/null || true\n}\n'
        'install() {\n    printf \'%s\\n\' "$@" >> "$HOME/installed"\n}\n'
    )
    (machine.home / "installed").write_text("tool\n")
    assert machine.dotkeep("sync", "--yes").returncode == 0

    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for tool in ("launchctl", "systemctl"):
        (stubs / tool).write_text("#!/bin/sh\nexit 0\n")
        (stubs / tool).chmod(0o755)
    home = tmp_path / "new"
    home.mkdir()
    env = machine.env | {"HOME": str(home), "PATH": f"{stubs}{os.pathsep}{machine.env['PATH']}"}
    new = Machine(home, env, home / ".local/share/chezmoi", machine.remote)
    result = new.dotkeep("init", f"file://{machine.remote}", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / ".hello").read_text() == "hello\n"
    assert new.git("config", "core.hooksPath") == ".githooks"
    assert (home / "installed").read_text() == "tool\n"
    assert "Daemon on" in result.stdout

    other = new.dotkeep("init", f"file://{tmp_path}/other.git")
    assert other.returncode == 1
    assert "already has" in other.stderr


def test_init_with_repo_stops_without_the_gpg_key(machine: Machine, tmp_path: Path) -> None:
    """Nothing is applied without the key, and a second run picks up where the first stopped."""
    (machine.src / ".chezmoi.toml.tmpl").write_text(
        'encryption = "gpg"\n[gpg]\nrecipient = "0123456789ABCDEF0123456789ABCDEF01234567"\n'
    )
    (machine.src / "dot_hello").write_text("hello\n")
    machine.git("add", ".")
    machine.git("commit", "-q", "-m", "feat: hello")
    machine.git("push", "-q")

    home = tmp_path / "new"
    (home / ".gnupg").mkdir(parents=True, mode=0o700)
    env = machine.env | {"HOME": str(home), "GNUPGHOME": str(home / ".gnupg")}
    new = Machine(home, env, home / ".local/share/chezmoi", machine.remote)
    for _ in range(2):
        result = new.dotkeep("init", f"file://{machine.remote}")
        assert result.returncode == 1
        assert "lacks the secret key 0123456789ABCDEF" in result.stderr
        assert not (home / ".hello").exists()
