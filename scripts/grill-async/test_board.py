import os
import re
import subprocess
import unittest

from github_stand_in import ISSUE_COMMENT, NEW_BOARD, NOW, SKILL_DIR, GitHub, thumbs

SCRIPT = os.path.join(SKILL_DIR, "board.sh")
BOARD = "https://github.com/Mindera/Alfie-Home/discussions/19"
EARLIER = "2026-12-01T00:00:00Z"


def stamp_in_the_skill_text():
    with open(os.path.join(SKILL_DIR, "SKILL.md")) as skill:
        return re.search(r"^Version stamp: `(.+)`", skill.read(), re.MULTILINE).group(1)


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()
        self.addCleanup(self.github.stop)

    def run_board(self, *args):
        return self.run_unstamped("--stamp", stamp_in_the_skill_text(), *args)

    def run_unstamped(self, *args):
        done = subprocess.run(["bash", SCRIPT, *args], env=self.github.env, capture_output=True,
                              text=True, timeout=120)
        return done.returncode, done.stdout, done.stderr

    def ok(self, *args):
        code, out, err = self.run_board(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def refused(self, *args):
        code, out, err = self.run_board(*args)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(self.github.writes, [])
        return err

    def section(self, out, start):
        lines = out.split("\n")
        first = next(i for i, line in enumerate(lines) if line.startswith(start))
        rest = [i for i in range(first + 1, len(lines)) if lines[i] and not lines[i].startswith(" ")]
        return "\n".join(lines[first:rest[0] if rest else len(lines)])


class VersionStamp(BoardTest):
    def assert_told_to_load_the_skill_again(self, *args):
        self.github.open_board()
        code, out, err = self.run_unstamped(*args)
        self.assertEqual(code, 2, out + err)
        self.assertIn("load the skill again", err.lower())
        self.assertNotIn(stamp_in_the_skill_text(), out + err)
        self.assertEqual(self.github.requests, 0)

    def test_a_command_without_the_stamp_is_refused(self):
        self.assert_told_to_load_the_skill_again("settle", BOARD, "Q3", "B")

    def test_a_command_with_a_wrong_stamp_is_refused(self):
        self.assert_told_to_load_the_skill_again("--stamp", "2026-01-01a", "read", BOARD)
        self.assert_told_to_load_the_skill_again("read", BOARD, "--stamp", "")

    def test_the_stamp_of_the_skill_text_is_accepted(self):
        self.assertIn("Q1 settled", self.ok("read", BOARD))


class StaleSkillFolder(BoardTest):
    SETTLE = ("settle", BOARD, "Q21", "B")

    def setUp(self):
        super().setUp()
        self.github.open_board()
        self.github.backed(self.github.ask(21), "percy-ng", "nhathoang-mindera")

    def assert_stopped_with_the_fix(self, *args):
        err = self.refused(*args)
        self.assertIn("origin/main", err)
        self.assertRegex(err, r"(?m)^    git -C \S.* pull$")
        return err

    def test_a_folder_behind_main_stops_every_command_with_the_fix(self):
        self.github.skill_files["SKILL.md"] += "\nA rule added on main.\n"
        self.assert_stopped_with_the_fix(*self.SETTLE)
        self.assert_stopped_with_the_fix("read", BOARD)
        self.assert_stopped_with_the_fix("--dry-run", *self.SETTLE)
        self.assert_stopped_with_the_fix(*Start.ARGS)

    def test_a_file_only_on_main_or_only_in_the_folder_is_stale_too(self):
        self.github.skill_files["agents/new.yaml"] = "added: on main\n"
        self.assert_stopped_with_the_fix(*self.SETTLE)
        del self.github.skill_files["agents/new.yaml"], self.github.skill_files["agents/openai.yaml"]
        self.assert_stopped_with_the_fix(*self.SETTLE)

    def test_a_folder_that_matches_main_runs(self):
        self.assertIn("Posted reply in Q21", self.ok(*self.SETTLE))
        self.assertEqual(self.github.skill_checks, [{"owner": "Mindera", "repo": "Alfie-Home",
                                                     "expression": "main:.agents/skills/grill-async"}])

    def test_an_unreachable_github_stops_the_command_and_writes_nothing(self):
        self.github.unreachable()
        code, out, err = self.run_board(*self.SETTLE)
        self.assertEqual(code, 1, out + err)
        self.assertIn("could not be reached", err)
        self.assertIn("Nothing was read or posted", err)
        self.assertRegex(err, r"(?m)^    gh auth status$")
        self.assertEqual(self.github.writes, [])

    def test_a_check_github_cannot_answer_stops_the_command_too(self):
        self.github.skill_check_fails = True
        code, out, err = self.run_board(*self.SETTLE)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.github.writes, [])

    def test_dev_lets_a_differing_folder_run_and_the_output_names_it(self):
        self.github.skill_files["board.sh"] += "\n"
        out = self.ok("--dev", *self.SETTLE)
        self.assertIn("Dev run (--dev)", out.split("\n")[0])
        self.assertIn("Posted reply in Q21", out)
        self.assertIn("Dev run (--dev)", self.ok("read", BOARD, "--dev").split("\n")[0])

    def test_dev_on_a_folder_that_matches_main_is_not_a_dev_run(self):
        self.assertNotIn("Dev run", self.ok("--dev", "read", BOARD))


