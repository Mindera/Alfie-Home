"""A local GitHub for the board script's tests, loaded with a saved copy of a real board.

The real `gh` talks to it: GH_HOST=github.localhost makes gh use plain HTTP, and the
http_unix_socket setting sends that HTTP to this server.
"""
import io
import json
import os
import re
import shutil
import socketserver
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl, urlsplit

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "alfie-home-19.json")
SKILL_DIR = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "..", ".agents", "skills", "grill-async"))
NOW = "2027-01-05T09:00:00Z"
HOME = "Mindera/Alfie-Home"
ISSUE_COMMENT = "https://github.com/Mindera/Alfie-Home/issues/39#issuecomment-1"
NEW_BOARD = "https://github.com/Mindera/Alfie-Home/discussions/77"
MAIN_FOLDER = "main:.agents/skills/grill-async"
TRANSCRIPT_ARTIFACT = "grill-async-transcript"
FOLDER_QUERY_LEVELS = 2


def skill_folder():
    files = {}
    for folder, _, names in os.walk(SKILL_DIR):
        for name in names:
            path = os.path.join(folder, name)
            with open(path) as file:
                files[os.path.relpath(path, SKILL_DIR)] = file.read()
    return files


def tree(files, levels=FOLDER_QUERY_LEVELS):
    entries = {}
    for path, text in files.items():
        name, _, rest = path.partition("/")
        if rest:
            entries.setdefault(name, {})[rest] = text
        else:
            entries[name] = text
    if not levels:
        return {}
    return {"entries": [{"name": name, "type": "tree", "object": tree(of, levels - 1)} if isinstance(of, dict)
                        else {"name": name, "type": "blob", "object": {"text": of}}
                        for name, of in entries.items()]}


def folder(files, expression):
    inside = expression.partition(MAIN_FOLDER)[2].strip("/")
    prefix = inside and inside + "/"
    return tree({path[len(prefix):]: text for path, text in files.items() if path.startswith(prefix)})


def thumbs(*logins, at=NOW):
    return {"pageInfo": {"hasNextPage": False},
            "nodes": [{"createdAt": at, "user": {"login": login}} for login in logins]}


