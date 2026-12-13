# summary: Remotes and branches of your git checkouts
# requires: git python3
# setting: root  folder that holds your checkouts, default ~/Developer
# lists: git-repos.toml
# Checkouts are not backed up: they are large and each has an origin. What is worth keeping is
# the map, so a new machine knows what lived where, on which branch.

capture() {
    local root="${PLUGIN_ROOT:-$HOME/Developer}"
    [[ -d "$root" ]] || return 0
    step "Dumping git remotes and branches of ~${root#"$HOME"} repositories"
    REPOS_ROOT="$root" REPOS_OUT="$SRC/$LISTS/git-repos.toml" python3 - <<'PY'
import json, os, subprocess

HOME = os.path.expanduser("~")
ROOT = os.environ["REPOS_ROOT"]

def git(path, *args):
    try:
        out = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""

def find_repos(root):
    repos = []
    skip = {"node_modules", ".direnv", ".venv", "vendor", ".claude"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        if ".git" in dirnames or ".git" in filenames:
            repos.append(dirpath)
            dirnames[:] = []  # a repo's own subdirectories are not separate repos
    return sorted(repos)

lines = [
    "# Repositories under %s, written by dotkeep sync." % ("~" + ROOT[len(HOME):]),
    "# The checkouts are not backed up. dotkeep restore clones the missing ones.",
    "",
]
for path in find_repos(ROOT):
    remotes = {}
    for line in git(path, "config", "--get-regexp", r"^remote\..*\.url").splitlines():
        key, _, url = line.partition(" ")
        remotes[key.split(".")[1]] = url
    if not remotes:
        continue  # nothing to restore it from
    head = git(path, "symbolic-ref", "--short", "HEAD") or git(path, "rev-parse", "--short", "HEAD")
    branches = sorted(b.strip() for b in git(path, "branch", "--format=%(refname:short)").splitlines() if b.strip())
    lines += ["[[repo]]", "path = %s" % json.dumps("~" + path[len(HOME):])]
    for name in sorted(remotes):
        lines.append("%s = %s" % (name if name.isidentifier() else json.dumps(name), json.dumps(remotes[name])))
    lines.append("branch = %s" % json.dumps(head))
    if len(branches) > 1:
        lines.append("branches = [%s]" % ", ".join(json.dumps(b) for b in branches))
    lines.append("")

with open(os.environ["REPOS_OUT"], "w") as f:
    f.write("\n".join(lines).rstrip() + "\n")
PY
    show "$(grep -c '^\[\[repo\]\]' "$SRC/$LISTS/git-repos.toml")" "$LISTS/git-repos.toml"
}

restore() {
    local list="$SRC/$LISTS/git-repos.toml"
    [[ -f "$list" ]] || return 0
    step "Cloning missing repositories"
    REPOS_LIST="$list" python3 - <<'PY'
import json, os, subprocess

repos, repo = [], None
with open(os.environ["REPOS_LIST"]) as f:
    for line in f:
        line = line.strip()
        if line == "[[repo]]":
            repo = {}
            repos.append(repo)
        elif repo is not None and " = " in line and not line.startswith("#"):
            key, _, value = line.partition(" = ")
            repo[key.strip('"')] = json.loads(value)

cloned = 0
for repo in repos:
    path = os.path.expanduser(repo.pop("path"))
    branch = repo.pop("branch", "")
    repo.pop("branches", None)
    if os.path.exists(path) or not repo:
        continue
    name = "origin" if "origin" in repo else sorted(repo)[0]
    command = ["git", "clone", "-q", "--origin", name, repo.pop(name), path]
    if subprocess.run(command).returncode != 0:
        continue
    for other, url in repo.items():
        subprocess.run(["git", "-C", path, "remote", "add", other, url])
    if branch:
        subprocess.run(["git", "-C", path, "checkout", "-q", branch], stderr=subprocess.DEVNULL)
    cloned += 1
print("\x1eshow\t%d\trepositories cloned\t" % cloned)
PY
}