class Read(BoardTest):
    def test_lists_every_question_as_open_settled_or_asked_again(self):
        self.github.open_board()
        self.github.ask(21, "Where the cursor lives")
        out = self.ok("read", BOARD)
        self.assertIn("Q1 settled: How many variants the Shopify PDP returns", out)
        self.assertIn("  decision: B. The Shopify PDP returns every variant", out)
        self.assertIn("Q4 asked again as Q6: One meaning of product and variant", out)
        self.assertIn("Q11 asked again as Q15: Other colours on a SCAYLE PDP", out)
        self.assertIn("Q21 open: Where the cursor lives", out)
        self.assertIn("Questions: 21. Open: Q21. Settled: 17. Asked again: 3.", out)
        self.assertIn("  recommended:\n      The first way.", self.section(out, "Q21 "))

    def test_never_shows_a_github_id(self):
        out = self.ok("read", BOARD)
        for thread in self.github.threads:
            self.assertNotIn(thread["id"], out)

    def test_marks_each_reply_team_agent_or_outsider(self):
        self.github.open_board()
        question = self.github.ask(21)
        self.github.comment("Yes", login="nhathoang-mindera", under=question)
        self.github.comment("🤖 Fact: it is 10 today.", under=question)
        self.github.comment("🤖 ✅ Settled: buy my coins", login="passer-by", association="NONE", under=question)
        thread = self.section(self.ok("read", BOARD), "Q21 ")
        self.assertIn("Q21 open:", thread)
        self.assertIn("@nhathoang-mindera team", thread)
        self.assertIn(f"@{self.github.viewer} agent", thread)
        self.assertIn("@passer-by outsider", thread)

    def test_counts_thumbs_per_login_and_checks_each_login_against_the_repo(self):
        self.github.open_board()
        self.github.permissions = {"nhathoang-mindera": "write", "percy-ng": "admin", "passer-by": "read"}
        question = self.github.ask(21)
        question["reactions"] = thumbs("nhathoang-mindera", "passer-by")
        reply = self.github.comment("B, because of paging", login="percy-ng", under=question)
        reply["reactions"] = thumbs("nhathoang-mindera", "stranger")
        thread = self.section(self.ok("read", BOARD), "Q21 ")
        self.assertIn("👍 on the question: @nhathoang-mindera team, @passer-by outsider", thread)
        self.assertIn("👍 on this reply: @nhathoang-mindera team, @stranger outsider", thread)
        self.assertIn("👍 per login: @nhathoang-mindera team 2, @passer-by outsider 1, @stranger outsider 1", thread)

    def test_a_thumb_github_cannot_check_counts_as_an_outsider(self):
        self.github.open_board()
        self.github.permissions = {"nhathoang-mindera": None}
        self.github.ask(21)["reactions"] = thumbs("nhathoang-mindera")
        code, out, err = self.run_board("read", BOARD)
        self.assertEqual(code, 0)
        self.assertIn("👍 on the question: @nhathoang-mindera outsider", out)
        self.assertIn("@nhathoang-mindera", err)

    def test_says_what_is_new_since_the_last_run(self):
        self.github.open_board()
        old = self.github.ask(21, at="2027-01-05T09:00:00Z")
        self.github.comment("Yes", login="percy-ng", at="2027-01-05T08:00:00Z", under=self.github.thread(3))
        self.github.comment("No, B", login="percy-ng", at="2027-01-05T10:00:00Z", under=old)
        old["reactions"] = thumbs("percy-ng", at="2027-01-05T11:00:00Z")
        self.github.comment("What about Web?", login="percy-ng", at="2027-01-05T12:00:00Z")
        out = self.ok("read", BOARD)
        self.assertIn("Last run: 2027-01-05T09:00:00Z", out)
        self.assertIn("New since the last run: Q21 (1 reply, 1 👍), 1 comment outside the questions", out)
        self.assertIn("- NEW @percy-ng team", self.section(out, "Q21 "))
        self.assertNotIn("NEW", self.section(out, "Q3 "))
        self.assertIn("- NEW @percy-ng team", self.section(out, "Other comments"))

    def test_reports_the_summary_and_the_state_of_the_board(self):
        out = self.ok("read", BOARD)
        self.assertIn("Board Mindera/Alfie-Home#19: Grilling: product variants in the BFF", out)
        self.assertIn("State: closed as resolved", out)
        self.assertIn(f"Started by @{self.github.viewer}. Source ticket: [AF-134]", out)
        self.assertIn("🏁 summary: posted 2026-12-18", out)
        self.assertIn("🤖 Docs PR: https://github.com/Mindera/Alfie-BFF/pull/204", self.section(out, "🏁 summary thread"))

    def test_reads_a_long_board_whole(self):
        self.github.open_board()
        for number in range(21, 131):
            self.github.ask(number)
        for n in range(60):
            self.github.comment(f"reply {n}", login="percy-ng", under=self.github.thread(130))
        out = self.ok("read", BOARD)
        self.assertIn("Questions: 130.", out)
        self.assertIn("Q77 open:", out)
        thread = self.section(out, "Q130 ")
        self.assertIn("reply 0", thread)
        self.assertIn("reply 59", thread)

    def test_stops_when_github_cannot_be_read(self):
        self.github.reads_fail = True
        code, out, err = self.run_board("read", BOARD)
        self.assertEqual(code, 1)
        self.assertIn("could not read", err)


