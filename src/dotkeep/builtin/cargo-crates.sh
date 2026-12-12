# summary: Crates installed with cargo install
# requires: cargo

list() {
    cargo install --list 2>/dev/null | awk '/^[^ ]/ {print $1}'
}

install() {
    cargo install "$@"
}
