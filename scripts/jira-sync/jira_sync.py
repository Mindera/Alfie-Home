#!/usr/bin/env python3
"""Report where Jira tickets disagree with the GitHub issues that reference them.

Report only: nothing here writes to Jira or GitHub. README.md has the rules and the setup.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass

REPOS = ["Alfie-Home", "Alfie-iOS", "Alfie-Android", "Alfie-BFF", "Alfie-Web"]
# Atlassian's gateway, which API tokens with scopes must go through. The id is the Mindera site.
JIRA_URL = "https://api.atlassian.com/ex/jira/d1f0340d-c33e-48c9-b29a-f13d9b14e217"
JIRA_BATCH = 100

JIRA_LINE = re.compile(r"\**Jira\**:")
KEY = re.compile(r"\b(?:ALFMOB|AF)-\d+\b")

ISSUES_QUERY = """
query($name: String!, $endCursor: String) {
  repository(owner: "Mindera", name: $name) {
    issues(first: 100, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number state stateReason body
        closedByPullRequestsReferences(first: 20) { nodes { state isDraft } }
      }
    }
  }
}"""


@dataclass(frozen=True)
class Issue:
    ref: str
    open: bool
    completed: bool = False  # closed as completed, not as "not planned" or a duplicate
    in_review: bool = False  # a pull request that closes it is open and not a draft


@dataclass(frozen=True)
class Ticket:
    status: str
    category: str  # Jira's status category: new, indeterminate or done
    type: str


@dataclass(frozen=True)
class Finding:
    move_to: str | None  # None: a person decides
    why: str


def ticket_key(body):
    """The ticket an issue belongs to: the first key on a `Jira:` line that opens the body."""
    first_line = (body or "").strip().split("\n", 1)[0]
    if not JIRA_LINE.match(first_line) or "none yet" in first_line:
        return None
    key = KEY.search(first_line)
    return key.group(0) if key else None


def decide(ticket, issues):
    """What should happen to a ticket, or None when it already matches its issues."""
    if ticket is None:
        return Finding(None, "not found in Jira: deleted, moved or not visible to this account")
    still_open = sum(i.open for i in issues)
    if ticket.category == "done":
        if still_open:
            return Finding(None, f"{still_open} of {len(issues)} GitHub issues still open")
        return None
    if not still_open:
        if ticket.type == "Epic":
            return Finding(None, "every GitHub issue is closed, but epics are closed by a person")
        if not all(i.completed for i in issues):
            return Finding(None, "every GitHub issue is closed, but not all as completed")
        return Finding("Done", f"all GitHub issues completed ({len(issues)})")
    if ticket.type != "Epic" and ticket.status != "Review" and any(i.in_review for i in issues):
        return Finding("Review", "a pull request is open for review")
    return None


def github_issues():
    """Every issue that names a ticket, grouped by ticket key."""
    by_key = defaultdict(list)
    for repo in REPOS:
        out = subprocess.run(
            ["gh", "api", "graphql", "--paginate", "-f", f"name={repo}", "-f", f"query={ISSUES_QUERY}",
             "--jq", ".data.repository.issues.nodes[]"],
            capture_output=True, text=True)
        # A repo that can't be read must stop the run: its open issues would look like no issues.
        if out.returncode != 0:
            raise RuntimeError(f"could not read the issues of {repo}")
        for node in map(json.loads, out.stdout.splitlines()):
            key = ticket_key(node["body"])
            if key:
                prs = node["closedByPullRequestsReferences"]["nodes"]
                by_key[key].append(Issue(
                    ref=f"{repo}#{node['number']}",
                    open=node["state"] == "OPEN",
                    completed=node["stateReason"] == "COMPLETED",
                    in_review=any(p["state"] == "OPEN" and not p["isDraft"] for p in prs)))
    return dict(by_key)


def jira_tickets(keys, url, email, token):
    """The tickets Jira returned, by key. One that doesn't exist or isn't visible is left out."""
    auth = base64.b64encode(f"{email}:{token}".encode()).decode()
    found = {}
    for start in range(0, len(keys), JIRA_BATCH):
        request = urllib.request.Request(
            f"{url}/rest/api/3/issue/bulkfetch",
            data=json.dumps({"issueIdsOrKeys": keys[start:start + JIRA_BATCH],
                             "fields": ["status", "issuetype"]}).encode(),
            headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json",
                     "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                page = json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            raise RuntimeError(f"Jira answered {error.code}") from None
        except urllib.error.URLError as error:
            raise RuntimeError(f"could not reach Jira: {error.reason}") from None
        # These are failures to retry, not missing tickets, so don't report them as missing.
        if page.get("issueErrors"):
            raise RuntimeError(f"Jira could not return {len(page['issueErrors'])} tickets")
        for issue in page["issues"]:
            status = issue["fields"]["status"]
            found[issue["key"]] = Ticket(status["name"], status["statusCategory"]["key"],
                                         issue["fields"]["issuetype"]["name"])
    return found


def report(issues_by_key, tickets, details=False):
    """Markdown. Without details it names no GitHub issue: the workflow's log is public."""
    rows = {"move": [], "check": []}
    for key in sorted(issues_by_key, key=lambda k: (k.split("-")[0], int(k.split("-")[1]))):
        issues, ticket = issues_by_key[key], tickets.get(key)
        finding = decide(ticket, issues)
        if not finding:
            continue
        cells = [key, ticket.status if ticket else "?"]
        if finding.move_to:
            cells.append(finding.move_to)
        cells.append(finding.why)
        if details:
            cells.append(", ".join(f"{i.ref} ({'open' if i.open else 'closed'})" for i in issues))
        rows["move" if finding.move_to else "check"].append("| " + " | ".join(cells) + " |")

    def table(title, header, body):
        header = header + (["GitHub issues"] if details else [])
        if not body:
            return [f"### {title}", "", "None.", ""]
        return [f"### {title}", "", "| " + " | ".join(header) + " |",
                "|" + " --- |" * len(header), *body, ""]

    flagged = len(rows["move"]) + len(rows["check"])
    return "\n".join([
        "## Jira sync report", "",
        f"{len(issues_by_key)} tickets checked, {len(issues_by_key) - flagged} match GitHub. "
        "Report only: nothing was changed.", "",
        *table("Would move", ["Ticket", "Now", "Would become", "Why"], rows["move"]),
        *table("Needs a person", ["Ticket", "Now", "Why"], rows["check"])])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--details", action="store_true",
                        help="list the GitHub issues too; not for public logs, two repos are private")
    parser.add_argument("--tickets", metavar="FILE",
                        help='read tickets from JSON, {"AF-1": ["To Do", "new", "Story"]}, not from Jira')
    args = parser.parse_args()
    issues_by_key = github_issues()
    if args.tickets:
        with open(args.tickets) as file:
            tickets = {key: Ticket(*value) for key, value in json.load(file).items()}
    else:
        tickets = jira_tickets(sorted(issues_by_key), os.environ.get("JIRA_URL") or JIRA_URL,
                               os.environ["JIRA_EMAIL"], os.environ["JIRA_API_TOKEN"])
    print(report(issues_by_key, tickets, args.details))


if __name__ == "__main__":
    try:
        main()
    except KeyError as error:
        sys.exit(f"error: {error} is not set")
    except RuntimeError as error:
        sys.exit(f"error: {error}")
