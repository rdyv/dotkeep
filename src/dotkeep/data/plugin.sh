# summary: {summary}
# requires:
# Guide: https://github.com/rdyv/dotkeep/blob/main/docs/plugins.md
#
# A plugin defines list() and install(), as here. For what a list cannot hold, define capture()
# and restore() instead.
#
# Variables: SRC is the chezmoi source, LISTS this machine's list folder inside it, HOST the
# machine name and OS darwin or linux. Each key in [plugins.{name}] of the config arrives as
# PLUGIN_<KEY>.
# Helpers: step "title", show <count> <what>, note "warning". They print to stderr, so they
# never end up in the list.

# Print what is installed, one item per line. dotkeep sorts it and saves it as {name}.txt.
list() {
    :
}

# Optional. dotkeep restore calls it with each saved item that list() does not print, then
# checks that list() prints them now.
install() {
    :
}
