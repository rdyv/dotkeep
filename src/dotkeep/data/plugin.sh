# summary: {summary}
# requires:
# Guide: https://github.com/rdyv/dotkeep/blob/main/docs/plugins.md

# dotkeep sync runs this. Write lists under $SRC/$LISTS.
capture() {
    step "Recording {name}"
}

# Optional. dotkeep restore runs this on a new machine to install what the lists record.
# restore() {
#     step "Installing {name}"
# }
