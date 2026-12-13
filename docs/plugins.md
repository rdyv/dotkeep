# Writing a plugin

A plugin is a bash file that records something `chezmoi re-add` cannot see, and puts it back on a
new machine. It has one of two shapes:

- **A list plugin** defines `list()`, which prints what is installed, one item per line. It can
  define `install()` too. dotkeep saves the list and, on `restore`, passes `install()` the items
  the machine lacks. Use this shape for packages, extensions and tools.
- **A capture plugin** defines `capture()`, which writes its own files, and can define
  `restore()`. Use it for what a list cannot hold: a Brewfile, a folder of new files, a value
  buried in a big state file.

A plugin that mixes the two shapes does not run.

```bash
dotkeep plugin new my-tool --summary "Plugins installed in my-tool"
$EDITOR ~/.dotkeep/plugins/my-tool.sh
dotkeep plugin run my-tool        # runs list() or capture(), commits nothing
dotkeep restore my-tool           # runs install() or restore(), after asking
```

`plugin new` writes a list plugin from a template and adds it to `plugins.enabled` in the config.

## A list plugin

```bash
# summary: Global npm packages
# requires: npm

list() {
    npm ls -g --depth=0 --parseable | tail -n +2 | sed 's|.*/node_modules/||'
}

install() {
    npm install -g "$@"
}
```

On `sync`, dotkeep:

1. runs `list()` and reads what it prints on stdout;
2. drops blank lines and repeats, and sorts the rest;
3. writes it to `$SRC/$LISTS/<name>.txt`, and shows the count.

On `restore`, dotkeep:

1. runs `list()`, and compares it with the saved list;
2. calls `install()` once, with every saved item that `list()` does not print;
3. runs `list()` again, and fails if an item is still missing.

So `install()` only has to install what it is given. It never removes anything, and a second
`restore` installs nothing.

## A capture plugin

```bash
# summary: Brewfile from Homebrew
# requires: brew
# lists: Brewfile

capture() {
    step "Refreshing Brewfile"
    brew bundle dump --force --file="$SRC/$LISTS/Brewfile" >/dev/null
    entries "$LISTS/Brewfile"
}

restore() {
    [[ -f "$SRC/$LISTS/Brewfile" ]] || return 0
    step "Installing what the Brewfile lists"
    brew bundle install --file="$SRC/$LISTS/Brewfile"
}
```

Write under `$SRC/$LISTS`, or add files with `chezmoi add` or the `watch` helper. End with
`entries` or `show`, so each sync also shows what is backed up. Keep the output stable: sort
lists, and leave out timestamps and ids, or every sync makes a commit.

## What dotkeep checks

A plugin runs unattended in the background, so dotkeep checks what it does. When a check fails,
`sync` stops before the commit and says why.

- **The shape.** `list()` or `capture()`, with `install()` only next to `list()` and `restore()`
  only next to `capture()`. `bash -n` must pass. `dotkeep plugin list` and `dotkeep doctor` show
  a plugin that breaks this.
- **No prompts.** `list()` and `capture()` run without a terminal, so `read`, `sudo` and other
  prompts fail at once. Only `install()` and `restore()` can ask for a password.
- **A time limit.** `list()` and `capture()` are stopped after 5 minutes.
- **What it changes.** A capture plugin may not delete a file, change another machine's list
  folder or change chezmoi's own `.chezmoi*` files. A list plugin may not change the repo at all:
  dotkeep writes its list. dotkeep undoes what breaks these rules.
- **What a list holds.** The output of `list()` must be UTF-8 text without tabs or other control
  characters.
- **No lost lists.** When `list()` prints nothing but the saved list has items, dotkeep keeps the
  saved list and stops. That is far more often a broken tool than a machine where you uninstalled
  everything. If you did, delete the file.
- **Real installs.** After `install()`, every item must show up in `list()`.
- **Known settings.** A `plugins.<name>.<key>` setting that the plugin does not declare with
  `setting` gets a warning, so a typo does not go unnoticed.

## Built-in plugins

These ship with dotkeep and upgrade with it. All but `watch` can restore.

