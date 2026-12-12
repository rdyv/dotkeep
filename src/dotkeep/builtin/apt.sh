# summary: Manually installed apt packages, on Debian and Ubuntu
# requires: apt-mark apt-get

list() {
    apt-mark showmanual
}

install() {
    sudo apt-get install -y "$@"
}
