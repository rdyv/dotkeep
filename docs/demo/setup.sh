#!/bin/bash
# Builds two throwaway machines for docs/demo/demo.tape, a laptop and a new laptop, each with its
# own HOME, and a local bare remote they share. The laptop has dotkeep set up and fresh agent
# memories, skills, rules and editor settings for sync to capture. claude, codex and cursor are
# stubs, and so are launchctl and systemctl, so the demo never installs a real background job.
# Usage: docs/demo/setup.sh [folder], default /tmp/dkdemo. Needs chezmoi, gitleaks, git and uv.
set -euo pipefail

DEMO="${1:-/tmp/dkdemo}"
CHECKOUT="$(cd "$(dirname "$0")/../.." && pwd)"
UV="$(command -v uv)"
TOOLS="$(dirname "$(command -v chezmoi)"):$(dirname "$(command -v gitleaks)")"
REPO=git@github.com:you/dotfiles.git

rm -rf "${DEMO:?}"
mkdir -p "$DEMO/bin"
git init -q --bare --initial-branch=main "$DEMO/remote.git"

for tool in claude codex launchctl systemctl; do
    printf '#!/bin/sh\nexit 0\n' > "$DEMO/bin/$tool"
done
cat > "$DEMO/bin/cursor" <<'STUB'
#!/bin/sh
case "$1" in
    --list-extensions) cat "$HOME/.cursor-extensions" 2>/dev/null ;;
    --install-extension) echo "$2" >> "$HOME/.cursor-extensions" ;;
esac
STUB
chmod +x "$DEMO/bin/"*

# One environment file per machine. The prompt names the machine.
machine() {
    cat > "$DEMO/$1.sh" <<ENV
export HOME="$DEMO/$1"
export PATH="$DEMO/bin:\$HOME/.local/bin:$TOOLS:/usr/local/bin:/usr/bin:/bin"
export GIT_CONFIG_GLOBAL="\$HOME/.gitconfig"
export PS1="\[\e[1;35m\]$1 ❯\[\e[0m\] "
cd "\$HOME"
ENV
    mkdir -p "$DEMO/$1/.config/chezmoi"
    printf '[data]\n    host = "%s"\n' "$1" > "$DEMO/$1/.config/chezmoi/chezmoi.toml"
    (
        # shellcheck source=/dev/null
        . "$DEMO/$1.sh"
        git config --global user.name "You"
        git config --global user.email "you@example.com"
        git config --global init.defaultBranch main
        git config --global "url.$DEMO/remote.git.insteadOf" "$REPO"
        UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/dkdemo-uv-cache}" "$UV" tool install -q "$CHECKOUT"
    )
}
machine laptop
machine new-laptop

# The laptop: a few dotfiles, Cursor settings and extensions, dotkeep set up and synced once.
# shellcheck source=/dev/null
. "$DEMO/laptop.sh"
mkdir -p ~/.config/git ~/.config/Cursor/User
printf 'export EDITOR=nvim\nalias ll="ls -la"\n' > ~/.bashrc
printf '*.swp\n' > ~/.config/git/ignore
printf '{\n  "editor.fontSize": 14\n}\n' > ~/.config/Cursor/User/settings.json
printf '%s\n' anthropic.claude-code dbaeumer.vscode-eslint esbenp.prettier-vscode \
    eamodio.gitlens ms-python.python tamasfe.even-better-toml > ~/.cursor-extensions
chezmoi init > /dev/null
chezmoi add ~/.bashrc ~/.config/git/ignore ~/.config/Cursor/User/settings.json
git -C ~/.local/share/chezmoi remote add origin "$REPO"
dotkeep init > /dev/null 2>&1 < /dev/null
dotkeep plugin add agent-memories editor-extensions > /dev/null
printf '\neditor-extensions.editors = ["cursor"]\n' >> ~/.dotkeep/config.toml
dotkeep sync --yes "chore: first sync" > /dev/null 2>&1

# What the agents and the editor learned since: the drift the demo captures.
mkdir -p ~/.claude/projects/-work-app/memory ~/.claude/skills/review ~/.codex ~/.cursor/commands
cat > ~/.claude/CLAUDE.md <<'MD'
Answer briefly. Use conventional commits.
MD
cat > ~/.claude/projects/-work-app/memory/MEMORY.md <<'MD'
- This repo uses pnpm, never npm.
- Run the API tests with: pnpm test --filter api
MD
cat > ~/.claude/skills/review/SKILL.md <<'MD'
---
name: review
description: Review the current diff for bugs before a commit.
---
Read the diff, list each bug with its file and line, and suggest a fix.
MD
cat > ~/.codex/AGENTS.md <<'MD'
Run pnpm lint before you say a change is done.
MD
cat > ~/.cursor/commands/pr.md <<'MD'
Write a pull request description: one short paragraph, then bullets.
MD
printf '{\n  "editor.fontSize": 15,\n  "editor.formatOnSave": true\n}\n' \
    > ~/.config/Cursor/User/settings.json
echo charliermarsh.ruff >> ~/.cursor-extensions
