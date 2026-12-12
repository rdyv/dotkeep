<h1 align="center">dotkeep</h1>

<p align="center">
  <strong>Keep your Claude Code memories, Brewfile and editor extensions in your dotfiles, on every machine.</strong><br>
  A companion for <a href="https://chezmoi.io">chezmoi</a> on macOS and Linux.
</p>

<p align="center">
  <a href="https://github.com/rdyv/dotkeep/actions/workflows/ci.yml"><img src="https://github.com/rdyv/dotkeep/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
  <a href="https://pypi.org/project/dotkeep/"><img src="https://img.shields.io/pypi/v/dotkeep" alt="PyPI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
</p>

<p align="center">
  <img src="docs/demo.gif" alt="dotkeep init, sync and status in a terminal" width="820">
</p>

Claude Code saved three memories about your project this week. You wrote a skill, added a Codex
rule, ran `brew install` a dozen times and tried two new editor extensions.

None of it is in your dotfiles repo. chezmoi only re-adds files it already tracks, and it has no
idea what you installed. You find out on the next laptop, where your agent has forgotten
everything.

dotkeep picks all of it up, commits it and pushes it to your private repo. With `auto` on, it runs
at login and every 6 hours, and pulls in what your other machines pushed. A memory saved on your
work laptop shows up on your home machine the same day.

## What it keeps

- New files in folders you watch: agent memories, skills, rules, prompts, shell functions.
- Claude Code MCP servers, encrypted, without the session state around them in `~/.claude.json`.
- Homebrew, apt, npm, uv, pipx, cargo and go packages, as lists `dotkeep restore` reinstalls.
- Extensions of VS Code, Cursor and other VS Code style editors.
- The remotes and branches of your git checkouts, so a new machine can clone them all.
- Every change to a file chezmoi already tracks.

## Share your agents' memory between machines

```toml
# ~/.dotkeep/config.toml
[sync]
plugins = ["watch", "claude-mcp", "brew", "editor-extensions"]

[plugins.watch]
paths = [
  "~/.claude/skills",
  "~/.claude/agents",
  "~/.claude/projects/*/memory",
  "~/.codex/rules",
]
```

Add `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` once with `dotkeep add`. From then on, edits to
them sync like any tracked file.

Claude Code names each project's memory folder after the project's path. A memory follows you to
another machine when the checkout sits at the same path there.

## Safe to leave running

A pre-commit hook checks every commit. gitleaks blocks credentials. Binaries, logs, `.env` files
and anything over 1 MB are blocked too. dotkeep will not push to a public repo.

Background runs never prompt. They retry network errors, and they stop on a conflict instead of
guessing. When a run fails, you get a notification, and `dotkeep fix` repairs it.

## Install

```bash
brew install rdyv/tap/dotkeep
```

Or `uv tool install dotkeep`, or `pipx install dotkeep`.

## Quick start

```bash
dotkeep init       # pre-commit hook, config, and plugins for the tools you have
dotkeep sync       # capture, commit, push
dotkeep auto on    # keep doing it in the background
```

You need a chezmoi repo with a private remote. [Getting started](docs/guide.md#getting-started)
sets one up in a minute.

## Every day

```bash
dotkeep sync       # capture drift, commit, pull --rebase, push
dotkeep status     # last runs, drift, and what needs attention
dotkeep fix        # repair what a failed run left
dotkeep restore    # install what your lists record, on a new machine
```

## Docs

- [Guide](docs/guide.md): getting started, commands, a new machine, safety and troubleshooting
- [Configuration](docs/config.md): every setting in `~/.dotkeep/config.toml`
- [Plugins](docs/plugins.md): the built-in ones, and how to write your own

## Contributing

Bug reports and new built-in plugins are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
