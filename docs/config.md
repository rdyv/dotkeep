# Configuration

dotkeep reads `~/.dotkeep/config.toml`. `dotkeep init` writes it with comments, `dotkeep config`
shows it and `dotkeep config --edit` opens it. `sync` backs it up with the rest of your config,
so every machine gets the same settings.

Set `DOTKEEP_HOME` to keep everything in another folder.

## Settings

```toml
# Name of this machine. Its lists go to its own folder. Empty uses the host value of your
# repo's config, then the hostname.
host = ""

[sync]
# Where each machine writes its install lists, inside your synced repo. {host} is this machine.
lists = ".dotkeep/hosts/{host}"
# Commit subject when you do not give one. {host} and {date} are filled in.
commit_message = "chore: sync {host} {date}"

[daemon]
# How often the background job runs, besides at login.
interval_hours = 6

[plugins]
# Plugins that run, in this order. dotkeep plugin add and remove change this list.
enabled = ["watch"]

# Settings for each plugin, as <plugin>.<key>. See them with: dotkeep plugin show <name>
watch.paths = ["~/.config/git"]
git-repos.root = "~/Developer"
```

After you change `interval_hours`, run `dotkeep daemon on` again.

Keep `{host}` as the last part of `sync.lists`. `dotkeep restore --from HOST` finds the other
machines' folders that way.

## Plugin settings

dotkeep passes each `plugins.<name>.<key>` setting to that plugin as a `PLUGIN_<KEY>` variable.
The key is upper-cased, and dashes become underscores:

- a string stays as it is: `git-repos.root = "~/code"` becomes `PLUGIN_ROOT=/home/you/code`;
- a list becomes one item per line: `watch.paths = ["a", "b"]` becomes `PLUGIN_PATHS=$'a\nb'`;
- `~/` at the start of a value becomes your home folder;
- `true` and `false` become the words `true` and `false`.

`dotkeep plugin show <name>` lists the settings a plugin reads.

## Folders

```
~/.dotkeep/
  config.toml      settings, backed up by sync
  plugins/         your own plugins, backed up by sync
  state/           last runs and the lock, for this machine only
  logs/daemon.log  background runs, for this machine only
```
