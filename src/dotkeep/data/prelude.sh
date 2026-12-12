# Helpers for dotkeep plugins. Each helper prints one line to stderr that starts with \036, which
# dotkeep renders. Stderr keeps them out of what list() prints.
set -euo pipefail

step() { printf '\036step\t%s\n' "$1" >&2; }
show() { printf '\036show\t%s\t%s\t%s\n' "$1" "$2" "${3-}" >&2; }
note() { printf '\036note\t%s\n' "$1" >&2; }

entries() {
    if [[ -f "$SRC/$1" ]]; then
        show "$(grep -cvE '^[[:space:]]*(#|$)' "$SRC/$1" || true)" "$1"
    fi
}

# Adds every path matching each glob, so new files in a watched folder are tracked too. The
# warnings chezmoi prints for paths in .chezmoiignore are expected and hidden.
watch() {
    local pattern path count paths
    for pattern in "$@"; do
        paths=()
        while IFS= read -r path; do paths+=("$path"); done < <(compgen -G "$pattern" || true)
        count=0
        if (( ${#paths[@]} )); then
            chezmoi add "${paths[@]}" 2> >(grep -v '^chezmoi: warning: ignoring' >&2)
            count=$(chezmoi managed --include files "${paths[@]}" | wc -l | tr -d ' ')
        fi
        show "$count" "~${pattern#"$HOME"}"
    done
}
