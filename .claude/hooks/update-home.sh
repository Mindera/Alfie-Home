#!/usr/bin/env bash

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 0
[ "$(git branch --show-current 2>/dev/null)" = "main" ] || exit 0

skills_tag() {
  head -n 1 .claude/skills/.mattpocock-skills 2>/dev/null
}

tell_user() {
  printf '{"systemMessage": "%s"}\n' "$1"
}

tell_user_and_reload_skills() {
  printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "reloadSkills": true}}\n' "$1"
}

before="$(git rev-parse HEAD)"
skills_before="$(skills_tag)"

GIT_TERMINAL_PROMPT=0 git fetch --quiet origin main 2>/dev/null || exit 0
if ! git merge --ff-only --quiet origin/main >/dev/null 2>&1; then
  tell_user "Alfie-Home is behind GitHub and could not be updated. Run git pull in Alfie-Home to see why."
  exit 0
fi

after="$(git rev-parse HEAD)"
[ "$before" != "$after" ] || exit 0

message="Alfie-Home updated: pulled $(git rev-list --count "$before..$after") new commit(s)."
if [ "$(skills_tag)" != "$skills_before" ]; then
  message="$message Skills moved from $skills_before to $(skills_tag)."
fi
tell_user_and_reload_skills "$message"
