# summary: New files in watched folders, not only the tracked ones
# setting: paths  globs to watch, such as ["~/.config/nvim", "~/.ssh/config"]

capture() {
    step "Adding new files in watched paths"
    if [[ -z "${PLUGIN_PATHS-}" ]]; then
        note "No paths set. Add them under [plugins.watch] in the dotkeep config."
        return
    fi
    local paths=() path
    while IFS= read -r path; do paths+=("$path"); done <<< "$PLUGIN_PATHS"
    watch "${paths[@]}"
}
