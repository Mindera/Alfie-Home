# Alfie Home

The Home Repo for the Alfie project: one folder that holds every Alfie repo, the agent skills they
share and the docs that span more than one of them. Every agent session starts here, so a task that
touches the iOS app, the Android app and the BFF runs as one session that can read and change all
three.

It follows Matt Pocock's [Home Repo pattern](https://aihero.dev/the-home-repo-pattern).

## What is in it

```
Alfie-Home/
├── AGENTS.md                     what the agent reads first: the repo list and the working rules
├── CLAUDE.md                     symlink to AGENTS.md, for Claude Code
├── GLOSSARY-MAP.md               where each repo's glossary lives
├── docs/agents/                  agent docs that apply to every repo
├── .claude/skills/               agent skills shared by every repo
├── bootstrap.sh                  clones the missing repos and reports readiness
│
├── Alfie-iOS/                    each of these is its own git clone,
├── Alfie-Android/                ignored by this repo
├── Alfie-BFF/
├── Alfie-Web/
├── Alfie-Mobile-Design-Tokens/
└── Alfie-match/
```

This repo holds only what the Alfie repos have in common. Each Alfie repo keeps its own `CLAUDE.md`,
glossary, docs, history and pull requests; nothing of theirs is copied here. `AGENTS.md` points the
agent at each one, and the agent reads a repo's own `CLAUDE.md` when it starts work there.

## Setup

```bash
git clone git@github.com:Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/bootstrap.sh
```

`bootstrap.sh` checks your access to each Alfie repo, clones the ones that are missing into this
folder and prints a readiness report. It never touches a repo that is already cloned, so it is safe
to re-run. Add `--deps` to also install each repo's dependencies.

Secrets and local config are not set up for you: follow each repo's own setup docs.

## Use

```bash
cd ~/Workspace/Alfie-Home && claude
```

Change a repo in a branch worktree inside it, never in its main checkout:

```bash
git -C Alfie-iOS worktree add .claude/worktrees/<name> -b <branch>
```

Commits, branches and pull requests belong to the repo you changed. A commit in this repo is a
change to the shared setup: the repo list, the skills or the shared docs.

## Add a repo

Add a pointer line under `## Repos` in `AGENTS.md`, then run `./bootstrap.sh`. Name the folder
`Alfie-<something>` so the `.ignore` rule below keeps it searchable.

## Skills

`.claude/skills/` holds the [mattpocock/skills](https://github.com/mattpocock/skills) `engineering`
and `productivity` groups at the tag in `.claude/skills/.mattpocock-skills`. To move to a new tag,
change `SKILLS_TAG` in `bootstrap.sh`, run `./bootstrap.sh --update-skills` and commit the result.

A skill changed for Alfie comes off that list, so an update keeps it rather than replacing it.
`code-review` is one: it adds an avoided-terms check against each repo's `GLOSSARY.md` and gives
its reviewers the call path around the diff.

Skills that serve one repo stay in that repo's own `.claude/skills/`.

## Git ignore

This repo is public, so `.gitignore` is an allowlist: its first rule, `/*`, ignores everything in
this folder, and the `!` lines after it re-include the few things the repo tracks. A new file or
folder is never picked up by accident. To track one, add a `!` line for it.

| Entry | Why |
|---|---|
| `/*` | Ignores everything at the root: the Alfie repos (separate clones with their own history), editor folders and anything you keep here for yourself. |
| `!/AGENTS.md`, `!/CLAUDE.md`, `!/README.md`, `!/GLOSSARY-MAP.md`, `!/GLOSSARY.md`, `!/bootstrap.sh`, `!/.gitignore`, `!/.ignore` | The root files this repo tracks. |
| `!/docs/`, `/docs/*`, `!/docs/agents/`, `!/docs/adr/` | Of `docs/`, only `docs/agents/` and `docs/adr/` are tracked. |
| `!/.claude/`, `/.claude/*`, `!/.claude/skills/` | Of `.claude/`, only the shared skills are tracked. Your settings and worktrees stay local. |
| `.env`, `.env.*`, `.DS_Store` | Never tracked, even inside a tracked folder. This repo holds no secrets. |

`.ignore` is the counterpart for search. Search tools skip whatever git ignores, so on their own
they would never look inside the Alfie repos or your local docs. The `!/Alfie-*/` and `!/docs/*`
lines in `.ignore` bring those back into search results; each repo's own `.gitignore` still applies
inside it.