class GitHub:
    def __init__(self):
        with open(FIXTURE) as fixture:
            saved = json.load(fixture)["data"]
        self.viewer = saved["viewer"]["login"]
        self.repository = saved["repository"]
        self.board = self.repository["discussion"]
        self.permissions = {}
        self.ssh_keys = {}
        self.artifacts = {}
        self.collaborators_unlisted = False
        self.keys_unlisted = set()
        self.downloads_fail = False
        self.page_size = None
        self.artifacts_unlisted = False
        self.rest_calls = []
        self.issue_comments = []
        self.issues = {}
        self.recent_discussions = []
        self.boards = {}
        self.discussions_off = set()
        self.searched = []
        self.unlisted = set()
        self.other_requests = []
        self.writes = []
        self.requests = 0
        self.skill_checks = []
        self.fail_next_write = None
        self.reads_fail = False
        self.reads_fail_after_a_write = False
        self.issue_comments_unlisted = False
        self.skill_files = skill_folder()
        self.skill_check_fails = False
        self._ids = 0
        self.clock = NOW

        self.dir = tempfile.mkdtemp(prefix="gh", dir="/tmp")
        with open(os.path.join(self.dir, "config.yml"), "w") as config:
            config.write(f"http_unix_socket: {self.dir}/sock\n")
        self.env = {"PATH": os.environ["PATH"], "HOME": self.dir, "GH_CONFIG_DIR": self.dir,
                    "GH_HOST": "github.localhost", "GH_TOKEN": "none", "GH_ENTERPRISE_TOKEN": "none",
                    "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"}
        self.server = socketserver.UnixStreamServer(f"{self.dir}/sock", self._handler())
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def unreachable(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            os.remove(f"{self.dir}/sock")
            self.server = None

    def stop(self):
        self.unreachable()
        shutil.rmtree(self.dir, ignore_errors=True)

    @property
    def threads(self):
        return self.board["comments"]["nodes"]

    def thread(self, number):
        return next(t for t in self.threads if t["body"].startswith(f"🤖 ❓ **Q{number}**"))

    def open_board(self):
        self.board["closed"], self.board["stateReason"] = False, None

    def comment(self, body, login=None, association="MEMBER", at=None, under=None):
        self._ids += 1
        node = {"id": f"DC_new{self._ids}", "body": body, "createdAt": at or self.clock,
                "url": f"{self.board['url']}#discussioncomment-new{self._ids}",
                "author": {"login": login or self.viewer}, "authorAssociation": association,
                "reactions": thumbs()}
        if under is None:
            node["replies"] = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": []}
            self.threads.append(node)
        else:
            under["replies"]["nodes"].append(node)
        return node

    def earlier_board(self, repo, number, source, closed_as=None, comments=()):
        url = f"https://github.com/{repo}/discussions/{number}"
        self.boards.setdefault(repo, []).append({
            "url": url, "closed": closed_as is not None, "stateReason": closed_as,
            "body": f"> 🤖 Async grilling session, run with `/grill-async`. Started by @{self.viewer}."
                    f" Source ticket: {source}\n\n## Topic\n\nAn earlier session.",
            "comments": {"nodes": [{"body": body, "authorAssociation": "MEMBER"} for body in comments]}})
        return url

    def issue(self, repo, number, title="A ticket", labels=(), body="", parent=None):
        self.issues[f"{repo}#{number}"] = {
            "number": number, "title": title, "state": "open", "body": body, "parent": parent,
            "labels": [{"name": name} for name in labels], "html_url": f"https://github.com/{repo}/issues/{number}"}

    def artifact(self, repo, run, folder=None, name=TRANSCRIPT_ARTIFACT, expired=False):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as packed:
            for file in sorted(os.listdir(folder)) if folder else ():
                packed.write(os.path.join(folder, file), file)
        number = len(self.artifacts) + 1
        self.artifacts[number] = {
            "id": number, "name": name, "run": f"{repo}/{run}", "expired": expired, "zip": archive.getvalue(),
            "archive_download_url": f"http://api.github.localhost/repos/{repo}/actions/artifacts/{number}/zip"}

    def ask(self, number, title="A new question", at=NOW):
        return self.comment(f"🤖 ❓ **Q{number}** - **{title}**: which way?\n\n➡️ The first way.", at=at)

    def backed(self, question, *logins):
        for login in logins:
            self.comment("Yes", login=login, under=question)

    def whole(self, thread):
        return [thread, *thread["replies"]["nodes"]]

    def hide(self, thread, reason="RESOLVED"):
        for node in self.whole(thread):
            node.update(isMinimized=True, minimizedReason=reason)

    def hidden_as(self, thread):
        return [node.get("minimizedReason") if node.get("isMinimized") else None for node in self.whole(thread)]

    def posts(self):
        return [w for w in self.writes if w["write"] in ("question", "reply")]

    def _page(self, nodes, size, after):
        start = int(after) if after else 0
        end = start + size
        return {"pageInfo": {"hasNextPage": end < len(nodes), "endCursor": str(end)},
                "nodes": nodes[start:end]}

    def _thread_page(self, thread, size, after=None):
        return {**thread, "replies": self._page(thread["replies"]["nodes"], size, after)}

    def _graphql(self, query, variables):
        size = lambda field: int(re.search(field + r"\(first:(\d+)", query).group(1))
        if "addDiscussionComment" in query:
            parent = variables.get("replyToId")
            under = next(t for t in self.threads if t["id"] == parent) if parent else None
            return self._write({"write": "reply" if parent else "question", "under": parent,
                                "body": variables["body"]},
                               lambda: self.comment(variables["body"], under=under),
                               lambda node: {"addDiscussionComment": {"comment": node}})
        if "minimizeComment" in query:
            hide = "unminimizeComment" not in query
            node = next(n for t in self.threads for n in self.whole(t) if n["id"] == variables["subjectId"])
            return self._write({"write": "hide" if hide else "unhide", **variables},
                               lambda: node.update(isMinimized=hide, minimizedReason=variables.get("classifier")),
                               lambda _: {"minimizeComment": {"minimizedComment": {"isMinimized": True}}} if hide
                               else {"unminimizeComment": {"unminimizedComment": {"isMinimized": False}}})
        if "updateDiscussion" in query:
            return self._write({"write": "body", "body": variables["body"]},
                               lambda: self.board.update(body=variables["body"], lastEditedAt=self.clock),
                               lambda _: {"updateDiscussion": {"discussion": {"id": self.board["id"]}}})
        if "closeDiscussion" in query:
            reason = re.search(r"reason:(\w+)", query).group(1)
            return self._write({"write": "close", "reason": reason},
                               lambda: self.board.update(closed=True, stateReason=reason),
                               lambda _: {"closeDiscussion": {"discussion": {"closed": True}}})
        if "createDiscussion" in query:
            created = {"id": "D_new", "number": 77, "title": variables["title"], "body": variables["body"],
                       "url": NEW_BOARD}
            return self._write({"write": "board", **variables},
                               lambda: self._add_board(created, variables["repositoryId"]),
                               lambda _: {"createDiscussion": {"discussion": created}})
        if "object(expression:" in query:
            if self.skill_check_fails:
                return None
            self.skill_checks.append(variables)
            return {"repository": {"object": folder(self.skill_files, variables["expression"])}}
        if self.reads_fail:
            return None
        if "node(id:" in query:
            thread = next(t for t in self.threads if t["id"] == variables["id"])
            return {"node": self._thread_page(thread, size("replies"), variables.get("endCursor"))}
        if "discussion(number:" in query:
            page = self._page(self.threads, size("comments"), variables.get("endCursor"))
            page["nodes"] = [self._thread_page(t, size("replies")) for t in page["nodes"]]
            return {"viewer": {"login": self.viewer},
                    "repository": {"discussion": {**self.board, "comments": page}}}
        repo = f"{variables.get('owner')}/{variables.get('repo')}"
        if "discussions(first:100" in query:
            if repo in self.unlisted:
                return None
            self.searched.append(repo)
            return {"repository": {"discussions": {"pageInfo": {"hasNextPage": False, "endCursor": None},
                                                   "nodes": self.boards.get(repo, [])}}}
        if "discussionCategories" in query:
            return {"viewer": {"login": self.viewer},
                    "repository": {**self.repository, "discussion": None,
                                   "id": self.repository["id"] if repo == HOME else f"R_{repo}",
                                   "hasDiscussionsEnabled": self.repository["hasDiscussionsEnabled"]
                                   and repo not in self.discussions_off,
                                   "discussions": {"nodes": self.recent_discussions}}}
        return {"viewer": {"login": self.viewer}}

    def _add_board(self, created, repository_id):
        repo = HOME if repository_id == self.repository["id"] else repository_id[len("R_"):]
        self.recent_discussions.insert(0, created)
        self.boards.setdefault(repo, []).append({**created, "closed": False, "stateReason": None,
                                                 "comments": {"nodes": []}})

    def _write(self, record, apply, answer):
        if isinstance(self.fail_next_write, list):
            failure = self.fail_next_write.pop(0) if self.fail_next_write else None
        else:
            failure, self.fail_next_write = self.fail_next_write, None
        self.reads_fail = self.reads_fail or self.reads_fail_after_a_write
        if failure == "lost":
            return None
        self.writes.append(record)
        result = apply()
        return None if failure == "landed" else answer(result)

    def _rest_page(self, path, rows):
        if not self.page_size or not isinstance(rows, list):
            return rows, None
        page = int(dict(parse_qsl(urlsplit(path).query)).get("page", 1))
        more = len(rows) > page * self.page_size
        link = more and f'<http://api.github.localhost{path.split("?")[0]}?page={page + 1}>; rel="next"'
        return rows[(page - 1) * self.page_size:page * self.page_size], link or None

    def _rest(self, method, path, payload):
        path = path.split("?")[0] if method == "GET" else path
        self.rest_calls.append((method, path))
        if re.fullmatch(r"/repos/[^/]+/[^/]+/collaborators", path):
            if self.collaborators_unlisted:
                return None
            return [{"login": login, "permissions": {"admin": level == "admin", "push": level in ("admin", "write"),
                                                     "pull": True}}
                    for login, level in self.permissions.items()]
        keys = re.fullmatch(r"/users/([^/]+)/keys", path)
        if keys and keys.group(1) in self.keys_unlisted:
            return None
        if keys:
            return [{"id": i, "key": key} for i, key in enumerate(self.ssh_keys.get(keys.group(1), []))]
        run = re.fullmatch(r"/repos/([^/]+/[^/]+)/actions/runs/(\d+)/artifacts", path)
        if run and self.artifacts_unlisted:
            return None
        if run:
            found = [{k: v for k, v in a.items() if k not in ("zip", "run")}
                     for a in self.artifacts.values() if a["run"] == "/".join(run.groups())]
            return {"total_count": len(found), "artifacts": found}
        archive = re.fullmatch(r"/repos/[^/]+/[^/]+/actions/artifacts/(\d+)/zip", path)
        if archive and self.downloads_fail:
            return None
        if archive:
            return self.artifacts[int(archive.group(1))]["zip"]
        permission = re.fullmatch(r"/repos/[^/]+/[^/]+/collaborators/([^/]+)/permission", path)
        if permission:
            level = self.permissions.get(permission.group(1), "none")
            return level and {"permission": level}
        comments = re.fullmatch(r"/repos/([^/]+/[^/]+)/issues/(\d+)/comments", path.split("?")[0])
        if comments and method == "GET" and self.issue_comments_unlisted:
            return None
        if comments and method == "GET":
            return [c for c in self.issue_comments if c["issue"] == "#".join(comments.groups())]
        if comments:
            return self._write({"write": "issue comment", "issue": "#".join(comments.groups()),
                                "body": payload["body"]},
                               lambda: self.issue_comments.append({**self.writes[-1], "html_url": ISSUE_COMMENT}),
                               lambda _: {"html_url": ISSUE_COMMENT})
        issue = re.fullmatch(r"/repos/([^/]+/[^/]+)/issues/(\d+)(/parent)?", path)
        if issue:
            repo, number, parent = issue.groups()
            if f"{repo}#{number}" not in self.issues:
                self.issue(repo, int(number))
            found = self.issues[f"{repo}#{number}"]
            if method == "GET":
                return self.issues.get(f"{repo}#{found['parent']}") if parent else found
            if method == "PATCH" and not parent:
                return self._write({"write": "issue edit", "issue": f"{repo}#{number}", **payload},
                                   lambda: found.update(payload), lambda _: found)
        self.other_requests.append(f"{method} {path}")
        return None

    def _handler(github):
        class Handler(BaseHTTPRequestHandler):
            def answer(self, payload=None):
                length = int(self.headers.get("Content-Length") or 0)
                request = json.loads(self.rfile.read(length)) if length else {}
                github.requests += 1
                if self.path == "/graphql":
                    data = github._graphql(request["query"], request.get("variables") or {})
                    data = data and {"data": data}
                    link = None
                else:
                    data, link = github._rest_page(self.path, github._rest(self.command, self.path, request))
                packed = isinstance(data, bytes)
                body = data if packed else json.dumps(
                    data if data is not None else {"message": "Something went wrong"}).encode()
                self.send_response(200 if data is not None else 502)
                self.send_header("Content-Type", "application/zip" if packed else "application/json")
                self.send_header("Content-Length", str(len(body)))
                if link:
                    self.send_header("Link", link)
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PATCH = answer

            def address_string(self):
                return "local"

            def log_message(self, *args):
                pass

        return Handler
