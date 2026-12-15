# Alfie Home

The Home Repo for the Alfie project. Start every agent session here. Each Alfie repo is its own git
clone inside this folder, ignored by this repo's git.

## Repos

- Alfie-iOS (native iOS storefront app, SwiftUI): `./Alfie-iOS`. Clone from `git@github.com:Mindera/Alfie-iOS.git` if missing.
- Alfie-Android (native Android storefront app): `./Alfie-Android`. Clone from `git@github.com:Mindera/Alfie-Android.git` if missing.
- Alfie-BFF (NestJS GraphQL backend-for-frontend the apps call): `./Alfie-BFF`. Clone from `git@github.com:Mindera/Alfie-BFF.git` if missing.
- Alfie-Web (Next.js web front-end accelerator): `./Alfie-Web`. Clone from `git@github.com:Mindera/Alfie-Web.git` if missing.
- Alfie-Mobile-Design-Tokens (design tokens exported from Figma, consumed by every front end): `./Alfie-Mobile-Design-Tokens`. Clone from `git@github.com:Mindera/Alfie-Mobile-Design-Tokens.git` if missing.
- Alfie-match (iOS code signing files in fastlane match storage, used to sign and deliver Alfie-iOS, not application code): `./Alfie-match`. Clone from `git@github.com:Mindera/Alfie-match.git` if missing.

`./bootstrap.sh` clones every repo in this list that is missing.

Before working in a repo, read its `AGENTS.md`, or its `README.md` where it has none.

To change a repo, create a branch worktree inside it and edit there, never in its main checkout:
`git -C <repo> worktree add .claude/worktrees/<name> -b <branch>`.

## Shared setup

The team's skills are in `.agents/skills/` (`.claude/skills` links there for Claude Code). The
Figma and Atlassian tool servers are in `.mcp.json`, with copies in each agent's own format:
`.cursor/mcp.json`, `.codex/config.toml` and `.gemini/settings.json`.

## Onboarding

A teammate setting up their machine, or asking how the team works with the agent: follow
`ONBOARDING.md`.

## Agent skills

### Issue tracker

An issue lives in the repo it changes: follow that child repo's `docs/agents/issue-tracker.md`. Home-Repo-only work goes to GitHub Issues on `Mindera/Alfie-Home`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Multi-context: `GLOSSARY-MAP.md` at the repo root points at one `GLOSSARY.md` per context. See `docs/agents/domain.md`.
