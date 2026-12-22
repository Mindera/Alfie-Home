import base64
import json
import socketserver
import threading
import unittest
from http.server import BaseHTTPRequestHandler

from jira_sync import Finding, Issue, Ticket, decide, jira_tickets, report, ticket_key

OPEN = Issue("Alfie-BFF#1", open=True)
IN_REVIEW = Issue("Alfie-BFF#2", open=True, in_review=True)
COMPLETED = Issue("Alfie-BFF#3", open=False, completed=True)
NOT_PLANNED = Issue("Alfie-BFF#4", open=False)

TO_DO = Ticket("To Do", "new", "Story")
REVIEW = Ticket("Review", "indeterminate", "Story")
DONE = Ticket("Done", "done", "Story")
EPIC = Ticket("In Progress", "indeterminate", "Epic")


class TicketKey(unittest.TestCase):
    def test_reads_the_key_from_every_form_in_use(self):
        link = "https://mindera.atlassian.net/browse"
        for body, key in {
            "Jira: AF-196\n\nText": "AF-196",
            f"Jira: [AF-196]({link}/AF-196)\r\n\r\nText": "AF-196",
            f"**Jira:** [ALFMOB-491]({link}/ALFMOB-491) (epic)": "ALFMOB-491",
            f"Jira: [ALFMOB-558]({link}/ALFMOB-558) (sub-task of ALFMOB-422)": "ALFMOB-558",
        }.items():
            self.assertEqual(ticket_key(body), key)

    def test_ignores_issues_with_no_ticket_of_their_own(self):
        for body in (None, "", "Fixes the bug from AF-196", "Text\n\nJira: AF-196",
                     "Jira: none yet (follow-up to AF-117)"):
            self.assertIsNone(ticket_key(body))


class Decide(unittest.TestCase):
    def test_moves_to_done_once_every_issue_is_completed(self):
        self.assertEqual(decide(TO_DO, [COMPLETED, COMPLETED]).move_to, "Done")
        self.assertIsNone(decide(TO_DO, [COMPLETED, OPEN]))

    def test_moves_to_review_when_a_pull_request_is_open(self):
        self.assertEqual(decide(TO_DO, [IN_REVIEW, OPEN]).move_to, "Review")
        self.assertIsNone(decide(REVIEW, [IN_REVIEW]))

    def test_leaves_a_person_to_close_epics_and_unplanned_work(self):
        self.assertIsNone(decide(EPIC, [COMPLETED]).move_to)
        self.assertIsNone(decide(TO_DO, [COMPLETED, NOT_PLANNED]).move_to)

    def test_never_moves_an_epic_to_review(self):
        self.assertIsNone(decide(EPIC, [IN_REVIEW]))

    def test_flags_but_never_reopens_a_done_ticket(self):
        self.assertEqual(decide(DONE, [COMPLETED, OPEN]),
                         Finding(None, "1 of 2 GitHub issues still open"))
        self.assertIsNone(decide(DONE, [COMPLETED, NOT_PLANNED]))

    def test_flags_a_ticket_jira_does_not_return(self):
        self.assertIsNone(decide(None, [OPEN]).move_to)


class Report(unittest.TestCase):
    ISSUES = {"AF-10": [COMPLETED], "AF-9": [OPEN], "AF-8": [OPEN]}
    TICKETS = {"AF-10": TO_DO, "AF-9": DONE, "AF-8": TO_DO}

    def test_counts_and_lists_only_the_tickets_that_disagree(self):
        text = report(self.ISSUES, self.TICKETS)
        self.assertIn("3 tickets checked, 1 match GitHub", text)
        self.assertIn("| AF-10 | To Do | Done |", text)
        self.assertNotIn("AF-8", text)

    def test_names_github_issues_only_when_asked(self):
        self.assertNotIn("Alfie-BFF", report(self.ISSUES, self.TICKETS))
        self.assertIn("Alfie-BFF#3 (closed)", report(self.ISSUES, self.TICKETS, details=True))


class JiraTickets(unittest.TestCase):
    def setUp(self):
        test = self
        self.calls, self.status, self.errors = [], 200, []

        class Jira(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.calls.append((self.path, self.headers["Authorization"], body))
                self.send_response(test.status)
                self.end_headers()
                self.wfile.write(json.dumps({"issueErrors": test.errors, "issues": [
                    {"key": key, "fields": {"issuetype": {"name": "Story"}, "status": {
                        "name": "To Do", "statusCategory": {"key": "new"}}}}
                    for key in body["issueIdsOrKeys"] if key != "AF-174"]}).encode())

            def log_message(self, *args):
                pass

        self.server = socketserver.TCPServer(("127.0.0.1", 0), Jira)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def fetch(self, keys):
        return jira_tickets(keys, f"http://127.0.0.1:{self.server.server_address[1]}", "bot@example.com", "secret")

    def test_asks_in_batches_and_leaves_out_missing_tickets(self):
        found = self.fetch([f"AF-{n}" for n in range(100, 250)])
        self.assertEqual([len(body["issueIdsOrKeys"]) for _, _, body in self.calls], [100, 50])
        self.assertEqual(len(found), 149)
        self.assertEqual(found["AF-100"], TO_DO)
        path, auth, _ = self.calls[0]
        self.assertEqual(path, "/rest/api/3/issue/bulkfetch")
        self.assertEqual(base64.b64decode(auth.split()[1]), b"bot@example.com:secret")

    def test_stops_when_jira_refuses_or_only_partly_answers(self):
        self.errors = [{"id": "1", "errorMessage": "try again"}]
        with self.assertRaisesRegex(RuntimeError, "could not return 1 tickets"):
            self.fetch(["AF-1"])
        self.status = 401
        with self.assertRaisesRegex(RuntimeError, "Jira answered 401"):
            self.fetch(["AF-1"])


if __name__ == "__main__":
    unittest.main()
