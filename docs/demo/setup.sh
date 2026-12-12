#!/bin/bash
# Builds a throwaway machine for docs/demo/demo.tape: its own HOME, a chezmoi repo with a few
# dotfiles, a local bare remote, dotkeep from this checkout, and some drift for sync to capture.
# Usage: docs/demo/setup.sh [folder], default /tmp/dkdemo. Needs chezmoi, gitleaks, git and uv.
set -euo pipefail

DEMO="${1:-/tmp/dkdemo}"
CHECKOUT="$(cd "$(dirname "$0")/../.." && pwd)"
UV="$(command -v uv)"
TOOLS="$(dirname "$(command -v chezmoi)"):$(dirname "$(command -v gitleaks)")"

rm -rf "${DEMO:?}/home" "${DEMO:?}/remote.git"
mkdir -p "$DEMO/home"
cat > "$DEMO/env.sh" <<ENV
export HOME="$DEMO/home"
export PATH="$TOOLS:\$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
export GIT_CONFIG_GLOBAL="\$HOME/.gitconfig"
export PS1="\[\e[1;35m\]❯\[\e[0m\] "
cd "\$HOME"
ENV
# shellcheck source=/dev/null
. "$DEMO/env.sh"

git config --global user.name "You"
git config --global user.email "you@example.com"
git config --global init.defaultBranch main
git config --global "url.$DEMO/remote.git.insteadOf" git@github.com:you/dotfiles.git
git init -q --bare "$DEMO/remote.git"

mkdir -p ~/.config/chezmoi ~/.config/nvim ~/.config/git
printf '[data]\n    host = "laptop"\n' > ~/.config/chezmoi/chezmoi.toml
chezmoi init >/dev/null
printf 'export EDITOR=nvim\nalias ll="ls -la"\n' > ~/.bashrc
printf 'vim.o.number = true\n' > ~/.config/nvim/init.lua
printf '*.swp\n' > ~/.config/git/ignore
chezmoi add ~/.bashrc ~/.config/nvim/init.lua ~/.config/git/ignore
git -C ~/.local/share/chezmoi remote add origin git@github.com:you/dotfiles.git
git -C ~/.local/share/chezmoi add -A
git -C ~/.local/share/chezmoi commit -qm "chore: first dotfiles"
git -C ~/.local/share/chezmoi push -qu origin main
UV_CACHE_DIR="${UV_CACHE_DIR:-/tmp/dkdemo-uv-cache}" "$UV" tool install -q "$CHECKOUT"

# The drift the demo captures: a changed file, and a new file in a watched folder.
printf 'alias gs="git status"\n' >> ~/.bashrc
printf '*.log diff\n' > ~/.config/git/attributes
