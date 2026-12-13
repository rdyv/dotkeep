# Guide

How to set up dotkeep, use it every day, move to a new machine and fix a failed run. Settings are
in [config.md](config.md), and plugins in [plugins.md](plugins.md).

- [Getting started](#getting-started)
- [Commands](#commands)
- [New machine](#new-machine)
- [Safety](#safety)
- [Troubleshooting](#troubleshooting)

## Getting started

### Requirements

- macOS or Linux
- [chezmoi](https://chezmoi.io/install/), git and [gitleaks](https://github.com/gitleaks/gitleaks#installing)
- Python 3.13 or later, unless you install with Homebrew

### Install

```bash
brew install rdyv/tap/dotkeep    # Homebrew, brings chezmoi and gitleaks too
uv tool install dotkeep          # or uv
pipx install dotkeep             # or pipx
```

Upgrade with `brew upgrade dotkeep` or `uv tool upgrade dotkeep`. For tab completion, run
`dotkeep --install-completion`.

### Set up your first machine

```bash
dotkeep init --new         # private GitHub repo, pre-commit hook, config, plugin suggestions
dotkeep config --edit      # set the folders to watch
dotkeep doctor             # check the setup
```

`init --new` creates a private repo called `dotfiles` with the
[GitHub CLI](https://cli.github.com), so sign in with `gh auth login` first. Give another name
after `--new`. If you already keep dotfiles in a chezmoi repo with a private remote, run
`dotkeep init` instead. dotkeep refuses to push to a public repo.

`init` offers the built-in plugins this machine has the tools for. git config is not cloned, so
run `dotkeep init` once on every machine.

### Sync

```bash
dotkeep sync --dry-run     # see what would be committed
dotkeep sync               # capture, commit, pull --rebase, push, apply
dotkeep daemon on          # do it at login and every 6 hours
```

### How it works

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
    remote -. "then: chezmoi apply" .-> home
    lists -. "dotkeep restore: install" .-> tools
```

`sync` runs `chezmoi re-add` for the files you track. Then it runs the plugins your config lists:
small bash files that capture what `re-add` cannot, such as package lists and new files in a
folder. Each machine writes its lists to its own folder, so two machines never overwrite each
other. Then it commits, pulls what your other machines pushed, pushes, and runs `chezmoi apply`
to bring their changes into `$HOME`. `restore` installs what the lists record.

chezmoi's own `autoCommit` and `autoPush` only commit what you change through chezmoi. dotkeep
also captures what apps and package managers change behind its back.


## Commands

`dotkeep help` shows all of this, with your own config path, repo, GPG key and getting started
steps at the top. Every command takes `--help`.

### Daily

```bash
dotkeep sync ["msg"] [--yes]   # capture drift, commit, pull --rebase, push, apply
dotkeep sync --dry-run         # capture and show the changes, no commit
dotkeep status                 # last runs, drift, ahead and behind, and what needs attention
dotkeep fix                    # repair what a failed run left, in one go
dotkeep daemon on|off          # sync at login and every 6 hours
```

### Setup

```bash
dotkeep init [REPO]            # hook and config, once per machine. REPO sets up a new one
dotkeep init --new [NAME]      # the same, with a new private GitHub repo
dotkeep doctor                 # check tools, repo, hook, config and plugins
dotkeep restore [--from HOST]  # install what the lists record
dotkeep config [--edit]        # show or edit ~/.dotkeep/config.toml
```

### Files and secrets

Thin wrappers, so one command covers the day:

```bash
dotkeep add [--secret] <file>  # chezmoi add, encrypted with --secret
dotkeep forget|edit <file>     # chezmoi forget, or chezmoi edit --apply
dotkeep diff|ls|cd             # chezmoi diff, managed, cd
dotkeep secret [ls|show|copy|add|rm] <name>   # pass, if you use it
```

### Plugins

```bash
dotkeep plugin list            # every plugin, and which ones sync runs
dotkeep plugin add|remove <name>
dotkeep plugin show <name>     # its settings and source
dotkeep plugin new <name>      # write your own
dotkeep plugin run <name>      # run one alone, without committing
```

### Background runs

`dotkeep daemon on` installs a launchd agent on macOS, or a systemd user timer on Linux. It runs
`sync` at login and every `daemon.interval_hours`.

- It records the PATH of the shell that ran `daemon on`, so background runs find the same tools.
  Run `daemon on` again after you change your PATH.
- It skips chezmoi scripts, because they can install apps or ask for sudo.
- It skips encrypted files while the GPG key is locked, so it never prompts.
- It retries a failed pull or push twice, 30 seconds apart.
- A run that still fails sends a notification with the reason. Run `dotkeep fix`.

The log is `~/.dotkeep/logs/daemon.log`. `dotkeep status` shows the last runs.

## New machine

1. Bring your SSH and GPG private keys, such as on a USB drive. They are not in the repo, and
   nothing decrypts without them. On the old machine:

   ```bash
   gpg --export-secret-keys --armor <key> > /Volumes/usb/secret-key.asc
   cp ~/.ssh/id_ed25519 /Volumes/usb/
   ```

2. Install dotkeep. Homebrew brings chezmoi and gitleaks with it.

   ```bash
   brew install rdyv/tap/dotkeep
   ```

3. Set up the machine from your repo.

   ```bash
   dotkeep init git@github.com:<you>/dotfiles.git
   ```

   With a repo, `init` does the whole setup:
   - checks that SSH can read the repo. If not, it loads your keys with `ssh-add`, or asks for
     the key file and copies it to `~/.ssh`;
   - clones the repo with `chezmoi init`;
   - checks for the GPG key the repo encrypts with. If it is missing, it asks for the exported
     secret key, imports it and trusts it;
   - applies the repo, which restores your files and `~/.dotkeep`;
   - installs the pre-commit hook;
   - restores what another machine's lists record, after it shows the plan and asks once;
   - turns on background sync.

   With several machines' lists it asks which one to install from. If it stops, fix what it says
   and run it again: it picks up where it stopped. With uv or pipx,
   [install chezmoi](https://chezmoi.io/install/) and gitleaks yourself first.

`dotkeep help` prints these steps with your own repo URL and GPG key.

### Restore

`restore` runs the `restore` function of each enabled plugin: packages, extensions, tools, git
checkouts and MCP servers.

```bash
dotkeep restore                       # this machine's lists, every enabled plugin
dotkeep restore --from laptop         # another machine's lists
dotkeep restore brew git-repos --yes  # some plugins, without asking
```

- It shows the plan and asks once before it installs anything.
- Each plugin installs only what is missing, so a second run is safe.
- A failed plugin does not stop the others.

To install on every `chezmoi apply` instead, use a `run_onchange_` script. See
[plugins.md](plugins.md#restore-with-a-chezmoi-script).

## Safety

`sync` can run unattended, so it checks before every commit and push.

- **Pre-commit hook.** `sync` refuses to run without the hook that `init` installs. The hook
  blocks credentials (gitleaks), binaries other than `.gpg` and `.plist` files, files over 1 MB,
  logs, `.env` files and `.DS_Store`.
- **Private repos only.** `sync` tries an anonymous clone of every push URL of the remote that
  `git push` uses, with your git config turned off. Only a public repo allows that, and then
  `sync` stops.
- **No half-written lists.** A failing plugin stops the run before the commit.
- **No prompts in the background.** Background runs skip chezmoi scripts, and skip encrypted
  files while the GPG key is locked.
- **Secrets stay encrypted.** `dotkeep add --secret` stores a file encrypted. Plugins that save
  tokens, such as `agent-memories`, write `.asc` files through `chezmoi encrypt`.

Report a security problem privately. See [SECURITY.md](../SECURITY.md).

## Troubleshooting

Start with `dotkeep status`. It ends with what needs attention.

- After a failed run, run `dotkeep fix`. It finishes a half-done pull, pushes what was left,
  applies other machines' changes and runs waiting scripts. Only a real conflict stops it.
- For setup problems, run `dotkeep doctor`. It checks the tools, repo, hook, config and plugins,
  and says what to run.

### Messages

- **No pre-commit hook.** Run `dotkeep init`. git config is not cloned, so each machine needs it.
- **A public repo.** Make the repo private, or point the push remote at a private one.
- **Commit blocked.** The hook printed the files. Add them to `.chezmoiignore`, or unstage them
  with `git restore --staged <path>` in `dotkeep cd`. For a false positive, add a
  `gitleaks:allow` comment.
- **Non-interactive, re-run with --yes.** `sync` asks for a commit message only on a terminal.
- **Plugin failed.** Run it alone with `dotkeep plugin run <name>` to see its output.
- **Unknown plugins in config.toml.** A name in `plugins.enabled` does not exist. Check
  `dotkeep plugin list`.
- **No lists for this host.** `restore` reads this machine's lists. Name another machine with
  `--from`. The error lists the machines that have lists.
- **Pull failed: another machine changed a file.** Two machines changed the same tracked file.
  Resolve it in `dotkeep cd`, then run `dotkeep fix`.
- **Pull failed** with another reason. The rest of the line is git's own error, such as a
  network or SSH problem. Fix that, then run `dotkeep fix`.
- **R in the drift list.** A chezmoi script changed and has not run yet. Run `dotkeep sync` in
  a terminal.

### Background runs

`dotkeep status` shows the last runs, and the full log is `~/.dotkeep/logs/daemon.log`. If a
background run records different lists than a run by hand, its PATH differs from your shell's.
Run `dotkeep daemon on` again from your usual shell.
