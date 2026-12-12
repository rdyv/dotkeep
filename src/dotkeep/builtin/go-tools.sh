# summary: Tools installed with go install
# requires: go
# go keeps no install list, but every binary embeds the package path it was built from. Each
# item is the binary's name and that path.

list() {
    local bin
    for bin in "$(go env GOPATH)"/bin/*; do
        [[ -x "$bin" ]] || continue
        go version -m "$bin" 2>/dev/null | awk -v b="${bin##*/}" '$1 == "path" {print b, $2; exit}'
    done
}

install() {
    local item
    for item in "$@"; do
        go install "${item#* }@latest"
    done
}