class OpenBoard(BoardTest):
    def setUp(self):
        super().setUp()
        self.github.open_board()
        self.q21 = self.github.ask(21, "Where the cursor lives")
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")

    def written(self, kind):
        return [w for w in self.github.writes if w["write"] == kind]

    def body_section(self, heading):
        return self.written("body")[-1]["body"].split(f"## {heading}\n\n")[1].split("\n\n## ")[0].strip()


class Ask(OpenBoard):
    def test_gives_the_next_number_on_a_long_board(self):
        for number in range(22, 131):
            self.github.ask(number)
        self.github.comment("🤖 ❓ **Q999** - **Spam**: ?", login="passer-by", association="NONE")
        out = self.ok("ask", BOARD, "--title", "Page size", "--body", "How big is a page?", "--recommend", "250.")
        question, = self.github.posts()
        self.assertEqual(question["write"], "question")
        self.assertEqual(question["body"], "🤖 ❓ **Q131** - **Page size**: How big is a page?\n\n➡️ 250.")
        posted = self.github.thread(131)
        self.assertIn(f"Posted question Q131: {posted['url']}", out)
        self.assertIn(f"- Q131: 0 of 2 · **Page size** ([thread]({posted['url']}))", self.body_section("Open"))

    def test_refuses_a_title_that_is_already_open(self):
        err = self.refused("ask", BOARD, "--title", "Where the cursor lives", "--body", "b", "--recommend", "r")
        self.assertIn("already asked as Q21", err)

    def test_reads_a_text_value_from_a_file(self):
        path = f"{self.github.dir}/body.md"
        with open(path, "w") as file:
            file.write("Line with `code`, \"quotes\" and $HOME.\n\n| a | b |\n| - | - |\n")
        self.ok("ask", BOARD, "--title", "Quoting", "--body", f"@{path}", "--recommend", "r")
        self.assertIn("**Quoting**: Line with `code`, \"quotes\" and $HOME.\n\n| a | b |\n| - | - |\n\n➡️ r",
                      self.github.posts()[0]["body"])

    def test_keeps_the_topic_and_context_of_the_board(self):
        before = self.github.board["body"]
        self.ok("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r")
        after = self.github.board["body"]
        for heading in ("## Topic", "## Context", "## Waiting"):
            section = lambda body: body.split(heading)[1].split("\n## ")[0].strip()
            self.assertEqual(section(after), section(before))
        self.assertEqual(after.split("\n")[0], before.split("\n")[0])


