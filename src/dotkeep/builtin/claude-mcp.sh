# summary: Claude Code MCP servers from ~/.claude.json, encrypted
# requires: claude jq gpg
# Claude keeps user MCP servers in ~/.claude.json, next to session state that must not be
# copied, so only that key is saved. It holds tokens, so it is stored encrypted, and rewritten
# only when it changed: gpg output differs on every run, which would make each sync a commit.

capture() {
    [[ -f "$HOME/.claude.json" ]] || return 0
    step "Saving Claude MCP servers from ~/.claude.json"
    local saved="$SRC/$LISTS/claude-mcp.json.asc" now
    now="$(jq -S '.mcpServers // {}' "$HOME/.claude.json")"
    if $SKIP_ENCRYPTED; then
        note "GPG key locked, skipped"
    elif [[ "$now" != "$(chezmoi decrypt "$saved" 2>/dev/null)" ]]; then
        printf '%s\n' "$now" | chezmoi encrypt > "$saved"
    fi
    show "$(jq length <<< "$now")" "$LISTS/claude-mcp.json.asc" encrypted
}

# Servers already in ~/.claude.json win, so a restore never overwrites a newer token.
restore() {
    local saved="$SRC/$LISTS/claude-mcp.json.asc" config="$HOME/.claude.json" servers before merged
    [[ -f "$saved" ]] || return 0
    step "Adding missing Claude MCP servers to ~/.claude.json"
    servers="$(chezmoi decrypt "$saved")"
    [[ -f "$config" ]] || printf '{}\n' > "$config"
    before="$(jq '.mcpServers // {} | length' "$config")"
    merged="$(jq --argjson saved "$servers" '.mcpServers = $saved + (.mcpServers // {})' "$config")"
    printf '%s\n' "$merged" > "$config"
    show "$(( $(jq '.mcpServers | length' "$config") - before ))" "MCP servers added"
}
