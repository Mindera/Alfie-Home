"""Fails when the /grill-async skill folder changed since <base> and its version stamp did not.

Usage, from anywhere in the repo: python3 scripts/grill-async/check_stamp.py <base ref>
"""
import os
import re
import subprocess
import sys

SKILL = ".agents/skills/grill-async"
STAMP_LINES = {f"{SKILL}/SKILL.md": r"^Version stamp: `(.+)`", f"{SKILL}/board.sh": r'^STAMP="(.+)"'}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def stamp(path, text):
    found = re.search(STAMP_LINES[path], text, re.MULTILINE)
    return found.group(1) if found else None


def stamp_at(commit, path):
    shown = subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True, text=True)
    return stamp(path, shown.stdout) if shown.returncode == 0 else None


def stamp_now(path):
    if not os.path.exists(path):
        return None
    with open(path) as file:
        return stamp(path, file.read())


def main(base):
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    fork = git("merge-base", base, "HEAD").strip()
    changed = sorted(set((git("diff", "--name-only", fork, "--", SKILL)
                          + git("ls-files", "--others", "--exclude-standard", "--", SKILL)).split("\n")) - {""})
    now = {path: stamp_now(path) for path in STAMP_LINES}
    if len(set(now.values())) > 1 or None in now.values():
        lines = "\n".join(f"  {path}: {value or 'no stamp'}" for path, value in now.items())
        return f"The version stamp of /grill-async must be the same in both files:\n{lines}"
    if changed and all(stamp_at(fork, path) == value for path, value in now.items()):
        files = "\n".join(f"  {path}" for path in changed)
        return (f"These skill files changed and the version stamp is still {next(iter(now.values()))}:\n{files}\n"
                f"Raise the version stamp, to the same new value, in the `Version stamp:` line of "
                f"{SKILL}/SKILL.md and the `STAMP=` line of {SKILL}/board.sh.")
    return None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
