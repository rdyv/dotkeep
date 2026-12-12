# summary: Tools installed with uv tool install
# requires: uv

list() {
    uv tool list 2>/dev/null | awk '!/^-/ {print $1}'
}

install() {
    local tool
    for tool in "$@"; do
        uv tool install "$tool"
    done
}
