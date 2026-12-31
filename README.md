# Alfie Home

The Home Repo for the Alfie project: one folder that holds every Alfie repo, the agent skills they
share and the docs that span more than one of them. Every agent session starts here, whichever
coding agent you use (Claude Code, Codex, Cursor, GitHub Copilot or Gemini CLI), so a task that
touches the iOS app, the Android app and the BFF runs as one session that can read and change all
three.

It follows Matt Pocock's [Home Repo pattern](https://aihero.dev/the-home-repo-pattern).

**New to Alfie?** Clone this repo and run the onboarding wizard:

```bash
git clone https://github.com/Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/onboard.sh
```

It walks you through access, Git, your coding agent and each repo's setup, and checks every step
until you are ready to start. [`ONBOARDING.md`](ONBOARDING.md) says what it does, how to do it by
hand, and the team's flow.

## What is in it

```
Alfie-Home/
├── ONBOARDING.md                 the setup guide for a new team member
├── AGENTS.md                     what every agent reads first: the repo list and the working rules
├── CLAUDE.md                     symlink to AGENTS.md, for Claude Code
├── GLOSSARY-MAP.md               where each repo's glossary lives
├── docs/agents/                  agent docs that apply to every repo
├── .agents/skills/               agent skills shared by every repo
├── .mcp.json                     shared tool servers: Figma and Atlassian (Jira)
├── .cursor/mcp.json              the same servers for Cursor (a link to .mcp.json)
├── .codex/config.toml            the same servers for Codex
├── .gemini/settings.json         the same servers for Gemini CLI, which also reads AGENTS.md
├── .claude/skills                Claude Code: a link to .agents/skills
├── .claude/settings.json         Claude Code: pre-approved read-only commands
├── onboard.sh                    the interactive setup wizard for a new team member
├── bootstrap.sh                  clones the missing repos and reports readiness
├── scripts/jira-sync/            reports Jira tickets that disagree with their GitHub issues
├── scripts/grill-async/          tests for the /grill-async board script and its version stamp
│
├── Alfie-iOS/                    each of these is its own git clone,
├── Alfie-Android/                ignored by this repo
├── Alfie-BFF/
├── Alfie-Web/
├── Alfie-Mobile-Design-Tokens/
└── Alfie-match/
```

This repo holds only what the Alfie repos have in common. Each Alfie repo keeps its own `AGENTS.md`,
glossary, docs, history and pull requests; nothing of theirs is copied here. `AGENTS.md` points the
agent at each one, and the agent reads a repo's own `AGENTS.md` when it starts work there.

## Setup

```bash
git clone git@github.com:Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/bootstrap.sh
```

`bootstrap.sh` checks your access to each Alfie repo, clones the ones that are missing into this
folder and prints a readiness report: the repos, the agent wiring, your tools and whether your `gh`
account can push to each repo. It never touches a repo that is already cloned, so it is safe to
re-run. Add `--deps` to also install each repo's dependencies.

Secrets, local config and the sign-ins to Figma and Atlassian are not set up for you:
[`ONBOARDING.md`](ONBOARDING.md) covers them.

## Use

Open your coding agent in this folder, e.g. `cd ~/Workspace/Alfie-Home && claude` (or `codex`,
`copilot`, `gemini`; in Cursor, open the folder).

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

`.agents/skills/` holds the [mattpocock/skills](https://github.com/mattpocock/skills) `engineering`
and `productivity` groups at the tag in `.agents/skills/.mattpocock-skills`. To move to a new tag,
change `SKILLS_TAG` in `bootstrap.sh`, run `./bootstrap.sh --update-skills` and commit the result.

Codex, Cursor, GitHub Copilot and Gemini CLI read `.agents/skills/`. Claude Code reads only
`.claude/skills/`, so that is a symlink to `.agents/skills/`. Skills that serve one repo stay in
that repo's own `.agents/skills/`, with the same link.

## Tool servers and shared settings

`.mcp.json` declares the remote MCP servers every teammate uses: Figma for design specs and
Atlassian for Jira. Claude Code and GitHub Copilot read it. The other agents
need their own format, so a server is declared in four places:

| File | Agent | Format |
|---|---|---|
| `.mcp.json` | Claude Code, GitHub Copilot | `mcpServers`, `"type": "http"`, `url` |
| `.cursor/mcp.json` | Cursor | a symlink to `.mcp.json` |
| `.codex/config.toml` | Codex (once it trusts the folder) | `[mcp_servers.<name>]`, `url` |
| `.gemini/settings.json` | Gemini CLI | `mcpServers`, `httpUrl` |

They hold no credentials; each person signs in from their agent. Add a server only when the whole
team needs it, in all four files (`bootstrap.sh` checks they agree); a personal one goes in your
user settings.

`.claude/settings.json` is a Claude Code extra: it turns those servers on and pre-approves read-only
commands (`git log`, `gh issue view`, …). Personal permissions go in `.claude/settings.local.json`,
which git ignores. A repo's own `.claude/settings.json` applies only to a session started inside
that repo.

## Git ignore

This repo is public, so `.gitignore` is an allowlist: its first rule, `/*`, ignores everything in
this folder, and the `!` lines after it re-include the few things the repo tracks. A new file or
folder is never picked up by accident. To track one, add a `!` line for it.

| Entry | Why |
|---|---|
| `/*` | Ignores everything at the root: the Alfie repos (separate clones with their own history), editor folders and anything you keep here for yourself. |
| `!/AGENTS.md`, `!/CLAUDE.md`, `!/ONBOARDING.md`, `!/README.md`, `!/GLOSSARY-MAP.md`, `!/GLOSSARY.md`, `!/bootstrap.sh`, `!/onboard.sh`, `!/.mcp.json`, `!/.gitignore`, `!/.ignore` | The root files this repo tracks. |
| `!/docs/`, `/docs/*`, `!/docs/agents/`, `!/docs/adr/` | Of `docs/`, only `docs/agents/` and `docs/adr/` are tracked. |
| `!/.agents/` | The shared skills, read by every agent. |
| `!/.claude/`, `/.claude/*`, `!/.claude/skills`, `!/.claude/settings.json` | Of `.claude/`, only the skills link and the shared settings are tracked. Your own settings and worktrees stay local. `.claude/skills` has no trailing slash: it is a symlink, which git treats as a file. |
| `!/.cursor/mcp.json`, `!/.codex/config.toml`, `!/.gemini/settings.json` (each with its folder lines) | Of each agent's own folder, only its tool-server file is tracked. |
| `.env`, `.env.*`, `.DS_Store` | Never tracked, even inside a tracked folder. This repo holds no secrets. |

`.ignore` is the counterpart for search. Search tools skip whatever git ignores, so on their own
they would never look inside the Alfie repos or your local docs. The `!/Alfie-*/` and `!/docs/*`
lines in `.ignore` bring those back into search results; each repo's own `.gitignore` still applies
inside it.
