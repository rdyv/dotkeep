<h1 align="center">dotkeep</h1>

<p align="center">
  <strong>Keep your agent memories, Brewfile and editor extensions in your dotfiles, on every machine.</strong><br>
  A companion for <a href="https://chezmoi.io">chezmoi</a> on macOS and Linux.
</p>

<p align="center">
  <a href="https://github.com/rdyv/dotkeep/actions/workflows/ci.yml"><img src="https://github.com/rdyv/dotkeep/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
  <a href="https://pypi.org/project/dotkeep/"><img src="https://img.shields.io/pypi/v/dotkeep" alt="PyPI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
</p>

<p align="center">
  <img src="docs/demo.gif" alt="dotkeep sync captures an agent memory, a skill, AGENTS.md and Cursor settings on a laptop, and dotkeep init restores them on a new laptop" width="820">
</p>

Claude Code saved three memories about your project this week. You wrote a skill, added a Codex
rule and a Cursor command, ran `brew install` a dozen times and tried two new editor extensions.

None of it is in your dotfiles repo. chezmoi only re-adds files it already tracks, and it has no
idea what you installed. You find out on the next laptop, where your agent has forgotten
everything.

dotkeep picks all of it up, commits it and pushes it to your private repo. With the daemon on, it
runs at login and every 6 hours, and pulls in what your other machines pushed. A memory saved on
your work laptop shows up on your home machine the same day.

## What it keeps

- Agent memories, instructions, rules, skills and commands of Claude Code, Codex, Gemini CLI,
  Cursor, GitHub Copilot, opencode, Amp, Windsurf, Kiro, Cline and Roo Code.
- Claude Code MCP servers, encrypted, without the session state around them in `~/.claude.json`.
- New files in any other folder you watch, such as your shell functions.
- Homebrew, apt, npm, uv, pipx, cargo and go packages, as lists `dotkeep restore` reinstalls.
- Mac apps from the App Store or a download, so a new Mac gets them too.
- Extensions of VS Code, Cursor and other VS Code style editors.
- The remotes and branches of your git checkouts, so a new machine can clone them all.
- Every change to a file chezmoi already tracks.

## Agent memories

Turn on the `agent-memories` plugin, and every agent you use keeps its memory on every machine.

```bash
dotkeep plugin add agent-memories
```

It picks up `CLAUDE.md`, `AGENTS.md` and `GEMINI.md`, Claude Code's per-project memory, and the
skills, rules, commands and prompts each agent keeps in your home folder. Only text files go in.
A skill that ships an image or a git checkout does not block the commit.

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

Homebrew brings chezmoi and gitleaks too. With `uv tool install dotkeep` or
`pipx install dotkeep`, install those two yourself.

## Quick start

```bash
dotkeep init --new  # a private GitHub repo, pre-commit hook, config, and plugins for your tools
dotkeep sync        # capture, commit, push
dotkeep daemon on   # keep doing it in the background
```

`init --new` uses the [GitHub CLI](https://cli.github.com). If you already keep dotfiles in a
chezmoi repo with a private remote, run `dotkeep init` instead.

On a new machine, one command clones and applies your repo, reinstalls what the old machine had,
and turns on background sync:

```bash
dotkeep init git@github.com:you/dotfiles.git
```

## Every day

```bash
dotkeep sync       # capture, commit, pull --rebase, push, apply
dotkeep status     # last runs, drift, and what needs attention
dotkeep fix        # repair what a failed run left
dotkeep restore    # install what your lists record again
```

## Docs

- [Guide](docs/guide.md): getting started, commands, a new machine, safety and troubleshooting
- [Configuration](docs/config.md): every setting in `~/.dotkeep/config.toml`
- [Plugins](docs/plugins.md): the built-in ones, and how to write your own

## Contributing

Bug reports and new built-in plugins are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
