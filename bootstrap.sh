#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_REPO="https://github.com/mattpocock/skills.git"
SKILLS_TAG="v1.3.2"
SKILL_GROUPS="engineering productivity"
SKILLS_DIR="$HOME_DIR/.claude/skills"
SKILLS_MANIFEST="$SKILLS_DIR/.mattpocock-skills"

install_deps=false
update_skills=false
skills_only=false
failures=0

usage() {
  cat <<EOF
Usage: ./bootstrap.sh [--deps] [--update-skills] [--skills-only]

Checks access to every repo listed in CLAUDE.md that is missing and stops if
any is unreachable. Then clones the missing repos, downloads the mattpocock
skills at $SKILLS_TAG from GitHub into .claude/skills, then prints a readiness report.
A repo or Home file that already exists is left alone.

  --deps            also run yarn install (Alfie-BFF), pnpm install (Alfie-Web)
                    and brew bundle (Alfie-iOS)
  --update-skills   replace the copied mattpocock skills with SKILLS_TAG
  --skills-only     replace the skills and do nothing else
EOF
}

for arg in "$@"; do
  case "$arg" in
    --deps) install_deps=true ;;
    --update-skills) update_skills=true ;;
    --skills-only) skills_only=true; update_skills=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 2 ;;
  esac
done

pointers() {
  sed -nE 's/^- .+: `\.\/([^`]+)`\. Clone from `([^`]+)` if missing\.$/\1 \2/p' "$HOME_DIR/CLAUDE.md"
}

map_paths() {
  sed -nE 's/^- \[[^]]+\]\(\.\/([^)]+)\).*$/\1/p' "$HOME_DIR/GLOSSARY-MAP.md"
}

require() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required tool: $1" >&2; exit 1; }
}

pass() { echo "  PASS  $1"; }
fail() { echo "  FAIL  $1"; failures=$((failures + 1)); }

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
        echo "  kept     $name (already in .claude/skills)"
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
    if [ -f "$HOME_DIR/$path/CLAUDE.md" ] || [ -f "$HOME_DIR/$path/README.md" ]; then
      pass "$path has a CLAUDE.md or README.md to read first"
    else
      fail "$path has neither CLAUDE.md nor README.md"
    fi
  done < <(pointers)
  [ "$count" -gt 0 ] || fail "CLAUDE.md lists no repos"

  while read -r path; do
    if [ -f "$HOME_DIR/$path" ]; then
      pass "glossary $path"
    else
      fail "glossary $path is in GLOSSARY-MAP.md but missing"
    fi
  done < <(map_paths)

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
  echo "  - secrets and local config: see each repo's setup docs (e.g. git secret reveal in Alfie-iOS)"
  echo "Start working: cd \"$HOME_DIR\" && claude"
}

require git
if [ "$skills_only" = true ]; then
  download_skills
  exit 0
fi
check_access
clone_missing
download_skills
[ "$install_deps" = false ] || run_installs
report
next_steps

if [ "$failures" -gt 0 ]; then
  echo "NOT READY: $failures check(s) failed"
  exit 1
fi
echo "READY"
