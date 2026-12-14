#!/usr/bin/env python3
"""List the lines a diff adds that use a term a glossary says to avoid.

Usage, from the root of the repo under review:

    python3 avoided-terms.py <fixed-point> [<head>]

Reads the `_Avoid_:` lists in that repo's `GLOSSARY.md` as of <head>
(default HEAD), so an entry the change itself adds counts, plus the Home
Repo's root `GLOSSARY.md` when there is one.

A hit is wording the change coins: the term's words in order, plural
allowed, in prose or inside a split identifier (`reportsMissingCart` reads
"reports missing cart"). Not a hit:
- a name the fixed point already has (an API field, a framework type),
  counted at the end instead;
- words joined by code punctuation (`ui.test.PRODUCT` is not "test
  product"), or inside a defined term ("keyword suggestion");
- an avoided word that is itself a glossary term ("product", avoided for a
  cart Line): text can't tell the senses apart, so it is named once as
  unchecked.

Each hit is a candidate for the reviewer, not a verdict: the note beside a
term can allow it. Exits 0 whatever it finds; 1 on bad usage or a bad ref.
"""

import re
import subprocess
import sys
from pathlib import Path

HITS_SHOWN_PER_TERM = 5
HOME_GLOSSARY = Path(__file__).resolve().parents[4] / "GLOSSARY.md"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def glossary_at(head: str) -> str:
    try:
        return git("show", f"{head}:GLOSSARY.md")
    except subprocess.CalledProcessError:
        return ""


def split_top_level(text: str) -> list[str]:
    """Split on commas outside parentheses."""
    parts, depth, current = [], 0, ""
    for char in text:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    return [*parts, current]


def avoided_terms(glossary: str, source: str) -> list[dict]:
    """Each avoided term with the glossary term it stands in for."""
    terms, entry, pending = [], None, None
    for line in glossary.splitlines():
        heading = re.match(r"\s*\*\*(.+?)\*\*", line)
        if heading:
            entry = heading.group(1)
        if pending is not None:
            pending += " " + line.strip()
        elif "_Avoid_:" in line:
            pending = line.split("_Avoid_:", 1)[1].strip()
        else:
            continue
        if pending.count("(") > pending.count(")"):
            continue  # the list wraps onto the next line
        for item in split_top_level(pending):
            match = re.match(r"\s*([^(]+?)\s*(?:\((.*)\))?\s*\.?\s*$", item)
            if match and match.group(1):
                terms.append(
                    {
                        "avoid": match.group(1),
                        "use": entry or "?",
                        "note": match.group(2),
                        "source": source,
                    }
                )
        pending = None
    return terms


def defined_terms(glossary: str) -> set[str]:
    return {words_of(h).strip() for h in re.findall(r"^\s*\*\*(.+?)\*\*", glossary, re.M)}


def words_of(text: str) -> str:
    """Lower-case words, with identifiers split: `cartID_v2` -> `cart id v2`."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text.lower())


def segments_of(text: str, masks: list[re.Pattern]) -> list[str]:
    """The line's word runs between code punctuation, defined terms blanked."""
    segments = []
    for part in re.split(r"[.:/\\]+", text):
        words = words_of(part)
        for mask in masks:
            words = mask.sub(" ~ ", words)
        segments.append(words)
    return segments


def pattern_for(term: str) -> re.Pattern:
    words = words_of(term).split()
    return re.compile(
        r"(?<![a-z0-9])" + r" ".join(map(re.escape, words)) + r"(?:s|es)?(?![a-z0-9])"
    )


def added_lines(fixed_point: str, head: str):
    """(path, line number, text) for each line the diff adds."""
    path, number = None, 0
    diff = git("diff", "-U0", "--no-color", "--no-ext-diff", f"{fixed_point}...{head}")
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            number = int(re.search(r"\+(\d+)", line).group(1))
        elif line.startswith("+") and path:
            yield path, number, line[1:]
            number += 1


