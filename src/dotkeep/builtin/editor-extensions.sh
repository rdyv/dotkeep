# summary: Extensions of VS Code style editors
# any: code cursor
# setting: editors  editor commands to ask, default ["code", "cursor"]
# lists: *-extensions.txt

capture() {
    local editor
    for editor in ${PLUGIN_EDITORS:-code cursor}; do
        command -v "$editor" >/dev/null 2>&1 || continue
        step "Refreshing $editor extensions"
        "$editor" --list-extensions 2>/dev/null > "$SRC/$LISTS/$editor-extensions.txt"
        entries "$LISTS/$editor-extensions.txt"
    done
}

restore() {
    local editor list ext missing
    for editor in ${PLUGIN_EDITORS:-code cursor}; do
        list="$SRC/$LISTS/$editor-extensions.txt"
        command -v "$editor" >/dev/null 2>&1 && [[ -f "$list" ]] || continue
        step "Installing $editor extensions"
        missing=0
        while IFS= read -r ext; do
            "$editor" --install-extension "$ext" >/dev/null 2>&1 && missing=$((missing + 1))
        done < <(comm -13 <("$editor" --list-extensions 2>/dev/null | sort) <(sort "$list"))
        show "$missing" "$editor extensions installed"
    done
}
