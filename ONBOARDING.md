# Welcome to Alfie

Alfie is a storefront accelerator: native iOS and Android apps and a Next.js web front end, all
reading from one GraphQL BFF, styled by design tokens exported from Figma. You work on all of it
from this folder, the Home Repo, with the coding agent of your choice: Claude Code, Codex, Cursor,
GitHub Copilot or Gemini CLI. Whichever you pick already knows the repos, the team's skills and the
team's flow.

## Set Up

Run the onboarding wizard. It takes you from a new Mac to your first agent session, does what it
can for you and checks each step before moving on. Re-run it any time; it skips what is done.

```bash
git clone https://github.com/Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/onboard.sh
```

| Stage | What you do | What the wizard does |
|---|---|---|
| Access | Send the request it copies to your clipboard | Lists the five accesses: GitHub org, Jira, Figma, your agent's account, iOS GPG keys |
| Tools and GitHub | Sign in to GitHub in the browser | Installs the Xcode command-line tools, Homebrew and `gh`; `gh` creates and uploads your SSH key |
| Clone | Nothing, unless access is missing | Runs `bootstrap.sh` until it reports `READY`: clones the repos, copies the skills in, checks you can push |
| Your agent | Pick it, sign in | Installs it |
| Figma and Jira | Sign in to each in the browser | Opens the agent where it needs you |
| Your repos | Pick the repos you'll work in | iOS: Xcode, Brewfile, secrets. Android: Studio, SDK, Gradle. BFF and Web: Node, dependencies, env files |
| Final check | Nothing | Checks `bootstrap.sh` again, then opens your agent on a first task |

**Done when** the wizard ends on **Ready.** Anything you skipped is listed; finish it and re-run.

### Without the wizard

1. **Access:** ask your Alfie lead for the five accesses in the table above.
2. **Git:** `brew install git gh`, then `gh auth login` with your GitHub account that is in the
   Mindera org (GitHub.com, SSH; let it create and upload a key). Clone as above and run
   `./bootstrap.sh` until it reports `READY`.
3. **Agent:** install it, sign in, open it in this folder and trust the folder. Then sign in to the
   `figma-remote` and `atlassian` tool servers (see the table below).
4. **Repos:** `./bootstrap.sh --deps` installs every repo's dependencies. Then each repo's README:
   `git secret reveal` in `Alfie-iOS` with the team's GPG keys, `cp .env.example .env` in
   `Alfie-BFF`, `cp .env.example .env.local` in `Alfie-Web`, Android Studio for `Alfie-Android`.

**Done when** `bootstrap.sh` reports `READY`, and your agent, started in this folder, lists the
three most recently updated `ALFMOB` tickets and starts the `grill-with-docs` skill.

## What Every Agent Gets From This Folder

| Piece | Where | What it does |
|---|---|---|
| Home instructions | `AGENTS.md` | The repo list and the working rules every session starts from |
| Repo instructions | `<repo>/AGENTS.md` | Each repo's rules, verification and docs, read when the agent works there |
| Team skills | `.agents/skills/` | The team's flow below: `grill-with-docs`, `to-spec`, `implement`, `code-review`, … |
| Repo skills | `<repo>/.agents/skills/` | Skills for one repo, e.g. `swiftui-specialist` in `Alfie-iOS` |
| Agent docs | `docs/agents/` | Where issues go (Jira and GitHub), the triage labels, the domain docs |
| Glossaries | `GLOSSARY-MAP.md` | One `GLOSSARY.md` per repo: the words the team uses |
| Tool servers | `.mcp.json`, `.cursor/mcp.json`, `.codex/config.toml`, `.gemini/settings.json` | Figma and Atlassian (Jira), in each agent's format; no credentials |
| Claude Code extras | `CLAUDE.md`, `.claude/skills`, `.claude/settings.json` | Links to `AGENTS.md` and `.agents/skills`; pre-approved read-only commands |

How each agent opens here, signs in to the tool servers and runs a skill. Most of the flow's skills
(`grill-with-docs`, `to-spec`, `implement`, `wayfinder`, …) are marked to run only when you start
them yourself: `disable-model-invocation` for Claude Code, `allow_implicit_invocation: false` in
`agents/openai.yaml` for Codex.

