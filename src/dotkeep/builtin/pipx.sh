# summary: Tools installed with pipx
# requires: pipx

list() {
    pipx list --short 2>/dev/null | awk '{print $1}'
}

install() {
    pipx install "$@"
}
