# Writing a plugin

A plugin is a bash file with up to two functions:

- `capture`, which `dotkeep sync` runs. It records something that `chezmoi re-add` cannot: a
  package list, a folder of new files, a value buried in a big state file.
- `restore`, optional, which `dotkeep restore` runs on a new machine. It installs what the list
  records.

```bash
dotkeep plugin new my-tool --summary "Plugins installed in my-tool"
$EDITOR ~/.dotkeep/plugins/my-tool.sh
dotkeep plugin run my-tool        # runs capture, commits nothing
dotkeep restore my-tool           # runs restore, after asking
```

`plugin new` writes the file from a template and adds it to `sync.plugins` in the config.

## Built-in plugins

These ship with dotkeep and upgrade with it. All but `watch` can restore.

- `watch`: new files in watched folders, not only the tracked ones
- `agent-memories`: memories, rules, skills and commands of Claude Code, Codex, Gemini CLI,
  Cursor, GitHub Copilot, opencode, Amp, Windsurf, Kiro, Cline and Roo Code, and Claude Code MCP
  servers, encrypted
- `brew`: Brewfile from Homebrew
- `apt`: manually installed apt packages, on Debian and Ubuntu
- `npm-global`: global npm packages
- `editor-extensions`: extensions of VS Code style editors
- `user-tools`: uv, pipx, cargo and go tools
- `git-repos`: remotes and branches of your git checkouts

Configure one in `[plugins.<name>]` of the config, instead of copying it. To change one
completely, put a plugin with the same name in `~/.dotkeep/plugins`.

## Where plugins come from

- **Built-in** plugins ship with dotkeep and upgrade with it. Configure them in the config; do
  not copy them.
- **Your own** plugins live in `~/.dotkeep/plugins/<name>.sh`, and `sync` backs them up. One with
  the same name as a built-in plugin replaces it.

`sync.plugins` in the config lists which plugins run, in order. A plugin that is not on the list
does not run.

## Headers

The comment lines at the top describe the plugin:

```bash
# summary: Remotes and branches of your git checkouts
# requires: git
# any: code cursor
# setting: root  folder that holds your checkouts, default ~/Developer
```

- `summary`: one line, shown by `dotkeep plugin list`.
- `requires`: commands the plugin needs, separated by spaces. When one is missing, `sync` skips
  the plugin and says so. That keeps one config working on machines with different tools.
- `any`: commands of which the plugin needs at least one. With none installed, `sync` skips it.
- `dotkeep init` offers each built-in plugin whose `requires` and `any` commands this machine
  has.
- `setting`: a key the plugin reads from `[plugins.<name>]`, then a description. Repeat it for
  each key. `dotkeep plugin show` and `dotkeep plugin add` show them.

## Variables

| Variable | Value |
|---|---|
| `SRC` | the chezmoi source directory |
| `LISTS` | the list folder, relative to `SRC`, from `sync.lists`. In `restore --from HOST`, that machine's folder |
| `HOST` | the machine name |
| `OS` | `darwin` or `linux` |
| `SKIP_ENCRYPTED` | `true` in a background run while the GPG key is locked |
| `PLUGIN_<KEY>` | each setting in `[plugins.<name>]`, see [config.md](config.md#plugin-settings) |

dotkeep creates `$SRC/$LISTS` before it runs a plugin.

## Helpers

| Helper | What it does |
|---|---|
| `step "title"` | prints a heading for what the plugin does next |
| `show <count> <what> [note]` | prints a result line, such as `354  Brewfile` |
| `note "message"` | prints a warning in yellow |
| `entries <path>` | shows the number of lines in a file under `SRC`, without blanks and comments |
| `watch <glob>...` | tracks every file that matches, new files included, and shows a count per glob |

Anything else the plugin prints is shown dimmed under the step.

## Rules for a good plugin

- **Name what it needs.** Put the commands in `requires` or `any`, and let dotkeep skip the
  plugin on a machine without them.
- **Make it configurable.** Read paths and choices from `PLUGIN_<KEY>` with a default, such as
  `root="${PLUGIN_ROOT:-$HOME/Developer}"`, and declare them with `setting`.
- **Write only under `$SRC/$LISTS`.** That folder belongs to this machine, so two machines never
  write the same file.
- **Make the output stable.** Sort lists, and leave out timestamps, ids and anything that changes
  on every run. A plugin whose output changes every time makes a commit on every sync.
- **End with a count.** Use `entries` or `show`, so each sync also reminds you what is backed up.
- **Encrypt secrets.** Pipe them through `chezmoi encrypt` and write a `.asc` file. When
  `SKIP_ENCRYPTED` is `true`, skip that part and say so with `note`. The `agent-memories`
  plugin shows how.
- **Restore only what is missing.** Compare the list with what is installed, and install the
  difference. Then a second `restore` is safe, and fast. Never remove what the list lacks.
- **Fail loudly.** The plugin runs with `set -euo pipefail`. A failure stops `sync` before the
  commit, which is what you want when a list is half written. Add `|| true` only where an empty
  result is fine, as `grep -v` returns 1 when nothing is left.

## Example

```bash
# summary: Global npm packages
# requires: npm

installed() {
    npm ls -g --depth=0 --parseable 2>/dev/null \
        | tail -n +2 \
        | sed 's|.*/node_modules/||' \
        | grep -v '^npm$' \
        | sort || true
}

capture() {
    step "Recording global npm packages"
    installed > "$SRC/$LISTS/npm-global.txt"
    entries "$LISTS/npm-global.txt"
}

restore() {
    local list="$SRC/$LISTS/npm-global.txt" packages=()
    [[ -f "$list" ]] || return 0
    step "Installing global npm packages"
    mapfile -t packages < <(comm -13 <(installed) <(sort "$list"))
    if (( ${#packages[@]} )); then
        npm install -g "${packages[@]}"
    fi
    show "${#packages[@]}" "npm packages installed"
}
```

Code outside the functions runs before either one, so keep it to helper functions.

## How plugins talk to dotkeep

dotkeep runs each plugin in its own bash process: it sources a prelude that defines the helpers,
sources the plugin, then calls `capture` or `restore`. Each helper prints one line that starts with the byte `\x1e`, then tab-separated fields:

```
\x1estep<TAB>Refreshing Brewfile
\x1eshow<TAB>354<TAB>.dotkeep/hosts/laptop/Brewfile<TAB>
\x1enote<TAB>GPG key locked, skipped
```

dotkeep renders those lines. Everything else is printed as it is, dimmed.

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
