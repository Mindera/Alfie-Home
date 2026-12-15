#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_REPO="https://github.com/mattpocock/skills.git"
SKILLS_TAG="v1.3.2"
SKILL_GROUPS="engineering productivity"
SKILLS_DIR="$HOME_DIR/.agents/skills"
SKILLS_MANIFEST="$SKILLS_DIR/.mattpocock-skills"

install_deps=false
update_skills=false
failures=0
warnings=0

usage() {
  cat <<EOF
Usage: ./bootstrap.sh [--deps] [--update-skills]

Checks access to every repo listed in AGENTS.md that is missing and stops if
any is unreachable. Then clones the missing repos, downloads the mattpocock
skills at $SKILLS_TAG from GitHub into .agents/skills, then prints a readiness
report covering the repos, the agent wiring and your tools and GitHub access.
A repo or Home file that already exists is left alone. ONBOARDING.md walks a
new team member through everything around this script.

  --deps            also run yarn install (Alfie-BFF), pnpm install (Alfie-Web)
                    and brew bundle (Alfie-iOS)
  --update-skills   replace the copied mattpocock skills with SKILLS_TAG
EOF
}

for arg in "$@"; do
  case "$arg" in
    --deps) install_deps=true ;;
    --update-skills) update_skills=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

pointers() {
  sed -nE 's/^- .+: `\.\/([^`]+)`\. Clone from `([^`]+)` if missing\.$/\1 \2/p' "$HOME_DIR/AGENTS.md"
}

map_paths() {
  sed -nE 's/^- \[[^]]+\]\(\.\/([^)]+)\).*$/\1/p' "$HOME_DIR/GLOSSARY-MAP.md"
}

require() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required tool: $1" >&2; exit 1; }
}

pass() { echo "  PASS  $1"; }
fail() { echo "  FAIL  $1"; failures=$((failures + 1)); }
warn() { echo "  WARN  $1"; warnings=$((warnings + 1)); }

can_reach() {
  git ls-remote --exit-code "$1" HEAD >/dev/null 2>&1
}

check_access() {
  echo "Access"
  local denied=0 checked=0
  while read -r path remote; do
    [ ! -e "$HOME_DIR/$path" ] || continue
    checked=$((checked + 1))
    if can_reach "$remote"; then
      pass "$remote"
    else
      echo "  FAIL  $remote"
      denied=$((denied + 1))
    fi
  done < <(pointers)

  if [ ! -f "$SKILLS_MANIFEST" ] || [ "$update_skills" = true ]; then
    checked=$((checked + 1))
    if can_reach "$SKILLS_REPO"; then
      pass "$SKILLS_REPO"
    else
      echo "  FAIL  $SKILLS_REPO"
      denied=$((denied + 1))
    fi
  fi

  [ "$checked" -gt 0 ] || echo "  nothing to fetch"
  if [ "$denied" -gt 0 ]; then
    echo "NO ACCESS to $denied repo(s). Nothing was cloned."
    echo "Check your GitHub SSH key (ssh -T git@github.com) and ask a Mindera org admin for access, then re-run."
    exit 1
  fi
}

clone_missing() {
  echo "Repos"
  while read -r path remote; do
    if [ -e "$HOME_DIR/$path" ]; then
      echo "  exists   $path"
    else
      echo "  cloning  $path"
      git clone --quiet "$remote" "$HOME_DIR/$path"
    fi
  done < <(pointers)
}