**Verified with Claude Code only.** The other agents read the same files, but nobody on the team
has yet checked that they honour the manual-start marking, so `implement`, `to-tickets` or
`triage` might start on their own and publish issues. Cursor and Copilot also read both
`.agents/skills` and `.claude/skills` and may list every skill twice. If you use one of them, check
both on a throwaway ticket first and add what you find here.

| Agent | Open it | Sign in to `figma-remote` and `atlassian` | Start a skill |
|---|---|---|---|
| Claude Code | `claude` | `/mcp`, or `claude mcp login <name>` | `/grill-with-docs` |
| Codex | `codex` (trust the folder) | `codex mcp login <name>` | `$grill-with-docs` |
| Cursor | Open this folder | Settings → MCP, sign in when asked | Pick it from the agent's skill list |
| GitHub Copilot CLI | `copilot` | `/mcp` | Pick it from the agent's skill list |
| Gemini CLI | `gemini` | `/mcp auth <name>` | Pick it from the agent's skill list |

Already have your own Figma or Atlassian server? A server you added yourself under the same name
(`figma-remote` or `atlassian`) is overridden by this folder's one in sessions started here, so
give yours another name. In Claude Code, if your claude.ai account has the Figma or Atlassian
connector, disable the project server in `/mcp` so the agent doesn't see every tool twice. Leave the
`mattpocock-skills` plugin uninstalled at user scope: this folder carries the same skills.

## Team Tips

- **Start every session in the Home Repo**, even for one-repo work. That is where the skills, the
  tool servers and the cross-repo docs load.
- **Change a repo in a branch worktree inside it**, never its main checkout:
  `git -C Alfie-iOS worktree add .claude/worktrees/<name> -b <branch>`. Name branches as the repo's
  `docs/agents/issue-tracker.md` says, e.g. `feature/ALFMOB-<id>-<slug>`.
- **The main flow**, idea to merged PR:
  1. A Jira ticket exists first (`ALFMOB-<id>`, or `AF-<id>` for the BFF).
  2. `grill-with-docs` interviews you about it and records new terms and decisions in the repo's
     glossary and ADRs.
  3. Small work: `implement` right there. Multi-session work: `to-spec`, then `to-tickets`; both
     publish GitHub issues starting with a `Jira:` line, in the repo the work changes.
  4. `implement` per ticket (a fresh session between tickets), or `implement-spec` for the whole
     spec. Both build test-first with `tdd` and finish with `code-review`.
  5. `pr` writes the PR body. The work is done when the repo's `AGENTS.md` §Verification passes.
- **Too big or too foggy to spec?** `wayfinder` turns it into a map of decision tickets.
- **Something broken?** `diagnosing-bugs`. **Not sure which skill?** `ask-matt`.
- **Use the glossary's words** in tickets, code and PRs. The agent does, and flags a term that is
  missing.
- **Changing the shared setup** (this guide, the skills, `AGENTS.md`, the tool servers) is a PR on
  `Mindera/Alfie-Home`. `git pull` here now and then to pick up what others changed.

## Get Started

Pick a small ticket with your Alfie lead, then start the `grill-with-docs` skill (see "Start a
skill" above) with:

> Read ALFMOB-<id> and grill me on it. Stop before publishing anything.

You will see the repos, the glossary, Jira and the skills work together, with nothing written
anywhere you did not approve.

<!-- INSTRUCTION FOR THE AGENT: A new teammate wants to set up for Alfie. You are their onboarding
buddy: warm, brief, practical.

1. Welcome them to Alfie in one or two sentences.
2. Find out what is already in place. Run `./bootstrap.sh` if this folder is the cloned Home Repo
   and read its report, and check which skills and tool servers this session has. Report what is
   done and what is not as a markdown checklist, [x] or [ ], one sentence each, done items first.
3. For what is missing, suggest they run `./onboard.sh` in their own terminal: it waits for typed
   answers, so do not run it yourself. If they would rather go by hand, follow "Without the
   wizard": do the steps you can run yourself, and for the ones only they can do (requesting
   access, browser sign-ins, GPG keys) say exactly what to do and wait. Hold each step to its
   **Done when** line.
4. Once set up, go through Team Tips briefly, then offer the Get Started task.

Use only what this guide says; do not invent contacts, channels or steps. -->
