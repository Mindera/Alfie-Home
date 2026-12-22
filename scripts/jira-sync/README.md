# Jira sync report

Compares each Jira ticket with the GitHub issues that name it on their opening `Jira:` line, across
Home, iOS, Android, BFF and Web, and reports the tickets whose status is out of date.

**Report only.** It never writes to Jira. The `Jira sync report` workflow runs it at 06:00 UTC on
weekdays, or from the Actions tab, and puts the result in the run's summary.

## Rules

| GitHub | Jira ticket | Report says |
| --- | --- | --- |
| Every issue closed as completed | Not Done | Would become Done |
| An open issue has a pull request that closes it, open and not a draft | Before Review | Would become Review |
| Every issue closed, some as not planned or duplicate | Not Done | Needs a person |
| Every issue closed | Epic, not Done | Needs a person |
| Some issues still open | Done | Needs a person |
| Any | Not found in Jira | Needs a person |

## Setup

A Home admin adds three repository secrets:

| Secret | Value |
| --- | --- |
| `JIRA_SYNC_GITHUB_TOKEN` | Fine-grained token for the five repos, with read access to Issues and Pull requests |
| `JIRA_SYNC_EMAIL` | The Atlassian account the Jira token belongs to, ideally a bot |
| `JIRA_SYNC_API_TOKEN` | That account's Jira API token, with only the `read:jira-work` scope |

Atlassian tokens last a year at most. Until all three are set, the workflow warns and skips the report.

## Run it locally

It reads GitHub through your own `gh` login.

```bash
JIRA_EMAIL=you@mindera.com JIRA_API_TOKEN=... python3 scripts/jira-sync/jira_sync.py --details
python3 -m unittest discover -s scripts/jira-sync
```

`--details` also lists the GitHub issues. Don't use it anywhere public: BFF and Web are private.
