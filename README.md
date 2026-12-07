# Alfie Home

The Home Repo for the Alfie project: one folder that holds every Alfie repo, the agent skills they
share and the docs that span more than one of them. Every agent session starts here, so a task that
touches the iOS app, the Android app and the BFF runs as one session that can read and change all
three.

It follows Matt Pocock's [Home Repo pattern](https://aihero.dev/the-home-repo-pattern).

**New to Alfie?** Clone this repo and run the onboarding wizard:

```bash
git clone https://github.com/Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/onboard.sh
```

It walks you through access, Git, the agent wiring and each repo's setup, and checks every step
until you are ready to start. [`ONBOARDING.md`](ONBOARDING.md) has the same steps in writing, plus
the team's flow.

## What is in it

```
Alfie-Home/
├── ONBOARDING.md                 the setup guide for a new team member
├── CLAUDE.md                     what the agent reads first: the repo list and the working rules
├── GLOSSARY-MAP.md               where each repo's glossary lives
├── docs/agents/                  agent docs that apply to every repo
├── .claude/skills/               agent skills shared by every repo
├── .claude/settings.json         shared agent settings: pre-approved read-only commands
├── .mcp.json                     shared tool servers: Figma and Atlassian (Jira)
├── .envrc.example                optional: pin gh and git to your Mindera GitHub account
├── onboard.sh                    the interactive setup wizard for a new team member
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
folder and prints a readiness report: the repos, the agent wiring, your tools and whether your `gh`
account can push to each repo. It never touches a repo that is already cloned, so it is safe to
re-run. Add `--deps` to also install each repo's dependencies, and `--codegraph` to build a
CodeGraph index in each repo.

Secrets, local config and the sign-ins to Figma and Atlassian are not set up for you:
[`ONBOARDING.md`](ONBOARDING.md) covers them.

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
and `productivity` groups at the tag in `.claude/skills/.mattpocock-skills`. To move to a new tag,
change `SKILLS_TAG` in `bootstrap.sh`, run `./bootstrap.sh --update-skills` and commit the result.

Skills that serve one repo stay in that repo's own `.claude/skills/`.

## Tool servers and shared settings

`.mcp.json` declares the remote MCP servers every teammate uses: Figma for design specs and
Atlassian for Jira. They hold no credentials; each person signs in through `/mcp`. Add a server here
only when the whole team needs it; a personal one goes in your user settings.

`.claude/settings.json` turns those servers on and pre-approves read-only commands (`git log`,
`gh issue view`, `codegraph explore`, …). Personal permissions go in `.claude/settings.local.json`,
which git ignores. A repo's own `.claude/settings.json` applies only to a session started inside
that repo.

## Git ignore

The recommended `.gitignore` is the one committed here:

| Entry | Why |
|---|---|
| `/Alfie-*/` | The Alfie repos are separate clones with their own history. Without this line, git would try to track them as part of this repo. |
| `.claude/settings.local.json` | Your personal Claude Code settings and permissions. |
| `.claude/worktrees/` | Worktrees Claude Code creates when a session is started here with `--worktree`. |
| `.codegraph/` | A CodeGraph index, if someone builds one at this root. `bootstrap.sh --codegraph` indexes each Alfie repo with `--local-only`, which keeps the index out of that repo's git. |
| `.env`, `.env.*`, `.envrc` | This repo is public and holds no secrets. Keep it that way. |
| `.DS_Store`, `.idea/`, `.vscode/` | Operating system and editor files. |

`.ignore` is the counterpart for search. Search tools skip whatever git ignores, so on their own
they would never look inside the Alfie repos. The `!/Alfie-*/` line in `.ignore` brings those
folders back into search results; each repo's own `.gitignore` still applies inside it.
