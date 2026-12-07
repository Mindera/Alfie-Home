# Welcome to Alfie

Alfie is a storefront accelerator: native iOS and Android apps and a Next.js web front end, all
reading from one GraphQL BFF, styled by design tokens exported from Figma. You work on all of it
from this folder, the Home Repo, with an agent that already knows the repos, the team's skills and
the team's flow. This guide gets you from nothing to that first agent session.

**The quick way:** run the onboarding wizard. It walks you through every step below, does what it
can for you and checks each step before moving on. Re-run it any time; it skips what is done.

```bash
git clone https://github.com/Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/onboard.sh
```

The rest of this page is the same steps in writing. Every step ends on a **Done when** line. Do not
move on until it holds.

## Your Setup Checklist

### 1. Accounts and access

Ask for these on day one; the rest of the setup waits on them. Your Alfie lead requests or grants
each one.

| Access | What for | Check |
|---|---|---|
| GitHub account in the `Mindera` org, with write access to the six Alfie repos | Cloning, issues, PRs. `Alfie-BFF`, `Alfie-Web` and `Alfie-Mobile-Design-Tokens` are private | https://github.com/Mindera/Alfie-BFF opens |
| Atlassian account on `mindera.atlassian.net`, Jira projects `ALFMOB` and `AF` | `ALFMOB` holds app and web work, `AF` holds BFF work; the agent reads tickets from both | The `ALFMOB` board opens |
| Figma access to the Alfie Mobile design files | The agent reads design specs and tokens while building UI | The Alfie file opens in Figma |
| A Claude seat on Mindera's Claude account | Claude Code | You can sign in at https://claude.ai |
| The team's GPG key pair for `git-secret` (iOS only) | Decrypting the iOS app's config | You have the two `.gpg` files |

**Done when** every check in the table passes.

### 2. Git: tools, SSH and the clone

1. Install the tools: `brew install git gh`.
2. Add an SSH key to your Mindera GitHub account
   ([guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh)). If the org
   enforces SSO, authorize the key for `Mindera` on the key's settings page.
3. Sign `gh` in with the same account: `gh auth login` (GitHub.com, SSH). The agent files issues
   and opens PRs through `gh`, so it acts as whichever account `gh` uses.
4. **Two GitHub accounts on this machine** (personal and Mindera)? Copy `.envrc.example` to `.envrc`
   once the repo is cloned, fill in your Mindera login and run `direnv allow` (`brew install direnv`
   first). Inside this folder, `gh`, `git` and the agent then act as your Mindera account.
5. Clone and bootstrap:

   ```bash
   git clone git@github.com:Mindera/Alfie-Home.git ~/Workspace/Alfie-Home
   ~/Workspace/Alfie-Home/bootstrap.sh
   ```

   `bootstrap.sh` checks you can reach every repo, clones the missing ones beside this README,
   copies the team's skills in and prints a readiness report, including whether your `gh` account
   can push to each repo. It is safe to re-run at any time.

**Done when** `ssh -T git@github.com` greets your Mindera login and `bootstrap.sh` ends on `READY`
or `READY with N warning(s)`, where every warning is about `claude` or `codegraph` (step 3 fixes
those).

### 3. AI wiring

Most of the wiring arrives with the clone. You install the agent, sign in to two services and build
a code index.

**What the clone already gives you**

| Piece | Where | What it does |
|---|---|---|
| Home instructions | `CLAUDE.md` | The repo list and the working rules every session starts from |
| Repo instructions | `<repo>/CLAUDE.md` | Each repo's rules, verification and docs, read when the agent works there |
| Team skills | `.claude/skills/` | The flow below: `/grill-with-docs`, `/to-spec`, `/implement`, `/code-review`, … |
| Repo skills | `<repo>/.claude/skills/` | Skills for one repo, e.g. `/swiftui-specialist` in `Alfie-iOS`; they appear once the agent first touches a file in that repo |
| Agent docs | `docs/agents/` | Where issues go (Jira and GitHub), the triage labels, the domain docs |
| Glossaries | `GLOSSARY-MAP.md` | One `GLOSSARY.md` per repo: the words the team uses |
| Tool servers | `.mcp.json` | Figma and Atlassian (Jira), shared by everyone |
| Shared settings | `.claude/settings.json` | Pre-approved read-only commands and the tool servers above |

**What you do once**

1. Install Claude Code and sign in with your Mindera Claude account:
   `curl -fsSL https://claude.ai/install.sh | bash`, then `claude`. The desktop app and the IDE
   extensions work too; open this folder in them.
2. Start in the Home Repo: `cd ~/Workspace/Alfie-Home && claude`. Trust the folder when asked;
   that also turns on the `figma` and `atlassian` servers from `.mcp.json`. If Claude Code asks
   about them anyway, approve both.
