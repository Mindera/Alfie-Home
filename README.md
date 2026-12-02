# Alfie Home

The Home Repo for the Alfie project: one folder that holds every Alfie repo, the agent skills they
share and the docs that span more than one of them. Every agent session starts here, so a task that
touches the iOS app, the Android app and the BFF runs as one session that can read and change all
three.

It follows Matt Pocock's [Home Repo pattern](https://aihero.dev/the-home-repo-pattern).

## What is in it

```
Alfie-Home/
├── CLAUDE.md                     what the agent reads first: the repo list and the working rules
├── GLOSSARY-MAP.md               where each repo's glossary lives
├── docs/agents/                  agent docs that apply to every repo
├── .claude/skills/               agent skills shared by every repo
├── .claude/settings.json         session-start hook that keeps your copy of this repo current
├── .github/                      weekly check for a new version of the skills
├── bootstrap.sh                  clones the missing repos and reports readiness
│
├── Alfie-iOS/                    each of these is its own git clone,
├── Alfie-Android/                ignored by this repo
├── Alfie-BFF/
├── Alfie-Web/
└── Alfie-Mobile-Design-Tokens/
```

This repo holds only what the Alfie repos have in common. Each Alfie repo keeps its own `CLAUDE.md`,
glossary, docs, history and pull requests; nothing of theirs is copied here. `CLAUDE.md` points the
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

Add a pointer line under `## Repos` in `CLAUDE.md`, then run `./bootstrap.sh`. Name the folder
`Alfie-<something>` so the ignore rule below covers it.

## Skills

`.claude/skills/` holds the [mattpocock/skills](https://github.com/mattpocock/skills) `engineering`
and `productivity` groups at the tag in `.claude/skills/.mattpocock-skills`.

Skills that serve one repo stay in that repo's own `.claude/skills/`.

## Updates

**A new version of the skills.** Every Monday the `Update skills` workflow looks for a newer
mattpocock/skills tag. When it finds one, it opens a pull request that updates `.claude/skills/` and
lists the skills that changed. Read the diff before you merge: every agent session started here
follows these skills. To check without waiting for Monday, run the workflow from the Actions tab, or
run `.github/scripts/update-skills.sh` locally and open the pull request yourself.

**Your copy of this repo.** When you start Claude here on `main`, a session-start hook pulls this
repo from GitHub and tells you what it pulled, so merged changes to the skills, `CLAUDE.md` and the
shared docs reach you without a manual `git pull`. It only fast-forwards: when you have local
commits or edits that conflict, it changes nothing and tells you to pull yourself. It does not
update the Alfie repos inside this folder.

## Git ignore

The recommended `.gitignore` is the one committed here:

| Entry | Why |
|---|---|
| `/Alfie-*/` | The Alfie repos are separate clones with their own history. Without this line, git would try to track them as part of this repo. |
| `.claude/settings.local.json` | Your personal Claude Code settings and permissions. |
| `.claude/worktrees/` | Worktrees Claude Code creates when a session is started here with `--worktree`. |
| `.env`, `.env.*` | This repo is public and holds no secrets. Keep it that way. |
| `.DS_Store`, `.idea/`, `.vscode/` | Operating system and editor files. |

`.ignore` is the counterpart for search. Search tools skip whatever git ignores, so on their own
they would never look inside the Alfie repos. The `!/Alfie-*/` line in `.ignore` brings those
folders back into search results; each repo's own `.gitignore` still applies inside it.
