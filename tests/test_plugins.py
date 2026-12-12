"""Finding, enabling, configuring and running plugins."""

from __future__ import annotations

import tomllib
from pathlib import Path

from conftest import Machine

from dotkeep import plugins
from dotkeep.config import Config

ROOT = Path(__file__).parent.parent


def enabled(machine: Machine) -> list[str]:
    return tomllib.loads(machine.config.read_text())["sync"]["plugins"]


def test_add_and_remove(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    listed = machine.dotkeep("plugin", "list")
    assert "Brewfile from Homebrew" in listed.stdout

    assert machine.dotkeep("plugin", "add", "npm-global", "apt").returncode == 0
    assert enabled(machine) == ["watch", "npm-global", "apt"]
    assert "# Plugins run in this order" in machine.config.read_text()
    assert machine.dotkeep("plugin", "add", "nope").returncode == 1

    assert machine.dotkeep("plugin", "remove", "apt").returncode == 0
    assert enabled(machine) == ["watch", "npm-global"]


def test_new_plugin_with_settings(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    created = machine.dotkeep("plugin", "new", "hello", "--summary", "Says hello")
    assert created.returncode == 0
    assert enabled(machine) == ["watch", "hello"]
    plugin = machine.home / ".dotkeep/plugins/hello.sh"
    plugin.write_text(
        plugin.read_text().replace(
            '    step "Recording hello"\n',
            '    printf "%s\\n" "$PLUGIN_NAMES" > "$SRC/$LISTS/hello.txt"\n'
            '    entries "$LISTS/hello.txt"\n',
        )
    )
    machine.configure('[plugins.hello]\nnames = ["ada", "~/grace"]\n')

    ran = machine.dotkeep("plugin", "run", "hello")
    assert ran.returncode == 0, ran.stdout + ran.stderr
    assert "Not committed" in ran.stdout
    written = next(machine.src.glob(".dotkeep/hosts/*/hello.txt")).read_text()
    assert written == f"ada\n{machine.home}/grace\n"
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


def test_plugin_without_capture_fails(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    assert machine.dotkeep("plugin", "new", "empty").returncode == 0
    (machine.home / ".dotkeep/plugins/empty.sh").write_text("# summary: nothing\n")
    result = machine.dotkeep("plugin", "run", "empty")
    assert result.returncode == 1
    assert "has no capture() function" in result.stderr


def test_unknown_plugin_in_config_stops_sync(machine: Machine) -> None:
    assert machine.dotkeep("init").returncode == 0
    text = machine.config.read_text().replace('plugins = ["watch"]', 'plugins = ["watch", "gone"]')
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
        assert "capture" in plugin.actions, f"{name} has no capture()"
        assert f"- `{name}`:" in guide, f"docs/plugins.md does not list {name}"