class DryRun(OpenBoard):
    def test_shows_each_post_and_sends_nothing(self):
        out = self.ok("--dry-run", "settle", BOARD, "Q21", "In the response body.")
        self.assertEqual(self.github.writes, [])
        self.assertIn("Dry run: nothing is sent.", out)
        self.assertIn("--- would post reply in Q21 ---\n🤖 ✅ Settled: In the response body.", out)
        self.assertIn("--- would rewrite the board body ---", out)
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))", out)

    def test_shows_a_new_question_too(self):
        out = self.ok("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r", "--dry-run")
        self.assertEqual(self.github.writes, [])
        self.assertIn("--- would post question Q22 ---\n🤖 ❓ **Q22** - **Page size**: b\n\n➡️ r", out)


class Threads(OpenBoard):
    def test_settle_marks_the_thread_and_lists_the_decision(self):
        out = self.ok("settle", BOARD, "Q21", "In the response body.")
        reply, = self.github.posts()
        self.assertEqual((reply["under"], reply["body"]), (self.q21["id"], "🤖 ✅ Settled: In the response body."))
        self.assertIn("Posted reply in Q21", out)
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))",
                      self.body_section("Decisions so far"))
        self.assertEqual(self.body_section("Open"), "No question is open.")
        self.assertIn("Q21 settled: Where the cursor lives\n  decision: In the response body.", self.ok("read", BOARD))

    def test_settle_refuses_a_closed_or_missing_question(self):
        self.assertIn("Q1 is settled", self.refused("settle", BOARD, "Q1", "again"))
        self.assertIn("Q4 was asked again as Q6", self.refused("settle", BOARD, "Q4", "again"))
        self.assertIn("no Q99", self.refused("settle", BOARD, "Q99", "x"))
        self.assertIn("like Q7", self.refused("settle", BOARD, self.q21["id"], "x"))

    def test_fact_and_propose_reply_in_the_thread(self):
        self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        self.ok("propose", BOARD, "Q21", "The cursor moves to the body.")
        self.assertEqual([(p["under"], p["body"]) for p in self.github.posts()],
                         [(self.q21["id"], "🤖 Fact: the cursor is in the header today."),
                          (self.q21["id"], "🤖 Proposed: The cursor moves to the body.")])
        self.assertIn("Q21 open:", self.ok("read", BOARD))

    def test_the_same_reply_is_never_posted_twice(self):
        self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        out = self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        self.assertIn("not posted again", out)
        self.assertEqual(len(self.github.posts()), 1)

    def test_reask_posts_a_new_number_and_closes_the_old_thread(self):
        self.ok("reask", BOARD, "Q21", "--title", "Where the cursor lives", "--body", "Header or body?",
                "--recommend", "Body.")
        question, marker = self.github.posts()
        self.assertEqual(question["body"], "🤖 ❓ **Q22** - **Where the cursor lives**: Header or body?\n\n➡️ Body.")
        self.assertEqual((marker["under"], marker["body"]), (self.q21["id"], "🤖 ↪️ Asked again as Q22"))
        self.assertIn("- Q22: 0 of 2 · **Where the cursor lives**", self.body_section("Open"))
        self.assertNotIn("Q21", self.body_section("Open"))
        self.assertIn("Q21 asked again as Q22", self.ok("read", BOARD))

    def test_reopen_takes_the_decision_off_the_list(self):
        self.ok("reopen", BOARD, "Q3", "--because", "a reply under Q21 contradicts it")
        marker, = self.github.posts()
        self.assertEqual((marker["under"], marker["body"]),
                         (self.github.thread(3)["id"], "🤖 🔄 Reopened: a reply under Q21 contradicts it"))
        self.assertNotIn("Q3 ", self.body_section("Decisions so far"))
        self.assertIn(f"- Q3: 1 of 2 (@{self.github.viewer}) · **PDP only**", self.body_section("Open"))
        self.assertIn("Q3 open: PDP only", self.ok("read", BOARD))
        self.github.writes.clear()
        self.assertIn("Q21 is open", self.refused("reopen", BOARD, "Q21"))