3. Run `/mcp`, pick `figma` and then `atlassian`, and sign in to each in the browser. Already have
   the Figma or Atlassian connector on your claude.ai account? Keep one of the two: disable the
   project server in `/mcp`, or the agent sees every tool twice.
4. Install CodeGraph, the code index the agent searches before it reads files:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/colbymchenry/codegraph/main/install.sh | sh
   codegraph install --target=claude --yes    # in a new terminal: wires it into Claude Code
   ~/Workspace/Alfie-Home/bootstrap.sh --codegraph   # indexes every repo
   ```

5. Leave the `mattpocock-skills` plugin uninstalled at user scope. The Home Repo carries the same
   skills, pinned, and the plugin would list each one twice. The plugin is only for a session
   started inside one repo (each repo's README says how).

**Done when** `bootstrap.sh` prints a bare `READY`, and in a session started in the Home Repo:

- typing `/` lists `grill-with-docs`, `wayfinder` and `code-review`;
- `/mcp` shows `figma`, `atlassian` and `codegraph` connected;
- "list the three most recently updated ALFMOB tickets" comes back with them.

### 4. Each repo's own setup

Dependencies, secrets and simulators belong to each repo. Install every repo's dependencies with
`./bootstrap.sh --deps`, then follow the README of each repo you will work in:

- `Alfie-iOS`: decrypt the config with the GPG keys from step 1 (`git secret reveal`, README
  §Sensitive Files).
- `Alfie-BFF`: `cp .env.example .env`; `yarn start:mock` runs it with no platform credentials.
- `Alfie-Web`: `cp .env.example .env.local`.
- `Alfie-Android`: the README covers the emulator and the local BFF.

**Done when** each repo you will work in builds, and its tests pass, as its `CLAUDE.md`
§Verification defines.

## Team Tips

- **Start every session in the Home Repo**, even for one-repo work. That is where the skills, the
  tool servers and the cross-repo docs load.
- **Change a repo in a branch worktree inside it**, never its main checkout:
  `git -C Alfie-iOS worktree add .claude/worktrees/<name> -b <branch>`. Name branches as the repo's
  `docs/agents/issue-tracker.md` says, e.g. `feature/ALFMOB-<id>-<slug>`.
- **The main flow**, idea to merged PR:
  1. A Jira ticket exists first (`ALFMOB-<id>`, or `AF-<id>` for the BFF).
  2. `/grill-with-docs` interviews you about it and records new terms and decisions in the repo's
     glossary and ADRs.
  3. Small work: `/implement` right there. Multi-session work: `/to-spec`, then `/to-tickets`;
     both publish GitHub issues starting with a `Jira:` line, in the repo the work changes.
  4. `/implement` per ticket (`/clear` between tickets), or `/implement-spec` for the whole spec.
     Both build test-first with `/tdd` and finish with `/code-review`.
  5. `/pr` writes the PR body. The work is done when the repo's `CLAUDE.md` §Verification passes.
- **Too big or too foggy to spec?** `/wayfinder` turns it into a map of decision tickets.
- **Something broken?** `/diagnosing-bugs`. **Not sure which skill?** `/ask-matt`.
- **Use the glossary's words** in tickets, code and PRs. The agent does, and flags a term that is
  missing.
- **Changing the shared setup** (this guide, the skills, `CLAUDE.md`, `.mcp.json`) is a PR on
  `Mindera/Alfie-Home`. `git pull` here now and then to pick up what others changed.

## Get Started

Pick a small ticket with your Alfie lead, then ask the agent:

> Read ALFMOB-<id> and grill me on it with /grill-with-docs. Stop before publishing anything.

You will see the repos, the glossary, Jira and the skills work together, with nothing written
anywhere you did not approve.

<!-- INSTRUCTION FOR CLAUDE: A new teammate wants to set up for Alfie. You are their onboarding
buddy: warm, brief, practical.

1. Welcome them to Alfie in one or two sentences.
2. Find out what is already in place. Run `./bootstrap.sh` if this folder is the cloned Home Repo
   and read its report (`onboard.sh` is the same walkthrough for a terminal; it waits for typed
   answers, so suggest the person runs it in their own terminal rather than running it yourself); check which skills and tool servers this session has. Report the four
   setup steps as a markdown checklist, [x] done or [ ] not yet, one sentence each, done items
   first.
3. Offer to start on the first unchecked step; on a yes, work through the rest in order. Do the
   steps you can run yourself. For the ones only the person can do (requesting access, browser
   sign-ins, `/mcp`, GPG keys), say exactly what to do and wait. Hold each step to its
   **Done when** line before moving on.
4. Once set up, go through Team Tips briefly, then offer the Get Started task.

Use only what this guide says; do not invent contacts, channels or steps. -->
