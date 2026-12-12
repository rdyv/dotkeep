# summary: Memories, rules, skills and commands of AI coding agents, and Claude MCP servers
# any: claude codex gemini cursor cursor-agent copilot opencode amp windsurf kiro-cli code
# Agents keep what they learn in plain files under $HOME. Only text files under 1 MB are added,
# so a skill that ships an image or a cloned repo does not make the pre-commit hook block sync.

# Each line is an agent, its folder in $HOME, and the globs it keeps there.
AGENTS=(
    "Claude Code|.claude|CLAUDE.md projects/*/memory skills agents commands output-styles"
    "Codex|.codex|AGENTS.md AGENTS.override.md rules prompts skills"
    "Shared skills|.agents|skills"
    "Gemini CLI|.gemini|GEMINI.md commands skills"
    "Cursor|.cursor|commands skills"
    "GitHub Copilot|.copilot|agents skills"
    "opencode|.config/opencode|AGENTS.md agent* command* skill*"
    "Amp|.config|amp/AGENTS.md AGENTS.md"
    "Windsurf|.codeium/windsurf/memories|global_rules.md"
    "Kiro|.kiro|steering"
    "Cline|Documents/Cline|Rules Workflows"
    "Roo Code|.roo|rules rules-*"
)

# The same checks the pre-commit hook makes.
text() {
    case "${1##*/}" in
        .DS_Store | *.log | .env | .env.* | *.env) return 1 ;;
    esac
    (( $(wc -c < "$1") <= 1048576 )) && grep -Iq . "$1"
}

capture() {
    step "Adding agent memories, rules and skills"
    local agent name base patterns pattern root file files count found=false
    for agent in "${AGENTS[@]}"; do
        IFS='|' read -r name base patterns <<< "$agent"
        read -ra patterns <<< "$patterns"
        files=()
        for pattern in "${patterns[@]}"; do
            while IFS= read -r root; do
                while IFS= read -r file; do
                    if text "$file"; then files+=("$file"); fi
                done < <(find "$root" \( -name .git -o -name node_modules -o -name __pycache__ \) \
                    -prune -o -type f -print)
            done < <(compgen -G "$HOME/$base/$pattern" || true)
        done
        (( ${#files[@]} )) || continue
        chezmoi add "${files[@]}" 2> >(grep -v '^chezmoi: warning: ignoring' >&2)
        count=$(chezmoi managed --include files "${files[@]}" | wc -l | tr -d ' ')
        show "$count" "$name files"
        found=true
    done
    $found || note "No agent files found"
    capture_mcp
}

# Claude keeps user MCP servers in ~/.claude.json, next to session state that must not be
# copied, so only that key is saved. It holds tokens, so it is stored encrypted, and rewritten
# only when it changed: gpg output differs on every run, which would make each sync a commit.
capture_mcp() {
    [[ -f "$HOME/.claude.json" ]] || return 0
    step "Saving Claude MCP servers from ~/.claude.json"
    if ! command -v jq > /dev/null || ! command -v gpg > /dev/null; then
        note "Skipped, needs jq and gpg"
        return 0
    fi
    local saved="$SRC/$LISTS/claude-mcp.json.asc" now
    now="$(jq -S '.mcpServers // {}' "$HOME/.claude.json")"
    if $SKIP_ENCRYPTED; then
        note "GPG key locked, skipped"
    elif [[ "$now" != "$(chezmoi decrypt "$saved" 2>/dev/null)" ]]; then
        printf '%s\n' "$now" | chezmoi encrypt > "$saved"
    fi
    show "$(jq length <<< "$now")" "$LISTS/claude-mcp.json.asc" encrypted
}

# The files come back with chezmoi apply. Servers already in ~/.claude.json win, so a restore
# never overwrites a newer token.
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