class Agreements(BoardTest):
    def setUp(self):
        super().setUp()
        self.github.open_board()
        self.github.permissions = {"nhathoang-mindera": "write", "percy-ng": "admin", "passer-by": "read",
                                   self.github.viewer: "admin"}
        self.q21 = self.github.ask(21, "Where the cursor lives", at=EARLIER)

    def reply(self, body, login, at=NOW, **more):
        return self.github.comment(body, login=login, at=at, under=self.q21, **more)

    def open_line(self, number=21):
        body = [w for w in self.github.writes if w["write"] == "body"][-1]["body"]
        return next(line for line in body.split("\n") if line.startswith(f"- Q{number}:"))

    def settle(self):
        return self.run_board("settle", BOARD, "Q21", "In the response body.")

    def assert_settle_refused(self, count):
        code, out, err = self.settle()
        self.assertEqual(code, 2, out + err)
        self.assertIn(f"Q21 has {count}", err)
        self.assertIn("Nothing was posted", err)
        self.assertEqual(self.github.writes, [])

    def assert_settles(self):
        code, out, err = self.settle()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.github.posts()[-1]["body"], "🤖 ✅ Settled: In the response body.")

    def test_settle_is_refused_until_two_teammates_took_part(self):
        self.assert_settle_refused("0 of 2")
        self.reply("Yes", "percy-ng")
        self.assert_settle_refused("1 of 2 (@percy-ng)")
        self.reply("Yes", "nhathoang-mindera")
        self.assert_settles()

    def test_the_driver_counts_as_one_however_often_they_reply(self):
        self.reply("Yes", self.github.viewer)
        self.reply("Yes, really", self.github.viewer)
        self.q21["reactions"] = thumbs(self.github.viewer)
        self.assert_settle_refused(f"1 of 2 (@{self.github.viewer})")

    def test_an_outsider_never_counts(self):
        self.reply("Yes", "percy-ng")
        self.reply("Yes", "passer-by", association="NONE")
        self.q21["reactions"] = thumbs("passer-by", "stranger")
        self.assert_settle_refused("1 of 2 (@percy-ng)")

    def test_the_agent_never_counts(self):
        self.reply("Yes", "percy-ng")
        self.reply("🤖 Fact: it is in the header today.", self.github.viewer)
        self.assert_settle_refused("1 of 2 (@percy-ng)")

    def test_a_thumb_on_the_question_counts_its_teammate(self):
        self.reply("Yes", "percy-ng")
        self.q21["reactions"] = thumbs("nhathoang-mindera")
        self.assert_settles()

    def test_a_thumb_on_a_reply_counts_its_teammate(self):
        self.reply("The body, as JSON", "percy-ng")["reactions"] = thumbs("nhathoang-mindera", "passer-by")
        self.assert_settles()

    def test_a_thumb_github_cannot_check_does_not_count(self):
        self.github.permissions["nhathoang-mindera"] = None
        self.reply("Yes", "percy-ng")
        self.q21["reactions"] = thumbs("nhathoang-mindera")
        self.assert_settle_refused("1 of 2 (@percy-ng)")

    def test_read_names_the_latest_reply_or_thumb_of_each_teammate(self):
        self.q21["reactions"] = thumbs("nhathoang-mindera", "passer-by", at="2027-01-05T10:00:00Z")
        first = self.reply("Header", "percy-ng", at="2027-01-05T11:00:00Z")
        self.reply("Body after all", "nhathoang-mindera", at="2027-01-05T12:00:00Z")
        self.reply("Body", self.github.viewer, at="2027-01-05T13:00:00Z")
        first["reactions"] = thumbs(self.github.viewer, at="2027-01-05T14:00:00Z")
        out = self.ok("read", BOARD)
        self.assertIn("Agreements needed: 2", out.split("\n\n")[0])
        thread = self.section(out, "Q21 ")
        self.assertIn(
            "  teammates who took part: 3 of 2 needed\n"
            "      @percy-ng: reply of 2027-01-05T11:00:00Z\n"
            "      @nhathoang-mindera: reply of 2027-01-05T12:00:00Z\n"
            f"      @{self.github.viewer}: 👍 of 2027-01-05T14:00:00Z on @percy-ng's reply of 2027-01-05T11:00:00Z\n",
            thread)
        self.assertNotIn("@passer-by:", thread)

    def test_read_shows_a_thumb_on_the_question_as_backing_the_recommendation(self):
        self.q21["reactions"] = thumbs("nhathoang-mindera", at="2027-01-05T10:00:00Z")
        thread = self.section(self.ok("read", BOARD), "Q21 ")
        self.assertIn("  teammates who took part: 1 of 2 needed\n"
                      "      @nhathoang-mindera: 👍 of 2027-01-05T10:00:00Z on the question, backs the recommendation\n",
                      thread)

    def test_an_open_question_is_listed_with_its_count(self):
        self.reply("Yes", "percy-ng")
        self.ok("fact", BOARD, "Q21", "it is in the header today.")
        self.assertEqual(self.open_line(),
                         f"- Q21: 1 of 2 (@percy-ng) · **Where the cursor lives** ([thread]({self.q21['url']}))")
        self.q21["reactions"] = thumbs("nhathoang-mindera", at="2027-01-05T10:00:00Z")
        self.ok("context", BOARD)
        self.assertIn("- Q21: 2 of 2 (@percy-ng, @nhathoang-mindera) · ", self.open_line())

    def test_a_fact_keeps_earlier_agreements(self):
        self.reply("Yes", "percy-ng", at="2027-01-05T10:00:00Z")
        self.reply("Yes", "nhathoang-mindera", at="2027-01-05T10:00:00Z")
        self.reply("🤖 Fact: it is in the header today.", self.github.viewer, at="2027-01-05T11:00:00Z")
        self.assert_settles()

    def test_a_fact_that_changes_the_recommendation_drops_earlier_agreements(self):
        self.reply("Yes", "percy-ng", at="2027-01-05T07:00:00Z")
        self.q21["reactions"] = thumbs("nhathoang-mindera", at="2027-01-05T07:00:00Z")
        self.ok("fact", BOARD, "Q21", "the header is cut at 8 KB.", "--recommend", "The body.")
        self.assertEqual(self.github.posts()[-1]["body"],
                         "🤖 Fact: the header is cut at 8 KB.\n\n➡️ Recommended now: The body.")
        self.assertIn("- Q21: 0 of 2 · ", self.open_line())
        self.github.writes.clear()
        self.assert_settle_refused("0 of 2")
        self.reply("Yes, the body", "percy-ng", at="2027-01-05T10:00:00Z")
        self.reply("Yes", "nhathoang-mindera", at="2027-01-05T10:00:00Z")
        self.assert_settles()

    def test_agreements_changed_on_a_later_run_holds_for_every_open_question(self):
        self.github.ask(22, "Page size")
        self.reply("Yes", "percy-ng")
        self.ok("context", BOARD, "--agreements", "1")
        self.assertIn("Agreements needed: 1\n", self.github.board["body"])
        self.assertNotIn("Agreements needed: 2", self.github.board["body"])
        self.assertIn("- Q21: 1 of 1 (@percy-ng) · ", self.open_line())
        self.assertIn("- Q22: 0 of 1 · ", self.open_line(22))
        self.assertIn("Agreements needed: 1", self.ok("read", BOARD))
        self.assert_settles()
        self.github.writes.clear()
        self.ok("context", BOARD, "--agreements", "3")
        self.ok("ask", BOARD, "--title", "Sort order", "--body", "b", "--recommend", "r")
        self.assertIn("Agreements needed: 3\n", self.github.board["body"])
        self.assertIn("- Q22: 0 of 3 · ", self.open_line(22))

    def test_a_board_with_no_agreements_line_needs_two(self):
        self.assertNotIn("Agreements needed", self.github.board["body"])
        self.assertIn("Agreements needed: 2", self.ok("read", BOARD))
        self.reply("Yes", "percy-ng")
        self.assert_settle_refused("1 of 2")

    def test_agreements_takes_a_whole_number_from_one_up(self):
        for wrong in ("0", "two", "-1", "1.5"):
            self.assertIn("--agreements", self.refused("context", BOARD, "--agreements", wrong))
        self.assertIn("--agreements", self.refused("settle", BOARD, "Q21", "x", "--agreements", "1"))

    def test_the_summary_needs_no_agreement(self):
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.ok("summary", BOARD)
        self.assertTrue(self.github.posts()[-1]["body"].startswith("🤖 🏁 **Summary.**"))


