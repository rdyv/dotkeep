<h1 align="center">dotkeep</h1>

<p align="center">
  <strong>Your dotfiles repo, always in step with your machine.</strong><br>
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

Apps rewrite their own config. `brew install` never touches your Brewfile. A new file in a
tracked folder stays untracked. Your dotfiles repo falls behind, and you find out on the next
laptop.

**dotkeep closes the gap.** One command captures it all, commits it and pushes it. Turn on auto,
and it happens in the background.

## Why dotkeep

- **Captures what chezmoi cannot see.** Changed files, new files in watched folders, and lists of
  what you installed: Homebrew, apt, npm, editor extensions, uv, pipx, cargo, go, git checkouts.
- **Rebuilds a new machine.** `dotkeep restore` installs everything the lists record.
- **Runs unattended, safely.** Blocks secrets, binaries and big files. Refuses public repos.
  Never prompts in the background.
- **Fixes itself.** Retries network blips. `dotkeep status` says what is wrong, and
  `dotkeep fix` repairs it.
- **Extends in a few lines of bash.** Write a plugin for anything else you want to keep.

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
