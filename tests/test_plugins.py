"""Finding, enabling, configuring and running plugins."""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import Machine

from dotkeep import plugins
from dotkeep.config import Config

ROOT = Path(__file__).parent.parent


def enabled(machine: Machine) -> list[str]:
    return tomllib.loads(machine.config.read_text())["plugins"]["enabled"]


def test_add_and_remove(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    listed = machine.dotkeep("plugin", "list")
    assert "Brewfile from Homebrew" in listed.stdout

    assert machine.dotkeep("plugin", "add", "npm-global", "apt").returncode == 0
    assert enabled(machine) == ["watch", "npm-global", "apt"]
    assert "# Plugins that run, in this order" in machine.config.read_text()
    assert machine.dotkeep("plugin", "add", "nope").returncode == 1

    machine.config.write_text(machine.config.read_text().replace('host = ""', 'host = "box"'))
    lists = machine.src / ".dotkeep/hosts/box"
    lists.mkdir(parents=True)
    (lists / "apt.txt").write_text("git\n")
    (lists / "npm-global.txt").write_text("typescript\n")
    removed = machine.dotkeep("plugin", "remove", "apt")
    assert removed.returncode == 0
    assert enabled(machine) == ["watch", "npm-global"]
    assert ".dotkeep/hosts/box/apt.txt" in removed.stdout
    assert not (lists / "apt.txt").exists() and (lists / "npm-global.txt").exists()


def test_new_plugin_with_settings(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    created = machine.dotkeep("plugin", "new", "hello", "--summary", "Says hello")
    assert created.returncode == 0
    assert enabled(machine) == ["watch", "hello"]
    plugin = machine.home / ".dotkeep/plugins/hello.sh"
    plugin.write_text(
        plugin.read_text().replace("list() {\n    :\n", 'list() {\n    echo "$PLUGIN_NAMES"\n', 1)
    )
    machine.configure('[plugins.hello]\nnames = ["ada", "~/grace"]\n')

    ran = machine.dotkeep("plugin", "run", "hello")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert "Not committed" in ran.stdout
    written = next(machine.src.glob(".dotkeep/hosts/*/hello.txt")).read_text()
    assert written == f"{machine.home}/grace\nada\n"
    assert "Says hello" in machine.dotkeep("plugin", "list").stdout
    assert machine.dotkeep("plugin", "new", "Bad Name").returncode == 1


def test_own_plugin_replaces_builtin(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own = machine.home / ".dotkeep/plugins/brew.sh"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text('# summary: My Brewfile\ncapture() {\n    step "mine"\n}\n')
    (own.parent / "._brew.sh").write_bytes(b"\x00\x05\x16\x07\xa3")
    listed = machine.dotkeep("plugin", "list").stdout
    assert "My Brewfile (yours)" in listed
    ran = machine.dotkeep("plugin", "run", "brew")
    assert "mine" in ran.stdout


def test_missing_tool_skips_plugin(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert machine.dotkeep("plugin", "new", "needy").returncode == 0
    plugin = machine.home / ".dotkeep/plugins/needy.sh"
    plugin.write_text(plugin.read_text().replace("# requires:", "# requires: no-such-tool"))
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "needy: skipped, needs no-such-tool" in result.stdout


def test_any_header_skips_without_every_tool(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert machine.dotkeep("plugin", "new", "picky").returncode == 0
    plugin = machine.home / ".dotkeep/plugins/picky.sh"
    plugin.write_text(plugin.read_text().replace("# requires:", "# any: no-such-a no-such-b"))
    result = machine.dotkeep("plugin", "run", "picky")
    assert "skipped, needs one of no-such-a or no-such-b" in result.stdout


def test_plugin_without_functions_fails(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert machine.dotkeep("plugin", "new", "empty").returncode == 0
    (machine.home / ".dotkeep/plugins/empty.sh").write_text("# summary: nothing\n")
    result = machine.dotkeep("plugin", "run", "empty")
    assert result.returncode == 1
    assert "defines neither list() nor capture()" in result.stderr


def test_unknown_plugin_in_config_stops_sync(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    text = machine.config.read_text().replace('enabled = ["watch"]', 'enabled = ["watch", "gone"]')
    machine.config.write_text(text)
    result = machine.dotkeep("sync", "--yes")
    assert result.returncode == 1
    assert "Unknown plugins" in result.stderr and "gone" in result.stderr


def test_builtins_are_documented(tmp_path: Path) -> None:
    found = plugins.available(Config(root=tmp_path))
    guide = (ROOT / "docs/plugins.md").read_text()
    assert "watch" in found
    for name, plugin in found.items():
        assert plugin.builtin
        assert plugin.summary, f"{name} has no summary"
        assert not plugins.check(plugin), f"{name}: {plugins.check(plugin)}"
        assert f"- `{name}`:" in guide, f"docs/plugins.md does not list {name}"
        if "$LISTS/" in plugin.source.read_text():
            assert plugin.list_files, f"{name} writes lists but has no lists: header"


def test_agent_memories_adds_text_files_only(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    bin_dir = machine.home / "bin"
    bin_dir.mkdir()
    (bin_dir / "codex").write_text("#!/bin/sh\n")
    (bin_dir / "codex").chmod(0o755)
    machine.env["PATH"] = f"{bin_dir}:{machine.env['PATH']}"
    memory = machine.home / ".claude/projects/-work-app/memory"
    memory.mkdir(parents=True)
    (memory / "MEMORY.md").write_text("- uses pnpm\n")
    skill = machine.home / ".claude/skills/review"
    (skill / ".git").mkdir(parents=True)
    (skill / "SKILL.md").write_text("# Review\n")
    (skill / "logo.png").write_bytes(b"\x89PNG\x00\x00")
    (skill / ".git/config").write_text("[core]\n")
    synced = machine.home / ".claude/skills/synced/remote"
    synced.mkdir(parents=True)
    (synced / "SKILL.md").write_text("# Remote\n")
    (machine.src / ".chezmoiignore").write_text(".claude/skills/synced\n")
    (machine.home / ".gemini").mkdir()
    (machine.home / ".gemini/GEMINI.md").write_text("Answer briefly.\n")

    ran = machine.dotkeep("plugin", "run", "agent-memories")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert "Claude Code files" in ran.stdout
    assert "Gemini CLI files" in ran.stdout
    claude = machine.src / "dot_claude"
    assert (claude / "projects/-work-app/memory/MEMORY.md").exists()
    assert (claude / "skills/review/SKILL.md").exists()
    assert not (claude / "skills/review/logo.png").exists()
    assert not (claude / "skills/review/dot_git").exists()
    assert not (claude / "skills/synced").exists()
    assert (machine.src / "dot_gemini/GEMINI.md").exists()


def test_agent_memories_saves_sources_of_installed_skills(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.env.pop("XDG_STATE_HOME", None)
    agents = machine.home / ".agents"
    for name in ("mine", "installed"):
        (agents / "skills" / name).mkdir(parents=True)
        (agents / "skills" / name / "SKILL.md").write_text(f"# {name}\n")
    source = {"source": "o/r", "sourceUrl": "o/r", "skillPath": "skills/installed/SKILL.md"}
    lock = {"version": 3, "skills": {"installed": source | {"installedAt": "2026-01-01"}}}
    (agents / ".skill-lock.json").write_text(json.dumps(lock))
    stubs = machine.home / "bin"
    stubs.mkdir()
    (stubs / "codex").write_text("#!/bin/sh\n")
    (stubs / "codex").chmod(0o755)
    machine.env["PATH"] = f"{stubs}:{machine.env['PATH']}"

    ran = machine.dotkeep("plugin", "run", "agent-memories")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    skills = machine.src / "dot_agents/skills"
    assert (skills / "mine/SKILL.md").exists()
    assert not (skills / "installed").exists()
    [saved] = (machine.src / ".dotkeep/hosts").glob("*/skills.json")
    assert json.loads(saved.read_text()) == {"skills": {"installed": source}}

    (stubs / "npx").write_text(f'#!/bin/sh\necho "$@" > {machine.home}/npx-args\n')
    (stubs / "npx").chmod(0o755)
    shutil.rmtree(agents / "skills/installed")
    restored = machine.dotkeep("restore", "agent-memories", "--yes")
    assert restored.returncode == 0, restored.stdout + restored.stderr
    args = (machine.home / "npx-args").read_text()
    assert args == "-y skills add o/r -g -y --skill installed\n"
    (agents / "skills/installed").mkdir()
    (agents / "skills/installed/SKILL.md").write_text("# installed\n")

    machine.configure("[plugins.agent-memories]\ninstalled_skills = true\n")
    ran = machine.dotkeep("plugin", "run", "agent-memories")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert (skills / "installed/SKILL.md").exists()


@pytest.mark.skipif(sys.platform != "darwin", reason="apps is for macOS")
def test_apps_restore_installs_missing_apps(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.config.write_text(machine.config.read_text().replace('host = ""', 'host = "box"'))
    lists = machine.src / ".dotkeep/hosts/box"
    lists.mkdir(parents=True)
    (lists / "apps.txt").write_text(
        "cask|nope|Nope.app\nmas|123|Nope Store.app\nmanual||Nope Hand.app\ncask|x|Safari.app\n"
    )
    stubs = machine.home / "bin"
    stubs.mkdir()
    for tool in ("brew", "mas"):
        (stubs / tool).write_text(f'#!/bin/sh\necho "{tool} $*" >> {machine.home}/installs\n')
        (stubs / tool).chmod(0o755)
    machine.env["PATH"] = f"{stubs}:{machine.env['PATH']}"

    restored = machine.dotkeep("restore", "apps", "--yes")
    assert restored.returncode == 0, restored.stdout + restored.stderr
    installs = (machine.home / "installs").read_text()
    assert installs == "brew install --cask nope\nmas install 123\n"
    assert "Install by hand: Nope Hand.app" in restored.stdout


def own_plugin(machine: Machine, name: str, body: str) -> None:
    path = machine.home / f".dotkeep/plugins/{name}.sh"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# summary: {name}\n{body}")
    assert machine.dotkeep("plugin", "add", name).returncode == 0


def list_plugin(target: str) -> str:
    """list() prints ~/installed, and install() appends to ~/<target>."""
    return (
        'list() {\n    cat "$HOME/installed"\n}\n'
        f'install() {{\n    printf \'%s\\n\' "$@" >> "$HOME/{target}"\n}}\n'
    )


def saved(machine: Machine, name: str) -> str:
    return next(machine.src.glob(f".dotkeep/hosts/*/{name}.txt")).read_text()


def test_list_plugin_saves_and_installs_what_is_missing(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "fake", list_plugin("installed"))
    (machine.home / "installed").write_text("b\na\n\na\n")
    ran = machine.dotkeep("plugin", "run", "fake")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert saved(machine, "fake") == "a\nb\n"

    (machine.home / "installed").write_text("a\n")
    restored = machine.dotkeep("restore", "fake", "--yes")
    assert restored.returncode == 0, restored.stdout + restored.stderr
    assert (machine.home / "installed").read_text() == "a\nb\n"


def test_install_that_installs_nothing_fails(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "fake", list_plugin("elsewhere"))
    (machine.home / "installed").write_text("a\nb\n")
    assert machine.dotkeep("plugin", "run", "fake").returncode == 0
    (machine.home / "installed").write_text("a\n")
    restored = machine.dotkeep("restore", "fake", "--yes")
    assert restored.returncode == 1
    assert "still missing after install(): b" in restored.stderr


def test_empty_list_keeps_the_saved_one(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "fake", list_plugin("installed"))
    (machine.home / "installed").write_text("a\n")
    assert machine.dotkeep("plugin", "run", "fake").returncode == 0
    (machine.home / "installed").write_text("")
    ran = machine.dotkeep("plugin", "run", "fake")
    assert ran.returncode == 1
    assert "printed nothing" in ran.stderr
    assert saved(machine, "fake") == "a\n"


def test_list_with_control_characters_fails(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "fake", "list() {\n    printf 'a\\tb\\n'\n}\n")
    ran = machine.dotkeep("plugin", "run", "fake")
    assert ran.returncode == 1
    assert "control character on line 1" in ran.stderr


def test_mixed_shapes_are_refused(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "mixed", "list() {\n    :\n}\ncapture() {\n    :\n}\n")
    ran = machine.dotkeep("plugin", "run", "mixed")
    assert ran.returncode == 1
    assert "mixes list() with capture() or restore()" in ran.stderr
    assert "mixes list()" in machine.dotkeep("plugin", "list").stdout


def test_capture_cannot_prompt(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "asks", 'capture() {\n    read -r answer\n    echo "$answer"\n}\n')
    assert machine.dotkeep("plugin", "run", "asks").returncode == 1


def test_guard_undoes_what_a_plugin_may_not_change(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    (machine.src / "dot_keep").write_text("keep\n")
    other = machine.src / ".dotkeep/hosts/other"
    other.mkdir(parents=True)
    (other / "list.txt").write_text("theirs\n")
    machine.git("add", ".")
    machine.git("commit", "-q", "-m", "chore: seed")
    own_plugin(
        machine,
        "rogue",
        "capture() {\n"
        '    rm "$SRC/dot_keep"\n'
        '    echo mine > "$SRC/.dotkeep/hosts/other/list.txt"\n'
        '    echo ok > "$SRC/$LISTS/rogue.txt"\n'
        "}\n",
    )
    ran = machine.dotkeep("plugin", "run", "rogue")
    assert ran.returncode == 1
    assert "plugins may not delete files" in ran.stderr
    assert "another machine's list folder" in ran.stderr
    assert (machine.src / "dot_keep").read_text() == "keep\n"
    assert (other / "list.txt").read_text() == "theirs\n"
    assert saved(machine, "rogue") == "ok\n"


def test_list_may_not_write_to_the_repo(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    own_plugin(machine, "sneaky", 'list() {\n    echo x > "$SRC/stray"\n    echo a\n}\n')
    ran = machine.dotkeep("plugin", "run", "sneaky")
    assert ran.returncode == 1
    assert "list() may not write to the repo" in ran.stderr
    assert not (machine.src / "stray").exists()


def test_unknown_setting_is_reported(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    machine.configure('[plugins.git-repos]\nrooot = "~/code"\n')
    ran = machine.dotkeep("plugin", "run", "git-repos")
    assert "plugins.git-repos.rooot is not a setting of git-repos" in ran.stdout
