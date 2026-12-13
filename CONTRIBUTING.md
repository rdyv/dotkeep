# Contributing

Thanks for helping. Bug reports, built-in plugins and fixes are all welcome. For a bigger change,
open an issue first so we can agree on the approach.

## Set up

You need [uv](https://docs.astral.sh/uv/), chezmoi, git, gitleaks and shellcheck.

```bash
git clone https://github.com/rdyv/dotkeep && cd dotkeep
uv sync
uv run dotkeep --help
```

`uv run dotkeep` runs your working copy. It uses your real chezmoi repo, so test risky changes in a
throwaway `HOME`, as the tests do.

## Layout

```
src/dotkeep/
  cli.py         commands, built with Typer. Thin: each loads the context and calls a module
  config.py      ~/.dotkeep and config.toml: load, validate, enable or disable plugins
  repo.py        the chezmoi source repo: git calls and the safety checks
  sync.py        the sync, update, restore and fix flows
  health.py      what needs attention, for status and fix
  doctor.py      dotkeep doctor: every check in one list
  keys.py        the SSH and GPG keys a new machine needs before it can clone and decrypt
  plugins.py     find, check and run plugins, save lists, and render what plugins print
  guard.py       what a plugin may change in the repo, and undoing what it may not
  daemon.py      launchd and systemd schedule
  shell.py       subprocess helpers, paths, and Failure
  ui.py          terminal output, built with Rich
  builtin/       plugins that ship with dotkeep
  data/          prelude.sh (plugin helpers), pre-commit hook, config and plugin templates
tests/           end-to-end tests in a throwaway HOME with a local bare remote
docs/            user guide, config and plugin reference, and the demo
```

A command raises `Failure` to stop with a message. `cli.main` prints it and exits with its code,
so the flows in `sync.py` never call Typer.

## Checks

CI runs these on Ubuntu and macOS for each pull request and before each release, not on a push
to main. Run them before you push:

```bash
uv run ruff format .
uv run ruff check .
uv run pyright
shellcheck -S warning -s bash src/dotkeep/data/*.sh src/dotkeep/data/pre-commit src/dotkeep/builtin/*.sh docs/demo/setup.sh
uv run pytest
```

pyright runs in strict mode. The tests need chezmoi, git and gitleaks. One test checks the
public-repo guard against a public GitHub repo, so it needs the network.

## Adding a built-in plugin

1. Add `src/dotkeep/builtin/<name>.sh` with a `summary` header, and `requires`, `any` and
   `setting` headers where they apply. Prefer a list plugin, with `list` and `install`. Use
   `capture` and `restore` only for what a list cannot hold. See
   [docs/plugins.md](docs/plugins.md#what-dotkeep-checks) for what dotkeep checks.
2. Test it on your machine:

   ```bash
   uv run dotkeep plugin add <name>
   uv run dotkeep plugin run <name>
   uv run dotkeep restore <name>
   ```

3. Add it to the built-in list in `docs/plugins.md`. A test checks this.
4. Run shellcheck on it.

A built-in plugin must never print a secret, and must read paths from settings rather than hard
code them.

## Pull requests

- Keep a pull request to one change.
- Use [conventional commit](https://www.conventionalcommits.org) subjects, such as
  `feat(plugin): add apt plugin` or `fix: keep the leading space of git status`.
- Add or update a test when you change behavior.
- Update the README or `docs/plugins.md` when you change what users see.

## Releasing

Maintainers only.

1. Bump `version` in `pyproject.toml`, commit and push.
2. Tag the commit with the version and push the tag:

   ```bash
   git tag v1.0.1 && git push origin v1.0.1
   ```

The release workflow checks the tag against `pyproject.toml`, runs CI, publishes to PyPI with
trusted publishing, and creates the GitHub release with generated notes, the wheel and the sdist.
A release that already exists keeps its notes, and gets the files added.

It then opens a pull request on [rdyv/homebrew-tap](https://github.com/rdyv/homebrew-tap) with
the new formula, written by `.github/tap/formula.py`. The tap's CI installs and tests it. Merge
the pull request when CI passes. The workflow needs the `TAP_TOKEN` secret: a fine-grained token
with contents and pull requests write access to the tap.
