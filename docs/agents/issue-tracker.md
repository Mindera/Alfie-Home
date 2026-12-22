# Issue tracker: routed to the repo the work changes

The Home Repo holds no product code, so most issues do not belong to it. Decide where an issue
lives before any tracker operation.

## Routing

1. **Work that changes a child repo** (`Alfie-iOS`, `Alfie-Android`, `Alfie-BFF`, `Alfie-Web`):
   the issue lives in that repo. Read `<repo>/docs/agents/issue-tracker.md` and follow it in full,
   including its Jira project, branch naming and closing rules. Run `gh` with `-R Mindera/<repo>`
   or from inside the clone; from the Home Repo root `gh` targets `Mindera/Alfie-Home`.
2. **Work that changes several child repos**: one issue per repo, each following its own repo's
   rules. Link them by putting `Related: Mindera/<repo>#<n>` in each body.
3. **Work in `Alfie-Mobile-Design-Tokens`**: it has no `docs/agents/issue-tracker.md`. Use plain
   GitHub issues on `Mindera/Alfie-Mobile-Design-Tokens` with the conventions below.
4. **Work that changes only the Home Repo** (`bootstrap.sh`, `AGENTS.md`, `.agents/skills/`,
   `GLOSSARY-MAP.md`, `docs/agents/`): GitHub issues on `Mindera/Alfie-Home`.

If it is unclear which repo the work changes, ask before publishing.

The rest of this file covers rules 3 and 4: plain GitHub issues, using the `gh` CLI for all
operations. `<owner>/<repo>` below is `Mindera/Alfie-Home` or `Mindera/Alfie-Mobile-Design-Tokens`.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **Read an issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Make an issue a sub-issue of a parent**: `gh issue create --parent <parent> ...`, or `gh issue edit <parent> --add-sub-issue <child>` afterwards (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>` (database id, as in **Blocking** below). Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Blocking**: GitHub's **native issue dependencies**, the canonical, UI-visible representation. Add an edge with `gh issue create --blocked-by <n>,<n> ...` or `gh issue edit <child> --add-blocked-by <blocker>` (`gh` 2.94+). Older `gh`: `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, where `<blocker-db-id>` is the blocker's numeric **database id** (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, _not_ the `#number` or `node_id`). Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Count open blockers**: `gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by` (open blockers only; 0 means startable). `gh issue view <n> --json blockedBy` also lists closed blockers, so filter it: `--jq '[.blockedBy.nodes[] | select(.state == "OPEN")] | length'`.
- **Comment on an issue**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: post the explanation with `gh issue comment <number> --body "..."`, then `gh issue close <number>`. On an already-closed issue, `gh issue close --comment` drops the comment and still exits 0.

Before the first `gh issue create` of a session, check the target with
`gh repo view --json nameWithOwner` (or pass `-R`). File only into `Mindera/Alfie-*` repos.

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

When set to `yes`, PRs run through the same labels and states as issues, using the `gh pr` equivalents:

- **Read a PR**: `gh pr view <number>`, then `gh pr view <number> --comments` (off a TTY, `--comments` prints only the comments, not the body), and `gh pr diff <number>` for the diff.
- **List external PRs for triage**: `gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Comment / label / close**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either: resolve with `gh pr view 42` and fall back to `gh issue view 42`.

## When a skill says "publish to the issue tracker"

Apply **Routing** first. Under rules 1 and 2, publish as the child repo's `issue-tracker.md` says.
Under rules 3 and 4, create a GitHub issue. If a Jira ticket covers the work, start the body with a
link to it, never the bare key:

`Jira: [<key>](https://mindera.atlassian.net/browse/<key>)`

Link any other key on that line, such as a parent ticket, the same way. With no Jira ticket, leave
the line out.

## When a skill says "fetch the relevant ticket"

Apply **Routing** first. A Jira key (`ALFMOB-<id>`, `AF-<id>`) or a `Mindera/<repo>#<n>` reference
names its repo: fetch it as that repo's `issue-tracker.md` says. A bare `#<n>` with no repo named
is ambiguous from the Home Repo: ask which repo it belongs to. For rules 3 and 4, read it as in
**Read an issue** above.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets. A map and its
children live in one repo, chosen by **Routing**; in a child repo, that repo's `issue-tracker.md`
governs. For rules 3 and 4:

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (see **Make an issue a sub-issue of a parent**). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: see **Blocking** under Conventions.
- **Frontier query**: list the map's open children (`gh issue list --state open`, scoped to the map's sub-issues / task list), drop any with an open blocker (see **Count open blockers**, or an open issue in the `Blocked by` line) or an assignee; first in map order wins.
- **Claim**: `gh issue edit <n> --add-assignee @me`, the session's first write.
- **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer (gist + link) to the map's Decisions-so-far.
