#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BOOTSTRAP="$HOME_DIR/bootstrap.sh"

setting() {
  sed -nE "s/^$1=\"(.+)\"$/\1/p" "$BOOTSTRAP"
}

newest() {
  sort -V | tail -n 1
}

repo="$(setting SKILLS_REPO)"
current="$(setting SKILLS_TAG)"
latest="$(git ls-remote --tags --refs "$repo" \
  | sed -nE 's|.*refs/tags/(v[0-9]+\.[0-9]+\.[0-9]+)$|\1|p' \
  | newest)"

if [ -z "$repo" ] || [ -z "$current" ] || [ -z "$latest" ]; then
  echo "Could not read the skills repo, the current tag or the latest tag" >&2
  exit 1
fi

if [ "$(printf '%s\n%s\n' "$current" "$latest" | newest)" = "$current" ]; then
  echo "Skills are current at $current"
  exit 0
fi

updated="$(sed -E "s/^SKILLS_TAG=\".+\"$/SKILLS_TAG=\"$latest\"/" "$BOOTSTRAP")"
printf '%s\n' "$updated" > "$BOOTSTRAP"
"$BOOTSTRAP" --skills-only
echo "Skills updated from $current to $latest"
