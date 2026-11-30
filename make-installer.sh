#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT="$HOME_DIR/dist/alfie-home-setup.sh"
DELIMITER="ALFIE_HOME_FILE_END"

home_files() {
  git -C "$HOME_DIR" ls-files --cached --others --exclude-standard \
    | grep -v '^\.claude/skills/' \
    | sort
}

emit_header() {
  cat <<'HEADER'
#!/usr/bin/env bash
set -euo pipefail

target=""
setup_args=()
for arg in "$@"; do
  case "$arg" in
    -h|--help)
      echo "Usage: bash alfie-home-setup.sh [target-dir] [--deps]"
      echo "Creates the Alfie Home Repo in target-dir (default: ./Alfie-Home),"
      echo "clones every Alfie repo into it and copies the agent skills."
      echo "  --deps   also install each repo's dependencies"
      exit 0
      ;;
    --*) setup_args+=("$arg") ;;
    *) target="$arg" ;;
  esac
done
target="${target:-$PWD/Alfie-Home}"

write_file() {
  local path="$target/$1"
  if [ -e "$path" ]; then
    cat > /dev/null
    echo "  exists   $1"
    return
  fi
  mkdir -p "$(dirname "$path")"
  cat > "$path"
  chmod "$2" "$path"
  echo "  wrote    $1"
}

command -v git >/dev/null 2>&1 || { echo "Missing required tool: git" >&2; exit 1; }

enclosing_repo="$(git -C "$(dirname "$target")" rev-parse --show-toplevel 2>/dev/null || true)"
if [ ! -d "$target/.git" ] && [ -n "$enclosing_repo" ]; then
  echo "$target would sit inside the git repository $enclosing_repo." >&2
  echo "Run this from a folder that is not a repository, or name the target:" >&2
  echo "  bash alfie-home-setup.sh ~/Workspace/Alfie-Home" >&2
  exit 1
fi

mkdir -p "$target"
target="$(cd "$target" && pwd)"
echo "Home Repo: $target"

HEADER
}

emit_file() {
  local mode=644
  [ ! -x "$HOME_DIR/$1" ] || mode=755
  if grep -qx "$DELIMITER" "$HOME_DIR/$1"; then
    echo "$1 contains a line equal to $DELIMITER" >&2
    exit 1
  fi
  printf "write_file '%s' %s <<'%s'\n" "$1" "$mode" "$DELIMITER"
  cat "$HOME_DIR/$1"
  [ -z "$(tail -c 1 "$HOME_DIR/$1")" ] || echo
  printf '%s\n\n' "$DELIMITER"
}

emit_footer() {
  cat <<'FOOTER'
[ -d "$target/.git" ] || git -C "$target" init -q -b main

"$target/bootstrap.sh" ${setup_args[@]+"${setup_args[@]}"}

if ! git -C "$target" rev-parse -q --verify HEAD >/dev/null; then
  git -C "$target" add -A
  git -C "$target" commit -q -m "Alfie Home Repo" \
    || echo "Initial commit skipped: set git user.name and user.email, then commit in $target"
fi
FOOTER
}

mkdir -p "$(dirname "$OUTPUT")"
{
  emit_header
  while read -r file; do
    emit_file "$file"
  done < <(home_files)
  emit_footer
} > "$OUTPUT"
chmod +x "$OUTPUT"

echo "Wrote $OUTPUT ($(home_files | wc -l | tr -d ' ') files embedded)"