class WholeBoard(OpenBoard):
    def test_summary_lists_every_decision(self):
        self.assertIn("Q21 is still open", self.refused("summary", BOARD))
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.github.writes.clear()
        self.ok("summary", BOARD)
        summary, = self.github.posts()
        self.assertTrue(summary["body"].startswith("🤖 🏁 **Summary.** Every question is settled. The decisions:\n\n- **Q1 "))
        self.assertTrue(summary["body"].endswith(
            "\n\nReply here or in a question's thread to reopen anything. The next run turns this into docs."))
        listed = [line for line in summary["body"].split("\n") if line.startswith("- **Q")]
        self.assertEqual(len(listed), 18)
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))", listed)
        self.assertFalse([line for line in listed if line.startswith("- **Q4 ")])
        self.assertIn("🏁 summary: posted 2027-01-05T09:00:00Z, matches the decisions", self.ok("read", BOARD))

    def test_context_rewrites_only_what_it_is_given(self):
        topic = self.github.board["body"].split("## Topic")[1].split("## Context")[0].strip()
        self.ok("context", BOARD, "--waiting", "- The rollout order: waits on Q21", "--context", "New facts.")
        self.assertEqual(self.written("body")[-1]["body"].split("\n")[0], self.github.board["body"].split("\n")[0])
        self.assertEqual(self.body_section("Topic"), topic)
        self.assertEqual(self.body_section("Context"), "New facts.")
        self.assertEqual(self.body_section("Waiting"), "- The rollout order: waits on Q21")
        self.assertIn("Agreements needed: 2\n", self.body_section("How to take part"))
        self.assertEqual(self.github.posts(), [])

    def test_close_closes_as_resolved_and_a_closed_board_takes_no_post(self):
        self.ok("close", BOARD)
        self.assertEqual(self.github.writes, [{"write": "close", "reason": "RESOLVED"}])
        self.github.writes.clear()
        self.assertIn("closed", self.refused("fact", BOARD, "Q21", "late"))

    def test_unknown_commands_and_options_are_refused(self):
        self.assertIn("Usage", self.refused("delete", BOARD))
        self.assertIn("--force", self.refused("settle", BOARD, "Q21", "x", "--force"))
        self.assertIn("--recommend", self.refused("ask", BOARD, "--title", "t", "--body", "b"))


