# summary: Manually installed apt packages, on Debian and Ubuntu
# requires: apt-mark

capture() {
    step "Recording apt packages"
    apt-mark showmanual | sort > "$SRC/$LISTS/apt-packages.txt"
    entries "$LISTS/apt-packages.txt"
}

restore() {
    local list="$SRC/$LISTS/apt-packages.txt" packages=()
    [[ -f "$list" ]] || return 0
    step "Installing apt packages"
    mapfile -t packages < <(comm -13 <(apt-mark showmanual | sort) <(sort "$list"))
    if (( ${#packages[@]} )); then
        sudo apt-get install -y "${packages[@]}"
    fi
    show "${#packages[@]}" "apt packages installed"
}
