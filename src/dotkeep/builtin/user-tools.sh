# summary: uv, pipx, cargo and go tools
# any: uv pipx cargo go

uv_tools() { uv tool list 2>/dev/null | awk '!/^-/ {print $1}' | sort; }
pipx_tools() { pipx list --short 2>/dev/null | awk '{print $1}' | sort; }
cargo_crates() { cargo install --list 2>/dev/null | awk '/^[^ ]/ {print $1}' | sort; }

# go keeps no install list, but every binary embeds the package path it was built from.
go_tools() {
    local bin
    for bin in "$(go env GOPATH)"/bin/*; do
        [[ -x "$bin" ]] || continue
        go version -m "$bin" 2>/dev/null | awk -v b="${bin##*/}" '$1 == "path" {print b, $2; exit}'
    done | sort
}

capture() {
    step "Recording uv, pipx, cargo and go tools"
    local tool
    for tool in uv pipx cargo go; do
        command -v "$tool" >/dev/null 2>&1 || continue
        case "$tool" in
            uv) uv_tools > "$SRC/$LISTS/uv-tools.txt"; entries "$LISTS/uv-tools.txt" ;;
            pipx) pipx_tools > "$SRC/$LISTS/pipx.txt"; entries "$LISTS/pipx.txt" ;;
            cargo) cargo_crates > "$SRC/$LISTS/cargo-crates.txt"; entries "$LISTS/cargo-crates.txt" ;;
            go) go_tools > "$SRC/$LISTS/go-tools.txt"; entries "$LISTS/go-tools.txt" ;;
        esac
    done
}

# Installs each name in a list that the current list lacks.
install_missing() {
    local list="$SRC/$LISTS/$1" current="$2" name count=0
    shift 2
    [[ -f "$list" ]] || return 0
    while IFS= read -r name; do
        "$@" "$name" && count=$((count + 1))
    done < <(comm -13 <("$current") <(sort "$list"))
    show "$count" "installed from $1"
}

restore() {
    step "Installing uv, pipx, cargo and go tools"
    if command -v uv >/dev/null 2>&1; then install_missing uv-tools.txt uv_tools uv tool install; fi
    if command -v pipx >/dev/null 2>&1; then install_missing pipx.txt pipx_tools pipx install; fi
    if command -v cargo >/dev/null 2>&1; then
        install_missing cargo-crates.txt cargo_crates cargo install
    fi
    local list="$SRC/$LISTS/go-tools.txt" bin path count=0
    if command -v go >/dev/null 2>&1 && [[ -f "$list" ]]; then
        while read -r bin path; do
            [[ -x "$(go env GOPATH)/bin/$bin" ]] && continue
            go install "$path@latest" && count=$((count + 1))
        done < "$list"
        show "$count" "installed from go-tools.txt"
    fi
}