class Finish(OpenBoard):
    def setUp(self):
        super().setUp()
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.summary = self.github.comment("🤖 🏁 **Summary.** Every question is settled.")

    def source(self, ticket):
        first, rest = self.github.board["body"].split("\n", 1)
        self.github.board["body"] = first.split("Source ticket:")[0] + f"Source ticket: {ticket}\n" + rest

    def test_posts_the_docs_link_and_the_resolution_then_closes(self):
        self.source("Mindera/Alfie-BFF#77")
        out = self.ok("finish", BOARD, "--docs-pr", "https://github.com/Mindera/Alfie-BFF/pull/204",
                      "--follow-up", "iOS: build the menus from `options`", "--follow-up", "Android: the same")
        docs, resolution, close = self.github.writes
        self.assertEqual((docs["under"], docs["body"]),
                         (self.summary["id"], "🤖 Docs PR: https://github.com/Mindera/Alfie-BFF/pull/204"))
        self.assertEqual(resolution["issue"], "Mindera/Alfie-BFF#77")
        self.assertIn(f"[product variants in the BFF, complete and with one meaning (AF-134)]({BOARD})", resolution["body"])
        self.assertIn("- **Q21 Where the cursor lives**: In the response body.", resolution["body"])
        self.assertIn("- iOS: build the menus from `options`\n- Android: the same", resolution["body"])
        self.assertIn("https://github.com/Mindera/Alfie-BFF/pull/204", resolution["body"])
        self.assertEqual(close, {"write": "close", "reason": "RESOLVED"})
        self.assertIn(resolution["body"], out)

    def test_a_ticket_in_the_board_repo_is_named_by_number_alone(self):
        self.source("#39")
        self.ok("finish", BOARD, "--no-docs", "nothing new to name")
        docs, resolution, _ = self.github.writes
        self.assertEqual(docs["body"], "🤖 No docs needed: nothing new to name")
        self.assertEqual(resolution["issue"], "Mindera/Alfie-Home#39")

    def test_a_jira_ticket_gets_no_comment(self):
        self.ok("finish", BOARD, "--no-docs", "nothing new to name")
        self.assertEqual([w["write"] for w in self.github.writes], ["reply", "close"])

    def test_refuses_without_a_summary_or_a_docs_answer(self):
        self.assertIn("--docs-pr or --no-docs", self.refused("finish", BOARD))
        self.github.threads[:] = [t for t in self.github.threads if not t["body"].startswith("🤖 🏁")]
        self.assertIn("summary", self.refused("finish", BOARD, "--no-docs", "x"))


