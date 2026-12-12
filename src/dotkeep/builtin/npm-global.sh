# summary: Global npm packages
# requires: npm

list() {
    npm ls -g --depth=0 --parseable 2>/dev/null \
        | tail -n +2 \
        | sed 's|.*/node_modules/||' \
        | grep -v '^npm$' || true
}

install() {
    npm install -g "$@"
}
