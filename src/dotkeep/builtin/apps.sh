# summary: Mac apps that Homebrew did not install, from the App Store, a cask or by hand
# requires: brew jq curl defaults
# lists: apps.txt
# setting: ignore  app names to leave out, such as ["Company VPN.app"] from your company's MDM
# Each line of apps.txt is kind|id|app. kind is cask, mas or manual, and id is the cask or the
# App Store id. Lines already in the file are kept as they are, so you can fix one by hand.

APPS=/Applications

# The app's name as installed, for each app that a Homebrew cask put in place.
casked() {
    HOMEBREW_NO_AUTO_UPDATE=1 brew info --cask --installed --json=v2 2>/dev/null \
        | jq -r '.casks[].artifacts[]? | .app? // empty
            | if length > 1 and (.[1] | type) == "object" then .[1].target else .[0] end
            | strings | split("/") | last'
}

# The line for an app seen for the first time. Apps that ship with macOS print nothing.
describe() {
    local app="$1" name="${1##*/}" bundle id token
    bundle="$(defaults read "$app/Contents/Info" CFBundleIdentifier 2>/dev/null || true)"
    if [[ -d "$app/Contents/_MASReceipt" ]]; then
        id="$(curl -fsS --max-time 10 "https://itunes.apple.com/lookup?bundleId=$bundle" \
            | jq -r '.results[0].trackId // empty' || true)"
        [[ -n "$id" ]] && echo "mas|$id|$name" || echo "manual||$name"
        return
    fi
    [[ "$bundle" == com.apple.* ]] && return
    # The cask named like the app, when it installs that app. Its own token, not an alias.
    token="$(tr '[:upper:] ' '[:lower:]-' <<< "${name%.app}")"
    token="$(HOMEBREW_NO_AUTO_UPDATE=1 brew info --cask --json=v2 "$token" 2>/dev/null \
        | jq -r --arg app "$name" '.casks[] | select([.artifacts[]? | .app? // empty | .[]
            | strings | split("/") | last] | index($app)) | .token' || true)"
    [[ -n "$token" ]] && echo "cask|$token|$name" || echo "manual||$name"
}

capture() {
    step "Listing apps that Homebrew did not install"
    local saved="$SRC/$LISTS/apps.txt" previous="" skip app name line found=()
    [[ -f "$saved" ]] && previous="$(< "$saved")"
    skip="$(casked)"$'\n'"${PLUGIN_IGNORE:-}"
    while IFS= read -r app; do
        name="${app##*/}"
        grep -qxF "$name" <<< "$skip" && continue
        line="$(awk -F'|' -v app="$name" '$3 == app { print; exit }' <<< "$previous")"
        [[ -n "$line" ]] || line="$(describe "$app")"
        [[ -n "$line" ]] && found+=("$line")
    done < <(find "$APPS" -maxdepth 1 -name '*.app' | sort)
    if (( ${#found[@]} )); then printf '%s\n' "${found[@]}" > "$saved"; fi
    entries "$LISTS/apps.txt"
}

# Installs each app that is missing. One failure does not stop the rest.
restore() {
    local saved="$SRC/$LISTS/apps.txt" kind id app count=0 by_hand=()
    [[ -f "$saved" ]] || return 0
    step "Installing apps"
    while IFS='|' read -r -u 3 kind id app; do
        [[ -n "$app" && ! -d "$APPS/$app" ]] || continue
        case "$kind" in
            cask)
                if brew install --cask "$id"; then count=$(( count + 1 ))
                else note "Could not install the cask $id"; fi
                ;;
            mas)
                command -v mas > /dev/null || brew install mas
                if mas install "$id"; then count=$(( count + 1 ))
                else note "Could not install $app. Sign in to the App Store first."; fi
                ;;
            *) by_hand+=("$app") ;;
        esac
    done 3< "$saved"
    show "$count" "apps installed"
    if (( ${#by_hand[@]} )); then note "Install by hand: ${by_hand[*]}"; fi
}