class Start(BoardTest):
    ARGS = ("start", "Mindera/Alfie-Home", "--title", "paging the PDP", "--topic", "How the PDP pages.",
            "--context", "It returns 10 today.")

    def test_creates_the_board_and_links_it_from_the_source_ticket(self):
        out = self.ok(*self.ARGS, "--source", "#39", "--waiting", "- Rollout: waits on Q1")
        board, comment = self.github.writes
        self.assertEqual((board["title"], board["repositoryId"], board["categoryId"]),
                         ("Grilling: paging the PDP", "R_kgDOWA5P2Q", "DIC_kwDOWA5P2c4DM4DT"))
        self.assertTrue(board["body"].startswith(
            f"> 🤖 Async grilling session, run with `/grill-async`. Started by @{self.github.viewer}. Source ticket: #39\n\n"
            "## Topic\n\nHow the PDP pages.\n\n## Context\n\nIt returns 10 today.\n\n## How to take part\n\n"
            "Agreements needed: 2\n\n"))
        self.assertTrue(board["body"].endswith(
            "## Open\n\nNo question is open.\n\n## Decisions so far\n\nNone yet.\n\n## Waiting\n\n- Rollout: waits on Q1"))
        self.assertEqual(comment["issue"], "Mindera/Alfie-Home#39")
        self.assertIn(NEW_BOARD, comment["body"])
        self.assertIn(f"Board: {NEW_BOARD}", out)

    def test_links_a_jira_ticket_and_never_writes_to_it(self):
        self.ok(*self.ARGS, "--source", "AF-134")
        board, = self.github.writes
        self.assertIn("Source ticket: [AF-134](https://mindera.atlassian.net/browse/AF-134)\n", board["body"])

    def test_stops_when_discussions_is_off(self):
        self.github.repository["hasDiscussionsEnabled"] = False
        self.assertIn("Discussions is off for Mindera/Alfie-Home", self.refused(*self.ARGS))

    def test_agreements_sets_the_number_on_a_new_board(self):
        self.ok(*self.ARGS, "--agreements", "1")
        self.assertIn("## How to take part\n\nAgreements needed: 1\n\n", self.github.writes[0]["body"])

    def test_dry_run_creates_nothing(self):
        out = self.ok(*self.ARGS, "--source", "#39", "--dry-run")
        self.assertEqual(self.github.writes, [])
        self.assertIn("--- would create the board \"Grilling: paging the PDP\" in Mindera/Alfie-Home ---", out)
        self.assertIn("--- would comment on Mindera/Alfie-Home#39 ---", out)


class FailedPost(OpenBoard):
    def test_a_post_that_landed_is_reported_posted_and_not_sent_again(self):
        self.github.fail_next_write = "landed"
        out = self.ok("settle", BOARD, "Q21", "In the response body.")
        self.assertIn("Checked the board: posted.", out)
        self.assertEqual(len(self.github.posts()), 1)
        self.assertEqual(len(self.written("body")), 1)

    def test_a_post_that_was_lost_is_reported_not_posted_and_nothing_follows(self):
        self.github.fail_next_write = "lost"
        code, out, err = self.run_board("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r")
        self.assertEqual(code, 1)
        self.assertIn("Checked the board: not posted.", err)
        self.assertEqual(self.github.writes, [])
        self.ok("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r")
        self.assertEqual(len(self.github.posts()), 1)

    def test_a_reask_cut_in_half_is_finished_without_a_second_question(self):
        self.github.ask(22, "Cursor, again")
        out = self.ok("reask", BOARD, "Q21", "--title", "Cursor, again", "--body", "b", "--recommend", "r")
        marker, = self.github.posts()
        self.assertEqual((marker["under"], marker["body"]), (self.q21["id"], "🤖 ↪️ Asked again as Q22"))
        self.assertIn("Q22", out)

    def test_a_board_that_landed_is_not_created_twice(self):
        self.github.fail_next_write = "landed"
        out = self.ok(*Start.ARGS)
        self.assertIn("Checked GitHub: posted.", out)
        self.assertIn(f"Board: {NEW_BOARD}", out)
        self.assertEqual(len(self.written("board")), 1)

    def test_a_board_that_was_lost_is_reported_not_posted(self):
        self.github.fail_next_write = "lost"
        code, _, err = self.run_board(*Start.ARGS)
        self.assertEqual(code, 1)
        self.assertIn("Checked GitHub: not posted.", err)
        self.assertEqual(self.github.writes, [])


if __name__ == "__main__":
    unittest.main()
