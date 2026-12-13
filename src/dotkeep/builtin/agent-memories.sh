# summary: Memories, rules, skills and commands of AI coding agents, and Claude MCP servers
# any: claude codex gemini cursor cursor-agent copilot opencode amp windsurf kiro-cli code
# lists: claude-mcp.json.asc skills.json
# setting: installed_skills  also back up skills the skills CLI installed, default false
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

# Every file under a folder, or the file itself, without git checkouts, dependency folders and
# .system, where Codex keeps the skills it ships and rewrites on update.
files_in() {
    find "$1" \( -name .git -o -name node_modules -o -name __pycache__ -o -name .system \) -prune \
        -o -type f -print
}

# chezmoi add fails on a file inside an ignored folder, so ignored paths are left out first. A
# pattern also covers everything under the path it matches, and ! patterns win, as in chezmoi.
IGNORE=()
ignored() {
    local pattern hit=false
    # bash 3.2, the one macOS ships, treats an empty array as unset under set -u.
    for pattern in ${IGNORE[@]+"${IGNORE[@]}"}; do
        # shellcheck disable=SC2053
        if [[ "$pattern" == '!'* ]]; then
            [[ "$1" == ${pattern#!} || "$1" == ${pattern#!}/* ]] && return 1
        elif [[ "$1" == $pattern || "$1" == $pattern/* ]]; then
            hit=true
        fi
    done
    $hit
}

# The skills CLI records each skill it installs, and its source, in a lock file. Unless
# installed_skills is true, sync leaves those skills out and saves their sources instead, and
# restore installs them again.
INSTALLED=""
installed() {
    local rest="${1#*/skills/}"
    [[ -n "$INSTALLED" && "$rest" != "$1" ]] && grep -qxF "${rest%%/*}" <<< "$INSTALLED"
}

save_skill_sources() {
    local lock="${XDG_STATE_HOME:+$XDG_STATE_HOME/skills}"
    lock="${lock:-$HOME/.agents}/.skill-lock.json"
    [[ -f "$lock" ]] || return 0
    step "Saving the sources of skills the skills CLI installed"
    if ! command -v jq > /dev/null; then
        note "Skipped, needs jq. The installed skills are backed up as files."
        return 0
    fi
    INSTALLED="$(jq -r '.skills // {} | keys[]' "$lock")"
    jq -S '{skills: (.skills // {} | map_values({source, sourceUrl, skillPath}))}' "$lock" \
        > "$SRC/$LISTS/skills.json"
    show "$(jq '.skills | length' "$SRC/$LISTS/skills.json")" "$LISTS/skills.json"
}

capture() {
    [[ "${PLUGIN_INSTALLED_SKILLS:-false}" == true ]] || save_skill_sources
    step "Adding agent memories, rules and skills"
    local agent name base patterns pattern root file roots files managed count found=false
    if [[ -f "$SRC/.chezmoiignore" ]]; then
        while IFS= read -r pattern; do
            IGNORE+=("$pattern")
        done < <(chezmoi execute-template < "$SRC/.chezmoiignore" \
            | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^\(#\|$\)' || true)
    fi
    managed="$(chezmoi managed --include files --path-style absolute)"
    for agent in "${AGENTS[@]}"; do
        IFS='|' read -r name base patterns <<< "$agent"
        read -ra patterns <<< "$patterns"
        roots=()
        files=()
        for pattern in "${patterns[@]}"; do
            while IFS= read -r root; do
                roots+=("$root")
                while IFS= read -r file; do
                    grep -qxF "$file" <<< "$managed" && continue
                    ignored "${file#"$HOME"/}" || installed "$file" || ! text "$file" && continue
                    files+=("$file")
                done < <(files_in "$root")
            done < <(compgen -G "$HOME/$base/$pattern" || true)
        done
        (( ${#roots[@]} )) || continue
        if (( ${#files[@]} )); then
            chezmoi add "${files[@]}" 2> >(grep -v '^chezmoi: warning: ignoring' >&2)
        fi
        count=$(chezmoi managed --include files "${roots[@]}" | wc -l | tr -d ' ')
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

# The files come back with chezmoi apply.
restore() {
    restore_skills
    restore_mcp
}

# Installs the saved skills that are missing, one skills add per source.
restore_skills() {
    local saved="$SRC/$LISTS/skills.json" source name skills count=0
    [[ -f "$saved" ]] || return 0
    step "Installing skills with the skills CLI"
    if ! command -v npx > /dev/null || ! command -v jq > /dev/null; then
        note "Skipped, needs npx and jq"
        return 0
    fi
    while IFS= read -r source; do
        skills=()
        while IFS= read -r name; do
            [[ -d "$HOME/.agents/skills/$name" ]] || skills+=(--skill "$name")
        done < <(jq -r --arg source "$source" \
            '.skills | to_entries[] | select(.value.sourceUrl == $source) | .key' "$saved")
        (( ${#skills[@]} )) || continue
        if npx -y skills add "$source" -g -y "${skills[@]}"; then
            count=$(( count + ${#skills[@]} / 2 ))
        else
            note "Could not install the skills from $source"
        fi
    done < <(jq -r '[.skills[].sourceUrl] | unique[]' "$saved")
    show "$count" "skills installed"
}

# Servers already in ~/.claude.json win, so a restore never overwrites a newer token.
restore_mcp() {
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
