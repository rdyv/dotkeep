# dotkeep

[![ci](https://github.com/rdyv/dotkeep/actions/workflows/ci.yml/badge.svg)](https://github.com/rdyv/dotkeep/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dotkeep)](https://pypi.org/project/dotkeep/)

dotkeep keeps a [chezmoi](https://chezmoi.io) repo in step with your machine, on macOS and Linux.

Apps rewrite their own config. `brew install` does not update your Brewfile. A new file in a
tracked folder stays untracked. So the repo falls behind the machine, and you only find out on
the next new machine. `dotkeep sync` captures all of that, commits it and pushes it. With
`dotkeep auto on`, it does this in the background. On a new machine, `dotkeep restore` installs
it all again.

```
$ dotkeep sync
● Re-adding modified files
     282  tracked files
● Adding new files in watched paths
       3  ~/.config/git
      12  ~/.config/nvim
● Refreshing Brewfile
     354  .dotkeep/hosts/laptop/Brewfile

   M .dotkeep/hosts/laptop/Brewfile
Commit message (chore: sync laptop 2026-12-12):
✓ Pushed 1a2b3c4
```

## How it works

```mermaid
flowchart LR
    subgraph home["$HOME"]
        files["changed dotfiles"]
        new["new files in watched folders"]
        tools["brew, npm, editors, ..."]
        settings["~/.dotkeep<br/>config and plugins"]
    end
    subgraph repo["chezmoi source repo"]
        dot["dot_* files"]
        lists[".dotkeep/hosts/&lt;host&gt;/"]
        hook{"pre-commit hook<br/>no secrets, binaries<br/>or big files"}
    end
    remote[("private remote")]

    files -- "re-add" --> dot
    settings -- "add" --> dot
    new -- "watch plugin" --> dot
    tools -- "plugins" --> lists
    dot --> hook
    lists --> hook
    hook -- "commit, pull --rebase, push" --> remote
    remote -. "dotkeep update: pull, chezmoi apply" .-> home
    lists -. "dotkeep restore: install" .-> tools
```

`sync` runs `chezmoi re-add` for the files you track. Then it runs the plugins your config lists:
small bash files that capture what `re-add` cannot, such as package lists and new files in a
folder. Each machine writes its lists to its own folder, so two machines never overwrite each
other. `update` goes the other way: it pulls and runs `chezmoi apply`. `restore` installs what
the lists record.

chezmoi's own `autoCommit` and `autoPush` only commit what you change through chezmoi. dotkeep
also captures what apps and package managers change behind its back.

## Quick start

You need Python 3.13 or later, [chezmoi](https://chezmoi.io/install/), git and
[gitleaks](https://github.com/gitleaks/gitleaks#installing).

1. Install dotkeep.

   ```bash
   uv tool install dotkeep        # or: pipx install dotkeep
   ```

2. Give chezmoi a private remote. Skip this if your chezmoi repo already has one.

   ```bash
   chezmoi init
   gh repo create dotfiles --private
   chezmoi git -- remote add origin git@github.com:<you>/dotfiles.git
   ```

3. Set up this machine. `init` installs the pre-commit hook and writes `~/.dotkeep/config.toml`.

   ```bash
   dotkeep init                   # also offers the plugins this machine has tools for
   dotkeep config --edit          # set the folders to watch
   dotkeep plugin list            # see what else sync can capture
   dotkeep doctor                 # check the setup
   ```

4. Sync, then let it run on its own.

   ```bash
   dotkeep sync --dry-run         # see what would be committed
   dotkeep sync
   dotkeep auto on
   ```

git config is not cloned, so run `dotkeep init` once on every machine. Upgrade with
`uv tool upgrade dotkeep`. For tab completion, run `dotkeep --install-completion`.

## Day to day

```bash
dotkeep sync ["msg"] [--yes]   # capture drift, commit, pull --rebase, push
dotkeep sync --dry-run         # capture and show the changes, no commit
dotkeep update                 # pull, apply, run chezmoi scripts
dotkeep restore [--from HOST]  # install what the lists record
dotkeep status                 # last runs, drift, ahead/behind, auto, and what needs attention
dotkeep fix                    # repair what a failed run left, in one go
dotkeep auto on|off            # sync and update at login and on an interval
dotkeep plugin ...             # list, add, remove, show, new, run
dotkeep config [--edit]        # show or edit ~/.dotkeep/config.toml
dotkeep doctor                 # check tools, repo, hook, config and plugins
dotkeep help                   # all of this, plus new machine setup and facts
```

Thin wrappers, for the one-off jobs, so one command covers the day:

```bash
dotkeep add [--secret] <file>  # chezmoi add, encrypted with --secret
dotkeep forget|edit <file>     # chezmoi forget, or chezmoi edit --apply
dotkeep diff|ls|cd             # chezmoi diff, managed, cd
dotkeep secret [ls|show|copy|add|rm] <name>   # pass, if you use it
```

On one machine, `sync` is all you need. Run `update` on a new machine, or when `status` shows `R`:
a chezmoi script changed and has not run yet.

Background runs skip chezmoi scripts, because scripts can install apps or ask for sudo. They also
skip encrypted files while the GPG key is locked, so they never prompt. A failed pull or push is
retried twice, 30 seconds apart, so a network blip heals itself. A run that still fails sends a
notification with the reason. Then `dotkeep fix` pushes what was left, pulls, applies and runs
the waiting scripts.

## Everything in ~/.dotkeep

```
~/.dotkeep/
  config.toml      settings, backed up by sync
  plugins/         your own plugins, backed up by sync
  state/           last runs and the lock, for this machine only
  logs/auto.log    background runs, for this machine only
```

Set `DOTKEEP_HOME` to use another folder. [docs/config.md](docs/config.md) describes every
setting. A short config:

```toml
host = "laptop"

[sync]
plugins = ["watch", "brew", "git-repos"]

[plugins.watch]
paths = ["~/.config/nvim", "~/.ssh/config"]

[plugins.git-repos]
root = "~/code"
```

## Plugins

A plugin is a bash file. `sync` runs its `capture` function, and `restore` runs its `restore`
function. The config lists which ones run, in order. These ship with dotkeep, and upgrade with
it. All but `watch` can restore:

- `watch`: new files in watched folders, not only the tracked ones
- `brew`: Brewfile from Homebrew
- `apt`: manually installed apt packages, on Debian and Ubuntu
- `npm-global`: global npm packages
- `editor-extensions`: extensions of VS Code style editors
- `user-tools`: uv, pipx, cargo and go tools
- `git-repos`: remotes and branches of your git checkouts
- `claude-mcp`: Claude Code MCP servers, encrypted

```bash
dotkeep plugin add brew apt    # run them during sync
dotkeep plugin show git-repos  # its settings and source
dotkeep plugin new my-tool     # write your own, in ~/.dotkeep/plugins
dotkeep plugin run my-tool     # run one alone, without committing
```

Configure a built-in plugin in `[plugins.<name>]`, instead of copying it. To change one
completely, put a plugin with the same name in `~/.dotkeep/plugins`. Yours replaces the
built-in one.

A plugin is a few lines of bash:

```bash
# summary: Brewfile from Homebrew
# requires: brew

capture() {
    step "Refreshing Brewfile"
    brew bundle dump --force --file="$SRC/$LISTS/Brewfile" >/dev/null 2>&1
    entries "$LISTS/Brewfile"
}

restore() {
    step "Installing what the Brewfile lists"
    brew bundle install --file="$SRC/$LISTS/Brewfile"
}
```

[docs/plugins.md](docs/plugins.md) has the headers, the variables, the helpers and the rules for a
good plugin.

## Restoring on a new machine

`chezmoi init --apply` restores your files and `~/.dotkeep`. Then `restore` installs what the
lists record: packages, extensions, tools, git checkouts and MCP servers.

```bash
dotkeep restore                       # this machine's lists, every enabled plugin
dotkeep restore --from laptop         # another machine's lists
dotkeep restore brew git-repos --yes  # some plugins, without asking
```

It shows the plan and asks once before it installs anything. Each plugin installs only what is
missing, so a second run is safe. A failed plugin does not stop the others.

chezmoi `run_onchange_` scripts still work, if you prefer chezmoi to install on every `apply`.
[docs/plugins.md](docs/plugins.md#restore-with-a-chezmoi-script) shows one.

## Safety

`sync` can run unattended, so it checks before every commit and push:

- It refuses to run without the pre-commit hook that `init` installs.
- The hook blocks credentials (gitleaks), binaries other than `.gpg` and `.plist` files, files
  over 1 MB, logs, `.env` files and `.DS_Store`.
- It refuses to push to a public repo. It tries an anonymous clone of every push URL of the
  remote `git push` uses, with your git config turned off. Only a public repo allows that.
- A failing plugin stops the run before the commit, so a half-written list is never pushed.

## Troubleshooting

After a failed run, start with `dotkeep fix`. It repairs everything except a real conflict.
For setup problems, `dotkeep doctor` checks everything below and says what to run.

- **No pre-commit hook.** Run `dotkeep init`. git config is not cloned, so each machine needs it.
- **A public repo.** Make the repo private, or point the push remote at a private one.
- **Commit blocked.** The hook printed the files. Add them to `.chezmoiignore`, or unstage them
  with `git restore --staged <path>` in `chezmoi cd`. For a false positive, add a
  `gitleaks:allow` comment.
- **Non-interactive, re-run with --yes.** `sync` asks for a commit message only on a terminal.
- **Plugin failed.** Run it alone with `dotkeep plugin run <name>` to see its output.
- **No lists for this host.** `restore` reads this machine's lists. Name another machine with
  `--from`. The error lists the machines that have lists.
- **Unknown plugins in config.toml.** A plugin in `sync.plugins` does not exist. Check
  `dotkeep plugin list`.
- **Pull failed: another machine changed a file.** Two machines changed the same tracked file.
  Resolve it in `dotkeep cd`, then run `dotkeep fix`.
- **Pull failed** with another reason. The rest of the line is git's own error, such as a network
  or SSH problem. Fix that, then run `dotkeep fix`.
- **Background runs.** `dotkeep status` shows the last runs. The full log is
  `~/.dotkeep/logs/auto.log`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). New built-in plugins are welcome.

## License

MIT