download_skills() {
  echo "Skills"
  if [ -f "$SKILLS_MANIFEST" ] && [ "$update_skills" = false ]; then
    echo "  exists   mattpocock skills $(head -n 1 "$SKILLS_MANIFEST")"
    return
  fi

  local checkout
  checkout="$(mktemp -d)"
  git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$SKILLS_TAG" "$SKILLS_REPO" "$checkout/skills"

  if [ -f "$SKILLS_MANIFEST" ]; then
    tail -n +2 "$SKILLS_MANIFEST" | while read -r name; do
      rm -rf "${SKILLS_DIR:?}/$name"
    done
  fi

  mkdir -p "$SKILLS_DIR"
  echo "$SKILLS_TAG" > "$SKILLS_MANIFEST"
  for group in $SKILL_GROUPS; do
    for skill in "$checkout/skills/skills/$group"/*/; do
      local name
      name="$(basename "$skill")"
      if [ -e "$SKILLS_DIR/$name" ]; then
        echo "  kept     $name (already in .agents/skills)"
        continue
      fi
      cp -R "$skill" "$SKILLS_DIR/$name"
      echo "$name" >> "$SKILLS_MANIFEST"
    done
  done
  cp "$checkout/skills/LICENSE" "$SKILLS_DIR/.mattpocock-license"
  rm -rf "$checkout"
  echo "  downloaded  $(($(wc -l < "$SKILLS_MANIFEST") - 1)) mattpocock skills at $SKILLS_TAG from $SKILLS_REPO"
}

run_installs() {
  echo "Dependencies"
  if [ -d "$HOME_DIR/Alfie-BFF" ]; then
    require yarn
    (cd "$HOME_DIR/Alfie-BFF" && yarn install --frozen-lockfile)
  fi
  if [ -d "$HOME_DIR/Alfie-Web" ]; then
    require pnpm
    (cd "$HOME_DIR/Alfie-Web" && pnpm install --frozen-lockfile)
  fi
  if [ -d "$HOME_DIR/Alfie-iOS" ]; then
    require brew
    brew bundle --file "$HOME_DIR/Alfie-iOS/Brewfile"
  fi
}

# Every agent's tool-server file declares exactly the servers in .mcp.json, with
# the same URLs, and .claude/settings.json enables exactly those. Prints
# "PASS ..." / "FAIL ..." lines for report() to count.
compare_servers() {
  python3 - "$HOME_DIR" <<'PY'
import json, re, sys
home = sys.argv[1]

def load_json(path):
    with open(f"{home}/{path}") as f:
        return json.load(f)

def servers(path, key):
    return {name: cfg.get(key) for name, cfg in load_json(path).get("mcpServers", {}).items()}

def codex(path):
    found, name = {}, None
    with open(f"{home}/{path}") as f:
        for line in f:
            line = line.strip()
            section = re.fullmatch(r"\[mcp_servers\.([^\]]+)\]", line)
            if section:
                name = section.group(1).strip('"')
                found[name] = None
            elif line.startswith("["):
                name = None
            elif name:
                url = re.fullmatch(r'url\s*=\s*"([^"]*)"', line)
                if url:
                    found[name] = url.group(1)
    return found

def diff(want, got):
    problems = []
    for name in sorted(set(want) | set(got)):
        if name not in got:
            problems.append(f"missing {name}")
        elif name not in want:
            problems.append(f"extra {name} (not in .mcp.json)")
        elif got[name] != want[name]:
            problems.append(f"{name} points at {got[name]}, .mcp.json says {want[name]}")
    return problems

try:
    want = servers(".mcp.json", "url")
except Exception as e:
    print(f"FAIL .mcp.json unreadable: {e}")
    sys.exit()
if not want:
    print("FAIL .mcp.json declares no tool servers")
    sys.exit()

checks = [
    (".cursor/mcp.json", lambda: servers(".cursor/mcp.json", "url")),
    (".codex/config.toml", lambda: codex(".codex/config.toml")),
    (".gemini/settings.json", lambda: servers(".gemini/settings.json", "httpUrl")),
]
names = " ".join(sorted(want))
print(f"PASS .mcp.json declares {names}")
for path, read in checks:
    try:
        problems = diff(want, read())
    except Exception as e:
        problems = [f"unreadable: {e}"]
    print(f"FAIL {path}: " + "; ".join(problems) if problems else f"PASS {path} matches .mcp.json")

try:
    enabled = load_json(".claude/settings.json").get("enabledMcpjsonServers", [])
    problems = diff({n: True for n in want}, {n: True for n in enabled})
    print(f"FAIL .claude/settings.json enabledMcpjsonServers: " + "; ".join(problems) if problems
          else "PASS .claude/settings.json enables exactly those servers")
except Exception as e:
    print(f"FAIL .claude/settings.json unreadable: {e}")

try:
    context = load_json(".gemini/settings.json").get("context", {}).get("fileName", [])
    print("PASS .gemini/settings.json reads AGENTS.md" if "AGENTS.md" in context
          else "FAIL .gemini/settings.json: context.fileName must include AGENTS.md")
except Exception:
    pass
PY
}

check_servers() {
  if ! command -v python3 >/dev/null 2>&1; then
    fail "python3 is needed to compare the tool-server files (it comes with the Xcode command-line tools)"
    return
  fi
  # The macOS python3 stub exits without output until the command-line tools
  # are installed, so no result at all is a failure too.
  local status line seen=0
  while IFS= read -r line; do
    seen=1
    status="${line%% *}"
    if [ "$status" = PASS ]; then pass "${line#PASS }"; else fail "${line#FAIL }"; fi
  done < <(compare_servers 2>/dev/null)
  [ "$seen" = 1 ] || fail "python3 did not run, so the tool-server files were not compared (install the Xcode command-line tools: xcode-select --install)"
}

# Claude Code reads CLAUDE.md, and skips AGENTS.md wherever a CLAUDE.md sits at
# or above it, so every AGENTS.md needs a CLAUDE.md link beside it.
check_claude_link() {
  local dir="$1" label="$2"
  [ -f "$dir/AGENTS.md" ] || return 0
  if [ -L "$dir/CLAUDE.md" ] && [ "$(readlink "$dir/CLAUDE.md")" = "AGENTS.md" ]; then
    pass "$label CLAUDE.md links to AGENTS.md (Claude Code)"
  else
    fail "$label has AGENTS.md but no CLAUDE.md link: (cd $label && ln -sf AGENTS.md CLAUDE.md)"
  fi
}

# owner/name from git@github.com:owner/name.git or https://github.com/owner/name.git
slug() {
  echo "$1" | sed -E 's#^(git@github\.com:|https://github\.com/)##; s#\.git$##'
}

check_tools() {
  echo "Tools and GitHub access"
  if ! command -v gh >/dev/null 2>&1; then
    fail "gh is not installed (brew install gh); the agent files issues and PRs with it"
  elif ! gh api user --jq .login >/dev/null 2>&1; then
    fail "gh is not signed in: gh auth login"
  else
    local login
    login="$(gh api user --jq .login)"
    pass "gh signed in as $login"
    while read -r path remote; do
      local repo push
      repo="$(slug "$remote")"
      if ! push="$(gh api "repos/$repo" --jq .permissions.push 2>/dev/null </dev/null)"; then
        fail "gh account $login cannot see $repo: ask for access, or sign gh in with your account in the Mindera org (ONBOARDING.md, Set Up)"
      elif [ "$push" = true ]; then
        pass "gh account $login can push to $repo"
      else
        warn "gh account $login can read $repo but not push: ask for write access before opening PRs"
      fi
    done < <(pointers)
  fi

  local agents=""
  for cli in claude codex copilot gemini; do
    command -v "$cli" >/dev/null 2>&1 && agents="$agents $cli"
  done
  [ -d /Applications/Cursor.app ] && agents="$agents cursor"
  if [ -n "$agents" ]; then
    pass "coding agent(s) installed:$agents"
  else
    warn "no coding agent found (claude, codex, copilot, gemini or Cursor): onboard.sh installs one"
  fi
}

report() {
  echo "Readiness"
  local count=0
  while read -r path remote; do
    count=$((count + 1))
    local actual
    actual="$(git -C "$HOME_DIR/$path" remote get-url origin 2>/dev/null || true)"
    if [ "$actual" = "$remote" ]; then
      pass "$path is a clone of $remote"
    else
      fail "$path: expected origin $remote, found '${actual:-nothing}'"
    fi
    if [ -f "$HOME_DIR/$path/AGENTS.md" ] || [ -f "$HOME_DIR/$path/README.md" ]; then
      pass "$path has an AGENTS.md or README.md to read first"
    else
      fail "$path has neither AGENTS.md nor README.md"
    fi
  done < <(pointers)
  [ "$count" -gt 0 ] || fail "AGENTS.md lists no repos"

  while read -r path; do
    if [ -f "$HOME_DIR/$path" ]; then
      pass "glossary $path"
    else
      fail "glossary $path is in GLOSSARY-MAP.md but missing"
    fi
  done < <(map_paths)

  for f in ONBOARDING.md .claude/settings.json; do
    if [ -f "$HOME_DIR/$f" ]; then
      pass "$f"
    else
      fail "$f is missing"
    fi
  done

  if [ "$(readlink "$HOME_DIR/.claude/skills")" = "../.agents/skills" ]; then
    pass ".claude/skills links to .agents/skills (Claude Code)"
  else
    fail ".claude/skills must be a symlink to ../.agents/skills: ln -s ../.agents/skills .claude/skills"
  fi

  check_claude_link "$HOME_DIR" "Alfie-Home"
  while read -r path _; do
    [ -d "$HOME_DIR/$path" ] && check_claude_link "$HOME_DIR/$path" "$path"
  done < <(pointers)

  check_servers

  if [ -f "$HOME_DIR/docs/agents/domain.md" ]; then
    pass "docs/agents/domain.md"
  else
    fail "docs/agents/domain.md is missing"
  fi

  local missing_skills=0
  if [ -f "$SKILLS_MANIFEST" ]; then
    while read -r name; do
      [ -f "$SKILLS_DIR/$name/SKILL.md" ] || missing_skills=$((missing_skills + 1))
    done < <(tail -n +2 "$SKILLS_MANIFEST")
    if [ "$missing_skills" -eq 0 ]; then
      pass "$(($(wc -l < "$SKILLS_MANIFEST") - 1)) mattpocock skills at $(head -n 1 "$SKILLS_MANIFEST")"
    else
      fail "$missing_skills mattpocock skills listed in the manifest are missing"
    fi
  else
    fail "mattpocock skills are not copied"
  fi
}

next_steps() {
  echo "Not done by this script"
  [ "$install_deps" = true ] || echo "  - dependency installs: ./bootstrap.sh --deps"
  echo "  - sign in to Figma and Atlassian from your coding agent (ONBOARDING.md)"
  echo "  - secrets and local config: see each repo's setup docs (e.g. git secret reveal in Alfie-iOS)"
  echo "Start working: open your coding agent in $HOME_DIR and ask it to \"walk me through ONBOARDING.md\""
}

require git
check_access
clone_missing
download_skills
[ "$install_deps" = false ] || run_installs
report
check_tools
next_steps

if [ "$failures" -gt 0 ]; then
  echo "NOT READY: $failures check(s) failed, $warnings warning(s)"
  exit 1
fi
if [ "$warnings" -gt 0 ]; then
  echo "READY with $warnings warning(s)"
else
  echo "READY"
fi