def existing_name(fixed_point: str, token: str, seen: dict) -> bool:
    """Whether the repo at the fixed point already uses this identifier."""
    if token not in seen:
        found = subprocess.run(
            ["git", "grep", "-q", "-w", "-F", token, fixed_point, "--"],
            capture_output=True,
        )
        seen[token] = found.returncode == 0
    return seen[token]


def coined(text: str, pattern: re.Pattern, fixed_point: str, seen: dict) -> bool:
    """Whether this line's use of the term is new wording, not an existing name."""
    tokens = [
        token
        for token in re.findall(r"[A-Za-z0-9_]+", text)
        if pattern.search(words_of(token))
    ]
    # No single token holds the term: it is a phrase across words.
    return not tokens or any(
        not existing_name(fixed_point, token, seen) for token in tokens
    )


def main() -> None:
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    fixed_point, head = sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "HEAD"
    for ref in (fixed_point, head):
        try:
            git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        except subprocess.CalledProcessError:
            sys.exit(f"Not a commit: {ref}")
    root = Path(git("rev-parse", "--show-toplevel").strip()).resolve()

    glossaries = [(glossary_at(head), "GLOSSARY.md")]
    if HOME_GLOSSARY.is_file() and HOME_GLOSSARY.parent != root:
        glossaries.append((HOME_GLOSSARY.read_text(), "Home GLOSSARY.md"))
    terms = [t for text, source in glossaries for t in avoided_terms(text, source)]
    defined = set().union(*(defined_terms(text) for text, _ in glossaries))
    if not terms:
        print("No _Avoid_ terms found: no GLOSSARY.md, or none lists any.")
        return

    # One entry per avoided term, however many glossary terms list it.
    by_avoid: dict[str, list[dict]] = {}
    for term in terms:
        by_avoid.setdefault(words_of(term["avoid"]).strip(), []).append(term)
    ambiguous = sorted(
        key for key in by_avoid if {key, key + "s", key.removesuffix("s")} & defined
    )
    patterns = {key: pattern_for(key) for key in by_avoid if key not in ambiguous}
    masks = [pattern_for(term) for term in sorted(defined, key=len, reverse=True)]

    hits = {key: [] for key in by_avoid}
    existing, seen = 0, {}
    for path, number, text in added_lines(fixed_point, head):
        if Path(path).name == "GLOSSARY.md":
            continue  # where the avoided terms are defined
        segments = segments_of(text, masks)
        for key, pattern in patterns.items():
            if not any(pattern.search(segment) for segment in segments):
                continue
            if coined(text, pattern, fixed_point, seen):
                hits[key].append(f"  {path}:{number}: {text.strip()[:160]}")
            else:
                existing += 1

    found = [key for key in by_avoid if hits[key]]
    skipped = (
        f" {existing} more use names the fixed point already has; not listed."
        if existing
        else ""
    )
    if not found:
        print(f"No added line coins any of {len(patterns)} avoided glossary terms.{skipped}")
        if ambiguous:
            print("Unchecked, also a glossary term: " + ", ".join(f'"{key}"' for key in ambiguous))
        return
    for key in found:
        uses = "; ".join(
            f"use **{t['use']}**" + (f" (note: {t['note']})" if t["note"] else "")
            for t in by_avoid[key]
        )
        print(f"\"{by_avoid[key][0]['avoid']}\" ({by_avoid[key][0]['source']}): {uses}")
        lines = hits[key]
        print("\n".join(lines[:HITS_SHOWN_PER_TERM]))
        if len(lines) > HITS_SHOWN_PER_TERM:
            print(f"  … and {len(lines) - HITS_SHOWN_PER_TERM} more")
    if skipped:
        print(skipped.strip())
    if ambiguous:
        print(
            "Unchecked, also a glossary term: "
            + ", ".join(f'"{key}" (avoid for **{by_avoid[key][0]["use"]}**)' for key in ambiguous)
        )


if __name__ == "__main__":
    main()