- `watch`: new files in watched folders, not only the tracked ones
- `agent-memories`: memories, rules, skills and commands of Claude Code, Codex, Gemini CLI,
  Cursor, GitHub Copilot, opencode, Amp, Windsurf, Kiro, Cline and Roo Code, and Claude Code MCP
  servers, encrypted. Skills that the [skills](https://github.com/vercel-labs/skills) CLI
  installed are saved as their sources, and `restore` installs them again. Set
  `installed_skills = true` to back up their files too.
- `brew`: Brewfile from Homebrew, with taps, formulae and casks. The other plugins record the
  rest, so the Brewfile never lists a tool twice.
- `apps`: Mac apps that Homebrew did not install, as App Store apps, casks to install, or apps
  to install by hand. Set `ignore` for apps that your company's MDM installs.
- `apt`: manually installed apt packages, on Debian and Ubuntu
- `npm-global`: global npm packages, from Homebrew's node when there is one
- `uv-tools`: tools installed with `uv tool install`
- `pipx`: tools installed with pipx
- `cargo-crates`: crates installed with `cargo install`
- `go-tools`: tools installed with `go install`
- `editor-extensions`: extensions of VS Code style editors
- `git-repos`: remotes and branches of your git checkouts

Configure one with `plugins.<name>.<key>` in the config, instead of copying it. To change one
completely, put a plugin with the same name in `~/.dotkeep/plugins`.

## Where plugins come from

- **Built-in** plugins ship with dotkeep and upgrade with it. Configure them in the config; do
  not copy them.
- **Your own** plugins live in `~/.dotkeep/plugins/<name>.sh`, and `sync` backs them up. One with
  the same name as a built-in plugin replaces it.

`plugins.enabled` in the config lists which plugins run, in order. A plugin that is not on the list
does not run.

## Reference

### Functions

| Function | Shape | Runs on | Can prompt |
|---|---|---|---|
| `list()` | list | `sync`, and twice on `restore` | no |
| `install()` | list, optional | `restore`, with the missing items as arguments | yes |
| `capture()` | capture | `sync` | no |
| `restore()` | capture, optional | `restore` | yes |

Code outside the functions runs before each one, so keep it to helper functions and constants.

### Headers

The comment lines at the top describe the plugin:

```bash
# summary: Remotes and branches of your git checkouts
# requires: git
# any: code cursor
# setting: root  folder that holds your checkouts, default ~/Developer
```

- `summary`: one line, shown by `dotkeep plugin list`. A list plugin shows it as its step.
- `requires`: commands the plugin needs, separated by spaces. When one is missing, `sync` skips
  the plugin and says so. That keeps one config working on machines with different tools.
- `any`: commands of which the plugin needs at least one. With none installed, `sync` skips it.
- `dotkeep init` offers each built-in plugin whose `requires` and `any` commands this machine
  has.
- `setting`: a key the plugin reads from `plugins.<name>.<key>`, then a description. Repeat it for
  each key. `dotkeep plugin show` and `dotkeep plugin add` show them.
- `lists`: the files a capture plugin writes to `$LISTS`, separated by spaces. Globs work.
  `dotkeep plugin remove` deletes them from this machine's folder. A list plugin needs none: its
  list is `<name>.txt`.

### Variables

| Variable | Value |
|---|---|
| `SRC` | the chezmoi source directory |
| `LISTS` | the list folder, relative to `SRC`, from `sync.lists`. In `restore --from HOST`, that machine's folder |
| `HOST` | the machine name |
| `OS` | `darwin` or `linux` |
| `SKIP_ENCRYPTED` | `true` in a background run while the GPG key is locked |
| `PLUGIN_<KEY>` | each `plugins.<name>.<key>` setting, see [config.md](config.md#plugin-settings) |

dotkeep creates `$SRC/$LISTS` before it runs a plugin.

### Helpers

| Helper | What it does |
|---|---|
| `step "title"` | prints a heading for what the plugin does next |
| `show <count> <what> [note]` | prints a result line, such as `354  Brewfile` |
| `note "message"` | prints a warning in yellow |
| `entries <path>` | shows the number of lines in a file under `SRC`, without blanks and comments |
| `watch <glob>...` | tracks every file that matches, new files included, and shows a count per glob |

The helpers print to stderr, so they never end up in a list. Anything else a plugin prints is
shown dimmed under the step, except what `list()` prints on stdout.

### Errors

Plugins run with `set -euo pipefail`. A failure stops `sync` before the commit, which is what
you want when a list is half written. Add `|| true` only where an empty result is fine, as
`grep -v` returns 1 when nothing is left.

### Encrypted files

Pipe secrets through `chezmoi encrypt` and write a `.asc` file. When `SKIP_ENCRYPTED` is `true`,
skip that part and say so with `note`. The `agent-memories` plugin shows how.

### How plugins talk to dotkeep

dotkeep runs each function in its own bash process: it sources a prelude that defines the
helpers, sources the plugin, then calls the function. Each helper prints one line to stderr that
starts with the byte `\x1e`, then tab-separated fields:

```
\x1estep<TAB>Refreshing Brewfile
\x1eshow<TAB>354<TAB>.dotkeep/hosts/laptop/Brewfile<TAB>
\x1enote<TAB>GPG key locked, skipped
```

dotkeep renders those lines.

## Restore with a chezmoi script

`dotkeep restore` runs when you ask. To install on every `chezmoi apply` instead, add a
`run_onchange_` script. Put the list's checksum in a comment, so chezmoi runs the script again
when the list changes:

```bash
#!/bin/bash
# run_onchange_35-npm-global.sh.tmpl
# npm-global.txt: {{ include (printf ".dotkeep/hosts/%s/npm-global.txt" .host) | sha256sum }}
xargs npm install -g < "{{ .chezmoi.sourceDir }}/.dotkeep/hosts/{{ .host }}/npm-global.txt"
```

## Adding a built-in plugin

If your plugin is useful to others, send it to dotkeep. See
[CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-built-in-plugin).
