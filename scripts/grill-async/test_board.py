import os
import shutil
import subprocess
import tempfile
import unittest

from check_stamp import SKILL, stamp
from github_stand_in import HOME, ISSUE_COMMENT, NEW_BOARD, NOW, SKILL_DIR, GitHub, thumbs

SCRIPT = os.path.join(SKILL_DIR, "board.sh")
BOARD = "https://github.com/Mindera/Alfie-Home/discussions/19"
EARLIER = "2026-12-01T00:00:00Z"


def stamp_in_the_skill_text():
    with open(os.path.join(SKILL_DIR, "SKILL.md")) as skill:
        return stamp(f"{SKILL}/SKILL.md", skill.read())


class BoardTest(unittest.TestCase):
    script = SCRIPT
    inherited_env = {}

    def setUp(self):
        self.github = GitHub()
        self.addCleanup(self.github.stop)

    def run_board(self, *args):
        return self.run_unstamped("--stamp", stamp_in_the_skill_text(), *args)

    def run_unstamped(self, *args):
        done = subprocess.run(["bash", self.script, *args], env={**self.github.env, **self.inherited_env}, capture_output=True,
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


    DEEP = "agents/extra/deep/note.txt"

    def a_folder_three_levels_deep(self):
        folder = os.path.join(tempfile.mkdtemp(), "grill-async")
        self.addCleanup(shutil.rmtree, os.path.dirname(folder), ignore_errors=True)
        shutil.copytree(SKILL_DIR, folder)
        os.makedirs(os.path.dirname(os.path.join(folder, self.DEEP)))
        with open(os.path.join(folder, self.DEEP), "w") as note:
            note.write("deep\n")
        self.script = os.path.join(folder, "board.sh")
        self.github.skill_files[self.DEEP] = "deep\n"

    def test_a_file_three_folders_down_is_compared_too(self):
        self.a_folder_three_levels_deep()
        self.assertIn("Posted reply in Q21", self.ok(*self.SETTLE))
        self.github.writes.clear()
        self.github.skill_files[self.DEEP] = "changed on main\n"
        self.assert_stopped_with_the_fix(*self.SETTLE)


class Read(BoardTest):
    def test_lists_every_question_as_open_settled_or_asked_again(self):
        self.github.open_board()
        self.github.ask(21, "Where the cursor lives")
        out = self.ok("read", BOARD)
        self.assertIn("Q1 settled: How many variants the Shopify PDP returns · decision: B. The Shopify PDP returns every variant", out)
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
        self.github.comment("🤖 ✅ Settled: buy my coins", login="passer-by", association="NONE", under=question,
                            at="2027-01-05T10:00:00Z")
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

    def test_an_outsider_comment_is_reported_only_when_new_since_the_last_run(self):
        self.github.open_board()
        question = self.github.ask(21, at=EARLIER)
        before = "2027-01-05T08:00:00Z"
        self.github.comment("Buy my coins", login="passer-by", association="NONE", at=before, under=question)
        self.github.comment("Buy more coins", login="passer-by", association="NONE", at=before)
        out = self.ok("read", BOARD)
        self.assertIn(f"- NEW @passer-by outsider {before}\n      Buy my coins", self.section(out, "Q21 "))
        self.assertIn(f"- NEW @passer-by outsider {before}\n      Buy more coins", self.section(out, "Other comments"))
        self.assertEqual(self.github.posts(), [])

        out = self.ok("read", BOARD)
        self.assertNotIn("passer-by", out)
        self.assertNotIn("Other comments", out)
        self.assertEqual(self.github.posts(), [])
        self.assertEqual(len(question["replies"]["nodes"]), 1)

        self.github.comment("Coins, again", login="passer-by", association="NONE", at="2027-01-05T10:00:00Z")
        out = self.ok("read", BOARD)
        self.assertIn("Coins, again", self.section(out, "Other comments"))
        self.assertNotIn("Buy m", out)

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

    def source(self, ticket):
        first, rest = self.github.board["body"].split("\n", 1)
        self.github.board["body"] = first.split("Source ticket:")[0] + f"Source ticket: {ticket}\n" + rest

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
        self.assertIn("--- would post reply in Q21 ---\n🤖 ✅ Settled (round 1): In the response body.", out)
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
        self.assertEqual((reply["under"], reply["body"]), (self.q21["id"], "🤖 ✅ Settled (round 1): In the response body."))
        self.assertIn("Posted reply in Q21", out)
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))",
                      self.body_section("Decisions so far"))
        self.assertEqual(self.body_section("Open"), "No question is open.")
        self.assertIn("Q21 settled: Where the cursor lives · decision: In the response body.\n", self.ok("read", BOARD))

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

    def test_fact_and_propose_refuse_a_closed_question(self):
        self.assertIn("Q1 is settled", self.refused("fact", BOARD, "Q1", "late"))
        self.assertIn("Q1 is settled", self.refused("fact", BOARD, "Q1", "late", "--recommend", "other"))
        self.assertIn("Q4 was asked again as Q6", self.refused("propose", BOARD, "Q4", "late"))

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
        self.assertEqual((marker["under"], marker["body"]), (self.q21["id"], "🤖 ↪️ Asked again as Q22 (round 1)"))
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


class BareQuestion(BoardTest):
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


class Agreements(BareQuestion):
    def settle(self):
        return self.run_board("settle", BOARD, "Q21", "In the response body.")

    def assert_settle_refused(self, count):
        code, out, err = self.settle()
        self.assertEqual(code, 2, out + err)
        self.assertIn(f"Q21 has {count}", err)
        self.assertIn("Nothing was posted", err)
        self.assertEqual(self.github.writes, [])

    def assert_settles(self, in_round=1):
        code, out, err = self.settle()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.github.posts()[-1]["body"], f"🤖 ✅ Settled (round {in_round}): In the response body.")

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
        self.assertIn("Agreements needed: 2", out.split("\n\n")[1])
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
        self.assert_settles(in_round=2)
        self.github.writes.clear()
        self.ok("context", BOARD, "--agreements", "3")
        self.ok("ask", BOARD, "--title", "Sort order", "--body", "b", "--recommend", "r")
        self.assertIn("Agreements needed: 3\n", self.github.board["body"])
        self.assertIn("- Q22: 0 of 3 · ", self.open_line(22))

    def test_a_body_saved_with_windows_line_endings_keeps_its_sections_and_its_number(self):
        self.ok("context", BOARD, "--agreements", "3")
        self.github.board["body"] = self.github.board["body"].replace("\n", "\r\n")
        self.ok("ask", BOARD, "--title", "Sort order", "--body", "b", "--recommend", "r")
        body = self.github.board["body"]
        self.assertIn("Agreements needed: 3\n", body)
        for heading in ("Topic", "Context", "How to take part", "Open", "Decisions so far", "Waiting"):
            self.assertEqual(body.count(f"## {heading}\n"), 1, heading)
        self.assertNotIn("\r", body)

    def test_a_question_saved_with_windows_line_endings_keeps_its_recommendation(self):
        self.q21["body"] = self.q21["body"].replace("\n", "\r\n")
        self.assertIn("  recommended:\n      The first way.\n", self.ok("read", BOARD, "Q21"))

    def test_a_board_with_no_agreements_line_needs_two(self):
        self.assertNotIn("Agreements needed", self.github.board["body"])
        self.reply("Yes", "percy-ng")
        self.assertIn("Agreements needed: 2", self.ok("read", BOARD))
        self.github.writes.clear()
        self.assert_settle_refused("1 of 2")

    def test_agreements_takes_a_whole_number_from_one_up(self):
        for wrong in ("0", "two", "-1", "1.5"):
            self.assertIn("--agreements", self.refused("context", BOARD, "--agreements", wrong))
        self.assertIn("--agreements", self.refused("settle", BOARD, "Q21", "x", "--agreements", "1"))

    def test_the_summary_needs_no_agreement(self):
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.ok("summary", BOARD)
        self.assertTrue(self.github.posts()[-1]["body"].startswith("🤖 🏁 **Summary.**"))


class AdvanceInput(OpenBoard):
    def assert_sent_to_the_board(self, *args):
        self.github.requests = 0
        err = self.refused(*args)
        self.assertIn("put this on the board as a reply", err)
        self.assertIn("Nothing was read or posted", err)
        self.assertEqual(self.github.requests, 0)
        return err

    def test_free_text_beside_the_board_stops_the_run_with_nothing_read(self):
        err = self.assert_sent_to_the_board("read", BOARD, "wayfinder", "style")
        self.assertIn('"wayfinder style"', err)
        self.assert_sent_to_the_board("read", BOARD, "settle the invalid ones")

    def test_an_unknown_flag_beside_the_board_stops_the_run_with_nothing_read(self):
        self.assertIn('"--force now"', self.assert_sent_to_the_board("read", BOARD, "--force", "now"))
        self.assert_sent_to_the_board("read", BOARD, "--agreements", "1", "--settle-all")

    def test_the_known_flags_are_taken(self):
        self.github.skill_files["board.sh"] += "\n"
        out = self.ok("read", BOARD, "--dev", "--agreements", "3")
        self.assertIn("Dev run (--dev)", out)
        self.assertIn("Agreements needed: 3", out)
        self.assertIn("Agreements needed: 3\n", self.github.board["body"])
        self.assertIn("- Q21: 2 of 3 (", self.body_section("Open"))


class Abandon(OpenBoard):
    REASON = "The ticket was dropped from the release."

    def test_posts_the_reason_closes_as_outdated_and_tells_a_github_source_ticket(self):
        self.source("Mindera/Alfie-BFF#77")
        out = self.ok("read", BOARD, "--abandon", self.REASON)
        reason, ticket, close = self.github.writes
        self.assertEqual((reason["write"], reason["body"]), ("question", f"🤖 🚫 Abandoned: {self.REASON}"))
        self.assertEqual(close, {"write": "close", "reason": "OUTDATED"})
        self.assertEqual(ticket["issue"], "Mindera/Alfie-BFF#77")
        self.assertIn(self.REASON, ticket["body"])
        self.assertIn(BOARD, ticket["body"])
        self.assertIn("Board closed as outdated.", out)
        self.assertNotIn("Q21 open", out)
        self.assertIn("State: closed as outdated", self.ok("read", BOARD))

    def test_a_jira_source_ticket_gets_no_comment(self):
        self.ok("read", BOARD, "--abandon", self.REASON)
        self.assertEqual([w["write"] for w in self.github.writes], ["question", "close"])

    def test_without_a_reason_it_is_refused(self):
        for args in (["--abandon"], ["--abandon", ""], ["--abandon", "  "], ["--abandon", "--dev"]):
            err = self.refused("read", BOARD, *args)
            self.assertIn("--abandon needs its reason", err)

    def test_a_closed_board_is_not_abandoned(self):
        self.github.board.update(closed=True, stateReason="RESOLVED")
        self.assertIn("closed", self.refused("read", BOARD, "--abandon", self.REASON))

    def test_a_run_cut_before_the_close_is_finished_without_a_second_reason(self):
        self.github.comment(f"🤖 🚫 Abandoned: {self.REASON}")
        out = self.ok("read", BOARD, "--abandon", self.REASON)
        self.assertIn("not posted again", out)
        self.assertEqual(self.github.writes, [{"write": "close", "reason": "OUTDATED"}])

    def test_dry_run_shows_the_abandon_and_sends_nothing(self):
        self.source("#39")
        out = self.ok("--dry-run", "read", BOARD, "--abandon", self.REASON)
        self.assertEqual(self.github.writes, [])
        self.assertIn(f"🤖 🚫 Abandoned: {self.REASON}", out)
        self.assertIn("--- would close the board as outdated ---", out)
        self.assertIn("--- would comment on Mindera/Alfie-Home#39 ---", out)


    def test_a_run_cut_at_the_close_is_finished_by_the_same_command(self):
        self.source("Mindera/Alfie-BFF#77")
        self.github.fail_next_write = [None, None, "lost"]
        code, out, err = self.run_board("read", BOARD, "--abandon", self.REASON)
        self.assertEqual(code, 1, out + err)
        self.assertIn("The board is still open", err)
        self.github.writes.clear()
        out = self.ok("read", BOARD, "--abandon", self.REASON)
        self.assertEqual(self.github.writes, [{"write": "close", "reason": "OUTDATED"}])
        self.assertEqual(len(self.github.issue_comments), 1)


class Withdraw(BareQuestion):
    LATER = "2027-01-06T09:00:00Z"

    def withdraw(self):
        return self.run_board("withdraw", BOARD, "Q21")

    def assert_withdrawn_by(self, login):
        code, out, err = self.withdraw()
        self.assertEqual(code, 0, out + err)
        marker, = self.github.posts()
        self.assertEqual((marker["under"], marker["body"]), (self.q21["id"], f"🤖 🚫 Withdrawn by @{login} (round 1)"))

    def assert_withdraw_refused(self, *said):
        code, out, err = self.withdraw()
        self.assertEqual(code, 2, out + err)
        self.assertEqual(self.github.writes, [])
        self.assertIn("Nothing was posted", err)
        for text in said:
            self.assertIn(text, err)

    def from_the_comment_of(self, login):
        comment = self.github.comment("We should also page the search.", login=login, at=EARLIER)
        self.github.comment("🤖 ↪️ Asked as Q21", under=comment, at=EARLIER)

    def test_the_teammate_who_started_the_board_withdraws_any_question_without_n(self):
        self.reply("withdraw", self.github.viewer)
        self.assert_withdrawn_by(self.github.viewer)
        body = self.github.board["body"]
        self.assertIn(f"- **Q21 Where the cursor lives**: withdrawn by @{self.github.viewer} ([thread]({self.q21['url']}))",
                      body.split("## Decisions so far")[1])
        self.assertNotIn("Q21", body.split("## Open")[1].split("## Decisions so far")[0])
        out = self.ok("read", BOARD)
        self.assertIn(f"Q21 withdrawn by @{self.github.viewer}: Where the cursor lives", out)
        self.assertIn("Open: none. Settled: 17. Asked again: 3. Withdrawn: 1.", out)

    def test_started_by_is_the_login_in_the_body_not_the_one_who_runs_the_round(self):
        self.github.board["body"] = self.github.board["body"].replace(
            f"Started by @{self.github.viewer}.", "Started by @percy-ng.")
        self.reply("withdraw", self.github.viewer)
        self.assert_withdraw_refused(f"@{self.github.viewer}", "@percy-ng")
        self.reply("Withdraw.", "percy-ng")
        self.assert_withdrawn_by("percy-ng")

    def test_a_teammate_withdraws_a_question_that_came_from_their_own_comment(self):
        self.from_the_comment_of("percy-ng")
        self.reply("withdraw", "percy-ng")
        self.assert_withdrawn_by("percy-ng")

    def test_the_right_follows_a_question_that_is_asked_again(self):
        self.github.comment("We should also page the search.", login="percy-ng", at=EARLIER)
        self.ok("ask", BOARD, "--from", "C1", "--backs", "Page it", "--title", "Paging the search", "--body", "b",
                "--recommend", "Page it")
        self.ok("reask", BOARD, "Q22", "--title", "Paging the search, again", "--body", "b", "--recommend", "r")
        self.assertIn("- Q23: 0 of 2 · ", self.open_line(23))
        again = self.github.thread(23)
        self.github.comment("withdraw", login="nhathoang-mindera", under=again)
        self.github.writes.clear()
        self.assertIn("@percy-ng", self.refused("withdraw", BOARD, "Q23"))
        self.github.comment("withdraw", login="percy-ng", under=again)
        self.ok("withdraw", BOARD, "Q23")
        self.assertEqual(self.github.posts()[-1]["body"], "🤖 🚫 Withdrawn by @percy-ng (round 1)")

    def test_another_teammate_is_refused(self):
        self.from_the_comment_of("percy-ng")
        self.reply("withdraw", "nhathoang-mindera")
        self.assert_withdraw_refused("@nhathoang-mindera", f"@{self.github.viewer}", "@percy-ng")

    def test_a_teammate_is_refused_on_a_question_the_agent_raised(self):
        self.reply("withdraw", "percy-ng")
        self.assert_withdraw_refused("@percy-ng", f"@{self.github.viewer}")

    def test_an_outsider_or_the_agent_cannot_withdraw(self):
        self.reply("withdraw", "passer-by", association="NONE")
        self.reply("🤖 withdraw", self.github.viewer)
        self.assert_withdraw_refused()

    def test_only_a_reply_that_says_withdraw_and_nothing_else_counts(self):
        self.reply("I would not withdraw this one", self.github.viewer)
        self.assert_withdraw_refused('"withdraw"')

    def test_a_withdrawn_question_cannot_be_settled(self):
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")
        self.reply("withdraw", self.github.viewer)
        self.assert_withdrawn_by(self.github.viewer)
        self.github.writes.clear()
        self.assertIn("Q21 was withdrawn", self.refused("settle", BOARD, "Q21", "x"))

    def test_a_later_team_reply_reopens_a_withdrawn_question(self):
        self.reply("withdraw", self.github.viewer)
        self.assert_withdrawn_by(self.github.viewer)
        self.github.writes.clear()
        self.assertIn("no teammate replied", self.refused("reopen", BOARD, "Q21"))
        self.reply("Buy my coins", "passer-by", at=self.LATER, association="NONE")
        self.assertIn("no teammate replied", self.refused("reopen", BOARD, "Q21"))
        self.reply("We still need this decided", "percy-ng", at=self.LATER)
        self.ok("reopen", BOARD, "Q21")
        self.assertEqual(self.github.posts()[-1]["body"], "🤖 🔄 Reopened")
        self.assertIn("- Q21: ", self.open_line())
        self.assertIn("Q21 open:", self.ok("read", BOARD))
        self.github.writes.clear()
        self.assert_withdraw_refused()


class TeamComment(BareQuestion):
    ASK = ("ask", BOARD, "--title", "Paging the search", "--body", "Should the search page too?", "--recommend", "Yes.")

    def setUp(self):
        super().setUp()
        self.comment = self.github.comment("The search should page too, 50 a page.", login="percy-ng", at=EARLIER)

    def test_read_names_each_team_comment_that_is_not_yet_a_question(self):
        self.github.comment("Buy my coins", login="passer-by", association="NONE", at="2027-01-06T00:00:00Z")
        self.github.comment("And the wishlist?", login="nhathoang-mindera", at="2027-01-06T01:00:00Z")
        others = self.section(self.ok("read", BOARD), "Other comments")
        self.assertIn(f"- @percy-ng team {EARLIER} · C1, not yet asked as a question", others)
        self.assertIn("- NEW @nhathoang-mindera team 2027-01-06T01:00:00Z · C2, not yet asked as a question", others)
        self.assertIn("- NEW @passer-by outsider 2027-01-06T00:00:00Z\n", others)

    def test_a_team_comment_becomes_a_numbered_question_with_a_note_under_it(self):
        out = self.ok(*self.ASK, "--from", "C1")
        question, note = self.github.posts()
        self.assertEqual(question["body"], "🤖 ❓ **Q22** - **Paging the search**: Should the search page too?\n\n➡️ Yes.")
        self.assertEqual((note["under"], note["body"]), (self.comment["id"], "🤖 ↪️ Asked as Q22 (round 1)"))
        self.assertIn("Posted reply under C1", out)
        self.assertIn("- Q22: 0 of 2 · **Paging the search**", self.open_line(22))
        self.assertIn("· C1, asked as Q22", self.section(self.ok("read", BOARD), "Other comments"))

    def test_a_comment_that_states_an_answer_counts_its_author_as_one_agreement(self):
        self.ok(*self.ASK, "--from", "C1", "--backs", "Yes, 50 a page")
        self.assertEqual(self.github.posts()[-1]["body"],
                         "🤖 ↪️ Asked as Q22 (round 1). This comment counts as @percy-ng's agreement for: Yes, 50 a page")
        self.assertIn("- Q22: 1 of 2 (@percy-ng) · ", self.open_line(22))
        thread = self.section(self.ok("read", BOARD), "Q22 ")
        self.assertIn("  teammates who took part: 1 of 2 needed\n"
                      f"      @percy-ng: their comment of {EARLIER} that became this question, backs: Yes, 50 a page\n",
                      thread)
        self.github.writes.clear()
        self.assertIn("Q22 has 1 of 2 (@percy-ng)", self.refused("settle", BOARD, "Q22", "Yes, 50 a page."))
        self.github.comment("Yes", login="nhathoang-mindera", under=self.github.thread(22))
        self.ok("settle", BOARD, "Q22", "Yes, 50 a page.")

    def test_a_comment_asked_without_an_answer_counts_nobody(self):
        self.ok(*self.ASK, "--from", "C1")
        self.assertIn("teammates who took part: 0 of 2 needed", self.section(self.ok("read", BOARD), "Q22 "))

    def test_a_comment_is_asked_once(self):
        self.ok(*self.ASK, "--from", "C1")
        self.github.writes.clear()
        self.assertIn("C1 is already asked as Q22", self.refused(*self.ASK, "--from", "C1"))

    def test_only_a_team_comment_on_the_board_can_be_asked(self):
        self.github.comment("Buy my coins", login="passer-by", association="NONE")
        self.assertIn("no C2", self.refused(*self.ASK, "--from", "C2"))
        self.assertIn("like C1", self.refused(*self.ASK, "--from", self.comment["id"]))
        self.assertIn("--from", self.refused(*self.ASK, "--backs", "Yes"))

    def test_an_ask_cut_in_half_is_finished_without_a_second_question(self):
        self.github.ask(22, "Paging the search")
        out = self.ok(*self.ASK, "--from", "C1")
        note, = self.github.posts()
        self.assertEqual((note["under"], note["body"]), (self.comment["id"], "🤖 ↪️ Asked as Q22 (round 1)"))
        self.assertIn("Q22 already asks this", out)


class Facts(BareQuestion):
    REASK = ("reask", BOARD, "Q21", "--title", "Where the cursor lives", "--body", "Header or body?",
             "--recommend", "The body.")

    def test_read_counts_the_facts_of_an_open_thread(self):
        self.assertIn("  facts: 0 of 2\n", self.section(self.ok("read", BOARD), "Q21 "))
        self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        self.assertIn("  facts: 1 of 2\n", self.section(self.ok("read", BOARD), "Q21 "))
        self.ok("fact", BOARD, "Q21", "the header is cut at 8 KB.", "--recommend", "The body.")
        self.assertIn("  facts: 2 of 2, the most a thread takes\n", self.section(self.ok("read", BOARD), "Q21 "))

    def test_a_third_fact_is_refused(self):
        self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        self.ok("fact", BOARD, "Q21", "the header is cut at 8 KB.")
        self.github.writes.clear()
        for third in (["a third fact."], ["a third fact.", "--recommend", "The body."]):
            err = self.refused("fact", BOARD, "Q21", *third)
            self.assertIn("Q21 has 2 facts", err)
            self.assertIn("reask", err)
            self.assertIn("Nothing was posted", err)

    def test_a_reply_that_is_not_the_agents_fact_does_not_count(self):
        self.reply("Fact: it is in the header", "percy-ng")
        self.reply("🤖 Fact: buy my coins", "passer-by", association="NONE")
        self.ok("propose", BOARD, "Q21", "The cursor moves to the body.")
        self.assertIn("  facts: 0 of 2\n", self.section(self.ok("read", BOARD), "Q21 "))

    def test_asking_again_folds_the_facts_into_the_new_question(self):
        self.ok("fact", BOARD, "Q21", "the cursor is in the header today.")
        self.ok("fact", BOARD, "Q21", "the header is cut at 8 KB.\nSeen on iOS.", "--recommend", "The header, split.")
        self.github.writes.clear()
        self.ok(*self.REASK)
        self.assertEqual(self.github.posts()[0]["body"],
                         "🤖 ❓ **Q22** - **Where the cursor lives**: Header or body?\n\n"
                         "Facts found under Q21:\n\n"
                         "- the cursor is in the header today.\n"
                         "- the header is cut at 8 KB.\n  Seen on iOS.\n\n"
                         "➡️ The body.")
        thread = self.section(self.ok("read", BOARD), "Q22 ")
        self.assertIn("  facts: 0 of 2\n", thread)
        self.assertIn("  recommended:\n      The body.", thread)

    def test_asking_again_with_no_fact_adds_nothing(self):
        self.ok(*self.REASK)
        self.assertEqual(self.github.posts()[0]["body"],
                         "🤖 ❓ **Q22** - **Where the cursor lives**: Header or body?\n\n➡️ The body.")


class WholeBoard(OpenBoard):
    def test_summary_lists_every_decision(self):
        self.assertIn("Q21 is still open", self.refused("summary", BOARD))
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.github.writes.clear()
        self.ok("summary", BOARD)
        summary, = self.github.posts()
        self.assertTrue(summary["body"].startswith("🤖 🏁 **Summary.** Every question is settled. The decisions:\n\n- **Q1 "))
        self.assertTrue(summary["body"].endswith(
            "\n\nReply here or in a question's thread to reopen anything. The next run posts the resolution and closes the board."))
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
    PARTS = ("--docs-to-write", "Glossary: **cursor**, in the BFF context. No ADR.",
             "--ticket-text", "The title still says \"first 10 variants\".",
             "--follow-up", "Alfie-iOS: build the menus from `options`", "--follow-up", "Alfie-Android: the same")

    def setUp(self):
        super().setUp()
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.q22 = self.github.ask(22, "Page size")
        self.github.comment("🤖 🚫 Withdrawn by @percy-ng", under=self.q22)
        self.summary = self.github.comment("🤖 🏁 **Summary.** Every question is settled.")

    def no_source(self):
        first, rest = self.github.board["body"].split("\n", 1)
        self.github.board["body"] = first.split(" Source ticket:")[0] + "\n" + rest

    def test_posts_the_resolution_as_the_last_comment_and_closes_as_resolved(self):
        out = self.ok("finish", BOARD, *self.PARTS)
        resolution, close = self.github.writes
        self.assertEqual((resolution["write"], resolution["under"]), ("question", None))
        self.assertEqual(self.github.threads[-1]["body"], resolution["body"])
        self.assertEqual(close, {"write": "close", "reason": "RESOLVED"})
        self.assertIn(resolution["body"], out)
        self.assertIn("State: closed as resolved", self.ok("read", BOARD))

    def test_the_resolution_lists_every_decision_withdrawn_questions_too(self):
        self.ok("finish", BOARD, *self.PARTS)
        body = self.github.writes[0]["body"]
        self.assertTrue(body.startswith(
            f"🤖 **Resolution** of the grilling session [product variants in the BFF, complete and with one meaning (AF-134)]({BOARD})."))
        decisions = body.split("**Decisions**\n\n")[1].split("\n\n**")[0].split("\n")
        self.assertEqual(len(decisions), 19)
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))", decisions)
        self.assertIn(f"- **Q22 Page size**: withdrawn by @percy-ng ([thread]({self.q22['url']}))", decisions)
        self.assertFalse([line for line in decisions if line.startswith("- **Q4 ")])

    def test_the_resolution_carries_the_parts_the_agent_wrote(self):
        self.ok("finish", BOARD, *self.PARTS, "--next-step", "The driver runs `/to-spec` on Alfie-BFF.")
        body = self.github.writes[0]["body"]
        self.assertIn("**Glossary terms and ADRs still to write**\n\nGlossary: **cursor**, in the BFF context. No ADR.", body)
        self.assertIn("**Source ticket text that is now wrong**\n\nThe title still says \"first 10 variants\".", body)
        self.assertIn("**Follow-up tickets agreed, none created yet**\n\n"
                      "- Alfie-iOS: build the menus from `options`\n- Alfie-Android: the same", body)
        self.assertTrue(body.endswith("**Next step**\n\nThe driver runs `/to-spec` on Alfie-BFF."))

    def test_a_part_the_agent_left_out_reads_none_and_the_next_step_is_to_spec(self):
        self.ok("finish", BOARD)
        body = self.github.writes[0]["body"]
        self.assertIn("**Glossary terms and ADRs still to write**\n\nNone.", body)
        self.assertIn("**Source ticket text that is now wrong**\n\nNone.", body)
        self.assertIn("**Follow-up tickets agreed, none created yet**\n\nNone.", body)
        self.assertIn("`/to-spec`", body.split("**Next step**\n\n")[1])

    def test_a_github_source_ticket_gets_the_resolution_too_and_nothing_else(self):
        self.source("Mindera/Alfie-BFF#77")
        out = self.ok("finish", BOARD, *self.PARTS)
        on_board, on_ticket, close = self.github.writes
        self.assertEqual((on_ticket["write"], on_ticket["issue"]), ("issue comment", "Mindera/Alfie-BFF#77"))
        self.assertEqual(on_ticket["body"], on_board["body"])
        self.assertEqual(close["write"], "close")
        self.assertIn("Commented on Mindera/Alfie-BFF#77", out)
        self.assertEqual(self.github.other_requests, [])

    def test_a_ticket_in_the_board_repo_is_named_by_number_alone(self):
        self.source("#39")
        self.ok("finish", BOARD)
        self.assertEqual(self.written("issue comment")[0]["issue"], "Mindera/Alfie-Home#39")

    def test_a_jira_source_ticket_or_no_source_ticket_keeps_the_resolution_on_the_board(self):
        self.ok("finish", BOARD, *self.PARTS)
        self.assertEqual([w["write"] for w in self.github.writes], ["question", "close"])
        self.github.writes.clear()
        self.github.open_board()
        self.no_source()
        self.ok("finish", BOARD, "--next-step", "Nothing.")
        self.assertEqual([w["write"] for w in self.github.writes], ["question", "close"])
        self.assertEqual(self.github.other_requests, [])

    def test_the_removed_steps_are_refused(self):
        self.assertIn("--docs-pr", self.refused("finish", BOARD, "--docs-pr", "https://github.com/Mindera/Alfie-BFF/pull/204"))
        self.assertIn("--no-docs", self.refused("finish", BOARD, "--no-docs", "nothing new to name"))

    def test_a_follow_up_names_its_repo(self):
        err = self.refused("finish", BOARD, "--follow-up", "build the menus from options")
        self.assertIn("<repo>: <ticket>", err)

    def test_refuses_without_a_summary(self):
        self.github.threads[:] = [t for t in self.github.threads if not t["body"].startswith("🤖 🏁")]
        self.assertIn("summary", self.refused("finish", BOARD))

    def test_a_finish_cut_before_the_close_is_completed_without_a_second_resolution(self):
        self.source("Mindera/Alfie-BFF#77")
        self.ok("finish", BOARD, *self.PARTS)
        self.github.writes.clear()
        self.github.open_board()
        out = self.ok("finish", BOARD, *self.PARTS)
        self.assertIn("Already on the board, not posted again: the resolution.", out)
        self.assertIn("Already on Mindera/Alfie-BFF#77, not posted again", out)
        self.assertEqual(self.github.writes, [{"write": "close", "reason": "RESOLVED"}])

    def test_dry_run_shows_the_finish_and_sends_nothing(self):
        self.source("Mindera/Alfie-BFF#77")
        out = self.ok("--dry-run", "finish", BOARD, *self.PARTS)
        self.assertEqual(self.github.writes, [])
        self.assertIn("--- would post the resolution ---\n🤖 **Resolution**", out)
        self.assertIn("--- would comment on Mindera/Alfie-BFF#77 ---", out)
        self.assertIn("--- would close the board as resolved ---", out)


    def test_an_open_question_stops_finish(self):
        self.github.ask(23, "Reopened after the summary")
        err = self.refused("finish", BOARD, *self.PARTS)
        self.assertIn("Q23 is still open", err)
        self.assertIn("Nothing was posted", err)


class FinishWayfinder(OpenBoard):
    TICKET = "https://github.com/Mindera/Alfie-Home/issues/29"
    LINE = "Finish posts one resolution and closes the board."
    MAP = ("## Destination\n\nA spec.\n\n## Decisions so far\n\n"
           "- [An earlier ticket](https://github.com/Mindera/Alfie-Home/issues/25): N teammates.\n\n"
           "## Not yet specified\n\n## Out of scope\n")

    def setUp(self):
        super().setUp()
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.github.comment("🤖 🏁 **Summary.** Every question is settled.")
        self.source("#29")
        self.github.issue(HOME, 24, title="The way to the next version", labels=["wayfinder:map"], body=self.MAP)
        self.github.issue(HOME, 29, title="What Finish does", labels=["wayfinder:grilling"], parent=24)

    def test_posts_the_resolution_on_the_ticket_closes_it_and_adds_its_line_to_the_map(self):
        out = self.ok("finish", BOARD, "--map-line", self.LINE, "--follow-up", "Alfie-Home: a ticket for the job")
        on_board, on_ticket, closed, on_map, close = self.github.writes
        self.assertEqual((on_ticket["issue"], on_ticket["body"]), ("Mindera/Alfie-Home#29", on_board["body"]))
        self.assertEqual(closed, {"write": "issue edit", "issue": "Mindera/Alfie-Home#29",
                                  "state": "closed", "state_reason": "completed"})
        self.assertEqual((on_map["write"], on_map["issue"], list(on_map)), ("issue edit", "Mindera/Alfie-Home#24",
                                                                            ["write", "issue", "body"]))
        self.assertEqual(on_map["body"], self.MAP.replace(
            "N teammates.\n", f"N teammates.\n- [What Finish does]({self.TICKET}): {self.LINE}\n"))
        self.assertEqual(close, {"write": "close", "reason": "RESOLVED"})
        self.assertIn("Closed Mindera/Alfie-Home#29", out)
        self.assertIn("Mindera/Alfie-Home#24", out)

    def test_new_tickets_are_listed_in_the_resolution_only(self):
        self.ok("finish", BOARD, "--map-line", self.LINE, "--follow-up", "Alfie-Home: a ticket for the job")
        self.assertIn("- Alfie-Home: a ticket for the job", self.github.writes[0]["body"])
        self.assertEqual({w["write"] for w in self.github.writes}, {"question", "issue comment", "issue edit", "close"})
        self.assertEqual(self.github.other_requests, [])

    def test_the_first_line_under_an_empty_decisions_heading(self):
        self.github.issues["Mindera/Alfie-Home#24"]["body"] = "## Decisions so far\n\n## Not yet specified\n"
        self.ok("finish", BOARD, "--map-line", self.LINE)
        self.assertEqual(self.written("issue edit")[1]["body"],
                         f"## Decisions so far\n\n- [What Finish does]({self.TICKET}): {self.LINE}\n\n## Not yet specified\n")

    def test_a_map_named_by_part_of_in_the_ticket_body(self):
        self.github.issues["Mindera/Alfie-Home#29"].update(parent=None, body="Part of #24\n\n## Question\n\nWhat?")
        self.ok("finish", BOARD, "--map-line", self.LINE)
        self.assertEqual(self.written("issue edit")[1]["issue"], "Mindera/Alfie-Home#24")

    def test_without_the_map_line_nothing_is_posted(self):
        err = self.refused("finish", BOARD)
        self.assertIn("--map-line", err)
        self.assertIn("Mindera/Alfie-Home#29 is a wayfinder ticket", err)

    def test_a_ticket_whose_map_is_not_found_is_closed_and_the_line_is_reported_owed(self):
        self.github.issues["Mindera/Alfie-Home#29"]["parent"] = None
        out = self.ok("finish", BOARD, "--map-line", self.LINE)
        self.assertEqual([w["write"] for w in self.github.writes], ["question", "issue comment", "issue edit", "close"])
        self.assertIn("was not found, so its line is still owed", out)
        self.assertIn(f"- [What Finish does]({self.TICKET}): {self.LINE}", out)

    def test_a_plain_github_ticket_stays_open_and_unedited(self):
        self.github.issues["Mindera/Alfie-Home#29"]["labels"] = [{"name": "enhancement"}]
        self.ok("finish", BOARD, "--map-line", self.LINE)
        self.assertEqual([w["write"] for w in self.github.writes], ["question", "issue comment", "close"])

    def test_a_finish_cut_before_the_close_adds_no_second_line_to_the_map(self):
        self.ok("finish", BOARD, "--map-line", self.LINE)
        self.github.writes.clear()
        self.github.open_board()
        out = self.ok("finish", BOARD, "--map-line", self.LINE)
        self.assertIn("Already on the map", out)
        self.assertEqual(self.github.writes, [{"write": "close", "reason": "RESOLVED"}])

    def test_a_ticket_github_cannot_read_stops_finish_with_nothing_posted(self):
        self.github.issues["Mindera/Alfie-Home#29"] = None
        code, out, err = self.run_board("finish", BOARD, "--map-line", self.LINE)
        self.assertEqual(code, 1, out + err)
        self.assertIn("Nothing was posted", err)
        self.assertEqual(self.github.writes, [])

    def test_dry_run_shows_the_close_and_the_map_line_and_sends_nothing(self):
        out = self.ok("--dry-run", "finish", BOARD, "--map-line", self.LINE)
        self.assertEqual(self.github.writes, [])
        self.assertIn("--- would close Mindera/Alfie-Home#29 ---", out)
        self.assertIn(f"--- would add to Decisions so far of the map Mindera/Alfie-Home#24 ---\n"
                      f"- [What Finish does]({self.TICKET}): {self.LINE}", out)


    def finish(self):
        return self.run_board("finish", BOARD, "--map-line", self.LINE)

    def test_a_ticket_close_that_landed_is_reported_and_the_run_goes_on(self):
        self.github.fail_next_write = [None, None, "landed"]
        code, out, err = self.finish()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Checked Mindera/Alfie-Home#29: posted.", out)
        self.assertEqual(len(self.github.writes), 5)

    def test_a_map_line_that_was_lost_is_added_by_the_next_run(self):
        self.github.fail_next_write = [None, None, None, "lost"]
        code, out, err = self.finish()
        self.assertEqual(code, 1, out + err)
        self.assertIn("Checked the map Mindera/Alfie-Home#24: not posted.", err)
        self.github.writes.clear()
        code, out, err = self.finish()
        self.assertEqual(code, 0, out + err)
        self.assertEqual([w["write"] for w in self.github.writes], ["issue edit", "close"])


class ClosedThreads(BareQuestion):
    LATER = "2027-01-06T09:00:00Z"

    def setUp(self):
        super().setUp()
        self.reply("The body, it survives a proxy", "percy-ng", at=EARLIER)
        self.marker = self.reply("🤖 ✅ Settled: In the response body.", self.github.viewer)

    def thread_text(self):
        return self.section(self.ok("read", BOARD), "Q21 ")

    def test_read_prints_a_closed_thread_as_its_one_line_decision(self):
        q22 = self.github.ask(22, "Page size")
        self.github.comment("🤖 🚫 Withdrawn by @percy-ng", under=q22)
        asked = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.github.comment("Agreed, it should", login="nhathoang-mindera", under=asked, at=EARLIER)
        self.github.comment("🤖 ↪️ Asked as Q22", under=asked)
        out = self.ok("read", BOARD)
        self.assertEqual(self.section(out, "Q21 "), "Q21 settled: Where the cursor lives · decision: In the response body.")
        self.assertEqual(self.section(out, "Q4 "), "Q4 asked again as Q6: One meaning of product and variant")
        self.assertEqual(self.section(out, "Q22 "), "Q22 withdrawn by @percy-ng: Page size")
        self.assertEqual(self.section(out, "Other comments").strip(),
                         f"Other comments:\n  - @percy-ng team {EARLIER} · C1, asked as Q22")
        self.assertNotIn("replies", out.split("🏁 summary thread")[0])

    def test_a_team_reply_newer_than_the_closing_marker_prints_the_thread_in_full(self):
        self.reply("No: the header is cut at 8 KB", "nhathoang-mindera", at=self.LATER)
        thread = self.thread_text()
        self.assertIn("Q21 settled: Where the cursor lives\n  decision: In the response body.\n", thread)
        self.assertIn("  newer than its closing marker: 1 team reply\n", thread)
        self.assertIn("The body, it survives a proxy", thread)
        self.assertIn("No: the header is cut at 8 KB", thread)

    def test_a_team_thumb_newer_than_the_closing_marker_prints_the_thread_in_full(self):
        self.marker["reactions"] = thumbs("percy-ng", "passer-by", at=EARLIER)
        self.assertNotIn("replies", self.thread_text())
        self.q21["reactions"] = thumbs("percy-ng", at=self.LATER)
        thread = self.thread_text()
        self.assertIn("  newer than its closing marker: 1 team 👍\n", thread)
        self.assertIn("The body, it survives a proxy", thread)

    def test_a_later_reply_of_the_agent_or_an_outsider_keeps_the_thread_to_one_line(self):
        self.reply("🤖 Docs PR: https://example.com/1", self.github.viewer, at=self.LATER)
        self.reply("Buy my coins", "passer-by", at=self.LATER, association="NONE")
        self.q21["reactions"] = thumbs("passer-by", at=self.LATER)
        self.assertNotIn("\n", self.thread_text())

    def test_a_team_reply_newer_than_asked_as_prints_the_comment_in_full(self):
        asked = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.github.comment("🤖 ↪️ Asked as Q22", under=asked)
        self.github.comment("And the wishlist", login="nhathoang-mindera", under=asked, at=self.LATER)
        others = self.section(self.ok("read", BOARD), "Other comments")
        self.assertIn("The search should page too.", others)
        self.assertIn("And the wishlist", others)

    def test_read_all_prints_every_thread(self):
        asked = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.github.comment("🤖 ↪️ Asked as Q22", under=asked)
        out = self.ok("read", BOARD, "--all")
        self.assertIn("The body, it survives a proxy", self.section(out, "Q21 "))
        self.assertIn("  replies:\n", self.section(out, "Q1 "))
        self.assertIn("  replies:\n", self.section(out, "Q4 "))
        self.assertIn("The search should page too.", self.section(out, "Other comments"))
        self.assertEqual(self.github.writes, [])

    def test_read_with_a_question_number_prints_that_thread_alone(self):
        out = self.ok("read", BOARD, "Q21")
        self.assertTrue(out.startswith("Q21 settled: Where the cursor lives\n  decision: In the response body.\n"), out)
        self.assertIn("The body, it survives a proxy", out)
        self.assertNotIn("Q1 ", out)
        self.assertNotIn("Board ", out)
        self.assertEqual(self.github.writes, [])
        self.assertIn("no Q99", self.refused("read", BOARD, "Q99"))

    def test_free_text_is_still_refused_beside_all_or_a_question_number(self):
        self.github.requests = 0
        for args in (["--all", "now"], ["Q21", "Q22"], ["Q21", "settle it"], ["--all", "Q21"]):
            self.assertIn("Nothing was read or posted", self.refused("read", BOARD, *args))
        self.assertEqual(self.github.requests, 0)


class Rounds(BareQuestion):
    def round_lines(self):
        return [line for line in self.github.board["body"].split("\n") if line.startswith("Round")]

    def test_each_run_on_a_board_adds_one_round(self):
        self.github.board["body"] = self.github.board["body"].replace("## How to take part\n", "## How to take part\n\nRound 1\n")
        out = self.ok("read", BOARD)
        self.assertIn("Round: 2\n", out.split("\n\n")[1])
        self.assertEqual(self.round_lines(), ["Round 2"])
        self.assertIn("Round: 3\n", self.ok("read", BOARD))
        self.assertEqual(self.round_lines(), ["Round 3"])
        self.assertEqual(self.github.posts(), [])

    def test_a_board_with_no_round_line_is_in_round_1(self):
        self.assertEqual(self.round_lines(), [])
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.assertEqual(self.github.posts()[0]["body"], "🤖 ✅ Settled (round 1): In the response body.")
        self.assertEqual(self.round_lines(), ["Round 1"])
        self.assertIn("Round: 2\n", self.ok("read", BOARD))
        self.assertEqual(self.round_lines(), ["Round 2"])

    def test_printing_closed_threads_starts_no_round(self):
        self.assertIn("Round: 1\n", self.ok("read", BOARD, "--all"))
        self.ok("read", BOARD, "Q21")
        self.assertEqual(self.github.writes, [])

    def test_a_closed_board_starts_no_round(self):
        self.github.board.update(closed=True, stateReason="RESOLVED")
        self.assertIn("Round: 1\n", self.ok("read", BOARD))
        self.assertEqual(self.github.writes, [])

    def test_dry_run_shows_the_round_and_sends_nothing(self):
        out = self.ok("--dry-run", "read", BOARD)
        self.assertIn("--- would rewrite the board body ---", out)
        self.assertIn("\nRound 2\n", out)
        self.assertIn("Q21 open:", out)
        self.assertEqual(self.github.writes, [])

    def test_the_round_stays_through_the_other_commands_of_a_run(self):
        self.ok("read", BOARD)
        self.ok("context", BOARD, "--waiting", "- Rollout: waits on Q21")
        self.ok("fact", BOARD, "Q21", "it is in the header today.")
        self.assertEqual(self.round_lines(), ["Round 2"])

    def test_each_closing_marker_records_its_round(self):
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")
        comment = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.ok("read", BOARD)
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.ok("read", BOARD)
        self.github.ask(22, "Page size")
        self.ok("reask", BOARD, "Q22", "--title", "Page size, again", "--body", "b", "--recommend", "r")
        self.github.comment("withdraw", under=self.github.thread(23))
        self.ok("withdraw", BOARD, "Q23")
        self.ok("ask", BOARD, "--title", "Paging the search", "--body", "b", "--recommend", "r", "--from", "C1",
                "--backs", "Yes")
        self.assertEqual([post["body"] for post in self.github.posts() if not post["body"].startswith("🤖 ❓")],
                         ["🤖 ✅ Settled (round 2): In the response body.",
                          "🤖 ↪️ Asked again as Q23 (round 3)",
                          f"🤖 🚫 Withdrawn by @{self.github.viewer} (round 3)",
                          "🤖 ↪️ Asked as Q24 (round 3). This comment counts as @percy-ng's agreement for: Yes"])
        out = self.ok("read", BOARD, "--all")
        self.assertIn("Q21 settled: Where the cursor lives\n  decision: In the response body.\n", out)
        self.assertIn("Q22 asked again as Q23: Page size\n", out)
        self.assertIn(f"Q23 withdrawn by @{self.github.viewer}: Page size, again\n", out)
        self.assertIn("that became this question, backs: Yes\n", self.section(out, "Q24 "))
        self.assertIn("· C1, asked as Q24", out)


class ReadPoint(BareQuestion):
    LATER = "2027-01-06T09:00:00Z"
    SETTLE = ("settle", BOARD, "Q21", "In the response body.")
    REASK = ("reask", BOARD, "Q21", "--title", "Cursor again", "--body", "b", "--recommend", "r")

    def setUp(self):
        super().setUp()
        self.reply("Yes, the body", "percy-ng", at=EARLIER)
        self.reply("Yes", "nhathoang-mindera", at=EARLIER)

    def read_point_lines(self):
        return [line for line in self.github.board["body"].split("\n") if line.startswith("Read up to")]

    def read(self):
        out = self.ok("read", BOARD)
        self.github.writes.clear()
        return out

    def test_read_records_the_newest_comment_or_thumb_it_read(self):
        self.reply("Still yes", "percy-ng", at="2027-01-05T10:00:00Z")
        self.ok("read", BOARD)
        self.assertEqual(self.read_point_lines(), ["Read up to 2027-01-05T10:00:00Z"])
        self.q21["reactions"] = thumbs("percy-ng", at=self.LATER)
        self.ok("read", BOARD)
        self.assertEqual(self.read_point_lines(), [f"Read up to {self.LATER}"])
        self.ok("fact", BOARD, "Q21", "it is in the header today.")
        self.assertEqual(self.read_point_lines(), [f"Read up to {self.LATER}"])

    def test_settle_is_refused_over_a_team_reply_that_landed_after_the_read(self):
        self.read()
        self.reply("No: the header is cut at 8 KB", "percy-ng", at=self.LATER)
        err = self.refused(*self.SETTLE)
        self.assertIn("Q21 has 1 team reply newer than the last read of the board", err)
        self.assertIn(f"read {BOARD} Q21", err)
        self.assertIn("Nothing was posted", err)

    def test_settle_is_refused_over_a_team_thumb_that_landed_after_the_read(self):
        self.read()
        self.q21["reactions"] = thumbs("percy-ng", "passer-by", at=self.LATER)
        self.assertIn("Q21 has 1 team 👍 newer than the last read", self.refused(*self.SETTLE))

    def test_reask_and_withdraw_are_refused_over_it_too(self):
        self.read()
        self.reply("withdraw", self.github.viewer, at=self.LATER)
        self.assertIn("Q21 has 1 team reply newer", self.refused(*self.REASK))
        self.assertIn("Q21 has 1 team reply newer", self.refused("withdraw", BOARD, "Q21"))

    def test_a_team_comment_is_not_asked_over_a_reply_that_landed_after_the_read(self):
        comment = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.read()
        self.github.comment("Not the search, the wishlist", login="nhathoang-mindera", under=comment, at=self.LATER)
        err = self.refused(*TeamComment.ASK, "--from", "C1")
        self.assertIn("C1 has 1 team reply newer than the last read", err)
        self.assertIn(f"read {BOARD} --all", err)

    def test_the_next_read_shows_it_and_the_question_closes(self):
        self.read()
        self.reply("Yes, and cap it at 8 KB", "percy-ng", at=self.LATER)
        self.refused(*self.SETTLE)
        self.assertIn("Yes, and cap it at 8 KB", self.section(self.read(), "Q21 "))
        self.assertIn("Posted reply in Q21", self.ok(*self.SETTLE))

    def test_a_later_reply_of_the_agent_or_an_outsider_or_in_another_thread_stops_nothing(self):
        q22 = self.github.ask(22, "Page size", at=EARLIER)
        self.read()
        self.reply("🤖 Fact: it is in the header today.", self.github.viewer, at=self.LATER)
        self.reply("Buy my coins", "passer-by", at=self.LATER, association="NONE")
        self.q21["reactions"] = thumbs("passer-by", at=self.LATER)
        self.github.comment("50 a page", login="percy-ng", under=q22, at=self.LATER)
        self.assertIn("Posted reply in Q21", self.ok(*self.SETTLE))

    def test_a_board_that_records_no_read_closes_as_before(self):
        self.reply("Yes, still", "percy-ng", at=self.LATER)
        self.assertIn("Posted reply in Q21", self.ok(*self.SETTLE))
        self.assertEqual(self.read_point_lines(), [])

    def test_a_dry_run_shows_the_post_whatever_landed_after_the_read(self):
        self.read()
        self.reply("No: the header is cut at 8 KB", "percy-ng", at=self.LATER)
        self.assertIn("--- would post reply in Q21 ---", self.ok("--dry-run", *self.SETTLE))
        self.assertEqual(self.github.writes, [])

    def a_board_ready_to_finish(self):
        self.reply("🤖 ✅ Settled: In the response body.", self.github.viewer, at=EARLIER)
        return self.github.comment("🤖 🏁 **Summary.** Every question is settled.", at=EARLIER)

    def test_finish_is_refused_over_a_team_reply_that_landed_after_the_read(self):
        summary = self.a_board_ready_to_finish()
        self.read()
        self.github.comment("Wait: Q21 breaks the proxy", login="percy-ng", under=summary, at=self.LATER)
        err = self.refused("finish", BOARD)
        self.assertIn("newer than the last read of the board", err)
        self.assertIn(f"read {BOARD} --all", err)
        self.read()
        self.assertIn("Board closed as resolved.", self.ok("finish", BOARD))

    def test_finish_is_refused_over_a_team_comment_that_landed_after_the_read(self):
        self.a_board_ready_to_finish()
        self.read()
        self.github.comment("One more thing: the wishlist", login="percy-ng", at=self.LATER)
        self.assertIn("newer than the last read of the board", self.refused("finish", BOARD))


class Hiding(BareQuestion):
    LATER = "2027-01-06T09:00:00Z"
    SETTLED = "🤖 ✅ Settled (round 2): In the response body."

    def setUp(self):
        super().setUp()
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")

    def in_round(self, number):
        self.github.board["body"] = self.github.board["body"].replace(
            "## How to take part\n", f"## How to take part\n\nRound {number}\n")

    def a_run(self):
        self.ok("read", BOARD)
        return self.ok("context", BOARD)

    def written(self, kind):
        return [w for w in self.github.writes if w["write"] == kind]

    def test_a_settled_thread_is_hidden_as_resolved_in_the_third_round_after_it_closed(self):
        self.ok("read", BOARD)
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.assertEqual(self.github.posts()[0]["body"], self.SETTLED)
        self.ok("context", BOARD)
        self.a_run()
        self.a_run()
        self.assertEqual(self.written("hide"), [])
        out = self.a_run()
        self.assertIn("Round 5\n", self.github.board["body"])
        self.assertIn("Hidden as resolved: Q21 and its 3 replies.", out)
        self.assertEqual(self.github.hidden_as(self.q21), ["RESOLVED"] * 4)
        self.assertEqual([w["subjectId"] for w in self.written("hide")],
                         [node["id"] for node in self.github.whole(self.q21)])
        self.assertIn(f"- **Q21 Where the cursor lives**: In the response body. ([thread]({self.q21['url']}))",
                      self.github.board["body"].split("## Decisions so far")[1])
        self.a_run()
        self.assertEqual(len(self.written("hide")), 4)

    def test_asked_again_withdrawn_and_asked_as_threads_are_hidden_as_outdated(self):
        q22, q23 = self.github.ask(22, "Page size"), self.github.ask(23, "Page size, again")
        self.github.comment("🤖 ↪️ Asked again as Q23 (round 2)", under=q22)
        self.github.comment("🤖 🚫 Withdrawn by @percy-ng (round 2)", under=q23)
        comment = self.github.comment("The search should page too.", login="percy-ng", at=EARLIER)
        self.github.comment("🤖 ↪️ Asked as Q21 (round 2). This comment counts as @percy-ng's agreement for: Yes", under=comment)
        self.in_round(5)
        out = self.ok("context", BOARD)
        for thread in (q22, q23, comment):
            self.assertEqual(self.github.hidden_as(thread), ["OUTDATED"] * 2)
        self.assertEqual(self.github.hidden_as(self.q21), [None] * 3)
        self.assertIn("Hidden as outdated: Q22 and its 1 reply.", out)
        self.assertIn("Hidden as outdated: C1 and its 1 reply.", out)

    def test_a_team_reply_or_thumb_newer_than_the_marker_keeps_the_thread_shown(self):
        marker = self.github.comment(self.SETTLED, under=self.q21)
        q22 = self.github.ask(22, "Page size")
        self.github.comment("🤖 ✅ Settled (round 2): 50.", under=q22)
        self.github.comment("No: 100", login="percy-ng", under=q22, at=self.LATER)
        marker["reactions"] = thumbs("nhathoang-mindera", at=self.LATER)
        self.in_round(9)
        self.ok("context", BOARD)
        self.assertEqual(self.written("hide"), [])

    def test_a_later_reply_of_the_agent_or_an_outsider_is_hidden_with_the_thread(self):
        self.github.comment(self.SETTLED, under=self.q21)
        self.github.comment("🤖 Docs PR: https://example.com/1", under=self.q21, at=self.LATER)
        self.github.comment("Buy my coins", login="passer-by", association="NONE", under=self.q21, at=self.LATER)
        self.q21["reactions"] = thumbs("passer-by", at=self.LATER)
        self.in_round(5)
        self.ok("context", BOARD)
        self.assertEqual(self.github.hidden_as(self.q21), ["RESOLVED"] * 6)

    def test_a_thread_whose_marker_has_no_round_is_never_hidden(self):
        self.github.comment("🤖 ✅ Settled: In the response body.", under=self.q21)
        self.in_round(50)
        self.ok("context", BOARD)
        self.assertEqual(self.written("hide"), [])

    def test_dry_run_shows_what_would_be_hidden_and_sends_nothing(self):
        self.github.comment(self.SETTLED, under=self.q21)
        self.in_round(5)
        out = self.ok("--dry-run", "context", BOARD)
        self.assertIn("--- would hide Q21 and its 3 replies as resolved ---", out)
        self.assertEqual(self.github.writes, [])

    def test_a_hide_github_refuses_stops_the_command_and_the_next_one_hides_the_rest(self):
        self.github.comment(self.SETTLED, under=self.q21)
        self.in_round(5)
        self.ok("context", BOARD)
        for node in self.github.whole(self.q21)[1:]:
            node.update(isMinimized=False)
        self.github.fail_next_write = "lost"
        code, out, err = self.run_board("context", BOARD)
        self.assertEqual(code, 1, out + err)
        self.assertIn("Q21", err)
        self.assertIn("run the command again", err)
        self.ok("context", BOARD)
        self.assertEqual(self.github.hidden_as(self.q21), ["RESOLVED"] * 4)

    def test_a_hidden_thread_is_unhidden_whole_before_it_reopens(self):
        self.github.comment(self.SETTLED, under=self.q21)
        self.github.hide(self.q21)
        out = self.ok("reopen", BOARD, "Q21", "--because", "a reply under Q3 contradicts it")
        self.assertEqual([w["write"] for w in self.github.writes], ["unhide"] * 4 + ["reply", "body"])
        self.assertEqual(self.github.hidden_as(self.q21), [None] * 5)
        self.assertIn("Shown again: Q21 and its 3 replies.", out)

    def test_a_team_reply_in_a_hidden_thread_unhides_it_at_the_start_of_the_next_run(self):
        self.github.comment(self.SETTLED, under=self.q21)
        q22 = self.github.ask(22, "Page size")
        self.github.comment("🤖 🚫 Withdrawn by @percy-ng (round 2)", under=q22)
        self.github.hide(self.q21)
        self.github.hide(q22, "OUTDATED")
        self.github.comment("We still need this decided", login="percy-ng", under=q22, at=self.LATER)
        out = self.ok("read", BOARD)
        self.assertEqual(self.github.hidden_as(q22), [None] * 3)
        self.assertEqual(self.github.hidden_as(self.q21), ["RESOLVED"] * 4)
        self.assertIn("Shown again: Q22 and its 2 replies.", out)
        self.assertIn("We still need this decided", self.section(out, "Q22 "))
        self.ok("reopen", BOARD, "Q22")
        self.assertEqual(self.github.posts()[-1]["body"], "🤖 🔄 Reopened")

    def test_finish_and_abandon_leave_hidden_threads_hidden_and_hide_nothing(self):
        self.github.comment(self.SETTLED, under=self.q21)
        self.github.hide(self.q21)
        q22 = self.github.ask(22, "Page size")
        self.github.comment("🤖 ✅ Settled (round 2): 50.", under=q22)
        self.github.comment("🤖 🏁 **Summary.** Every question is settled.")
        self.in_round(9)
        self.ok("finish", BOARD)
        self.github.open_board()
        self.ok("read", BOARD, "--abandon", "The ticket was dropped.")
        self.assertEqual(self.written("hide") + self.written("unhide"), [])
        self.assertEqual(self.github.hidden_as(self.q21), ["RESOLVED"] * 4)
        self.assertEqual(self.github.hidden_as(q22), [None] * 2)


class Start(BoardTest):
    ARGS = ("start", "--title", "paging the PDP", "--topic", "How the PDP pages.", "--context", "It returns 10 today.")
    HOME_ID = "R_kgDOWA5P2Q"

    def host_of(self, *args):
        self.github.writes.clear()
        self.ok(*self.ARGS, *args)
        return self.github.writes[0]["repositoryId"]

    def test_creates_the_board_and_links_it_from_the_source_ticket(self):
        out = self.ok(*self.ARGS, "--source", "Mindera/Alfie-Home#39", "--waiting", "- Rollout: waits on Q1")
        board, comment = self.github.writes
        self.assertEqual((board["title"], board["repositoryId"], board["categoryId"]),
                         ("Grilling: paging the PDP", self.HOME_ID, "DIC_kwDOWA5P2c4DM4DT"))
        self.assertTrue(board["body"].startswith(
            f"> 🤖 Async grilling session, run with `/grill-async`. Started by @{self.github.viewer}. Source ticket: #39\n\n"
            "## Topic\n\nHow the PDP pages.\n\n## Context\n\nIt returns 10 today.\n\n## How to take part\n\n"
            "Agreements needed: 2\n\nRound 1\n\n"))
        self.assertTrue(board["body"].endswith(
            "## Open\n\nNo question is open.\n\n## Decisions so far\n\nNone yet.\n\n## Waiting\n\n- Rollout: waits on Q1"))
        self.assertEqual(comment["issue"], "Mindera/Alfie-Home#39")
        self.assertIn(NEW_BOARD, comment["body"])
        self.assertIn(f"Board: {NEW_BOARD}", out)

    def test_a_jira_ticket_starts_on_alfie_home_and_is_never_written_to(self):
        self.assertEqual(self.host_of("--source", "AF-134"), self.HOME_ID)
        board, = self.github.writes
        self.assertIn("Source ticket: [AF-134](https://mindera.atlassian.net/browse/AF-134)\n", board["body"])
        self.assertEqual(self.host_of("--source", "ALFMOB-7"), self.HOME_ID)

    def test_a_github_issue_starts_in_its_own_repo(self):
        self.assertEqual(self.host_of("--source", "Mindera/Alfie-iOS#12"), "R_Mindera/Alfie-iOS")
        board, comment = self.github.writes
        self.assertIn("Source ticket: #12\n", board["body"])
        self.assertEqual(comment["issue"], "Mindera/Alfie-iOS#12")
        self.assertEqual(self.host_of("--source", "https://github.com/Mindera/Alfie-Android/issues/5"),
                         "R_Mindera/Alfie-Android")

    def test_repo_overrides_the_host_of_either_source(self):
        self.assertEqual(self.host_of("--source", "AF-134", "--repo", "Alfie-iOS"), "R_Mindera/Alfie-iOS")
        self.assertEqual(self.host_of("--source", "Mindera/Alfie-iOS#12", "--repo", "Mindera/Alfie-Web"),
                         "R_Mindera/Alfie-Web")
        board, comment = self.github.writes
        self.assertIn("Source ticket: Mindera/Alfie-iOS#12\n", board["body"])
        self.assertEqual(comment["issue"], "Mindera/Alfie-iOS#12")

    def test_a_topic_with_no_ticket_starts_on_alfie_home(self):
        self.assertEqual(self.host_of(), self.HOME_ID)
        self.assertEqual(self.github.searched, [])

    def test_the_agent_cannot_name_the_host_or_a_ticket_without_its_repo(self):
        self.assertIn("--repo", self.refused("start", "Mindera/Alfie-BFF", *self.ARGS[1:]))
        self.assertIn("owner/repo#12", self.refused(*self.ARGS, "--source", "#39"))
        self.assertIn("owner/repo#12", self.refused(*self.ARGS, "--source", "the paging ticket"))
        self.assertIn("--repo", self.refused(*self.ARGS, "--repo", "Mindera/Alfie-iOS#12"))

    def test_stops_when_discussions_is_off_and_prints_the_command_to_turn_it_on(self):
        self.github.discussions_off.add("Mindera/Alfie-BFF")
        for command in (self.ARGS, ("where",)):
            err = self.refused(*command, "--source", "Mindera/Alfie-BFF#77")
            self.assertIn("Discussions is off for Mindera/Alfie-BFF", err)
            self.assertRegex(err, r"(?m)^    gh api -X PATCH repos/Mindera/Alfie-BFF -F has_discussions=true$")
        self.assertEqual(self.github.searched, [])

    def test_where_names_the_host_before_any_exploring_and_writes_nothing(self):
        out = self.ok("where", "--source", "AF-134")
        self.assertIn("Host repo: Mindera/Alfie-Home", out)
        self.assertIn("Discussions: on", out)
        self.assertIn("no board yet", out)
        self.assertIn("Host repo: Mindera/Alfie-iOS", self.ok("where", "--source", "AF-134", "--repo", "Alfie-iOS"))
        self.assertEqual(self.github.writes, [])

    def test_the_same_ticket_is_searched_in_home_ios_android_and_the_repo_given(self):
        self.ok("where", "--source", "AF-134")
        self.assertEqual(self.github.searched, ["Mindera/Alfie-Home", "Mindera/Alfie-iOS", "Mindera/Alfie-Android"])
        self.github.searched.clear()
        self.ok("where", "--source", "AF-134", "--repo", "Alfie-Web")
        self.assertEqual(self.github.searched, ["Mindera/Alfie-Home", "Mindera/Alfie-iOS", "Mindera/Alfie-Android",
                                                "Mindera/Alfie-Web"])

    def test_an_open_board_for_the_same_ticket_stops_start_with_its_url(self):
        url = self.github.earlier_board("Mindera/Alfie-iOS", 320, "[AF-134](https://mindera.atlassian.net/browse/AF-134)")
        for command in (self.ARGS, ("where",)):
            err = self.refused(*command, "--source", "AF-134")
            self.assertIn(url, err)
            self.assertIn("--abandon", err)

    def test_an_open_board_is_matched_on_a_github_ticket_however_it_is_written(self):
        url = self.github.earlier_board("Mindera/Alfie-Home", 15, "#39")
        self.assertIn(url, self.refused(*self.ARGS, "--source", "https://github.com/Mindera/Alfie-Home/issues/39"))
        other = self.github.earlier_board("Mindera/Alfie-Android", 9, "Mindera/Alfie-iOS#12")
        self.assertIn(other, self.refused(*self.ARGS, "--source", "mindera/alfie-ios#12"))

    def test_a_board_for_another_ticket_does_not_stop_start(self):
        self.github.earlier_board("Mindera/Alfie-Home", 15, "[AF-1340](https://mindera.atlassian.net/browse/AF-1340)")
        self.github.earlier_board("Mindera/Alfie-iOS", 16, "#39")
        self.github.earlier_board("Mindera/Alfie-Home", 17, "[AF-13](https://mindera.atlassian.net/browse/AF-13)")
        self.ok(*self.ARGS, "--source", "AF-134")
        self.ok(*self.ARGS, "--source", "Mindera/Alfie-Home#39")

    def test_a_closed_board_for_the_same_ticket_is_linked_from_the_context_of_a_fresh_board(self):
        abandoned = self.github.earlier_board(
            "Mindera/Alfie-Home", 15, "AF-134", closed_as="OUTDATED",
            comments=["🤖 ❓ **Q1** - **A**: b", "🤖 🚫 Abandoned: The scope moved to AF-140.", "Thanks"])
        finished = self.github.earlier_board("Mindera/Alfie-iOS", 320, "[AF-134](x)", closed_as="RESOLVED")
        where = self.ok("where", "--source", "AF-134")
        self.assertIn(f"{abandoned}, closed as outdated (abandoned: The scope moved to AF-140.)", where)
        out = self.ok(*self.ARGS, "--source", "AF-134")
        board, = self.github.writes
        context = board["body"].split("## Context\n\n")[1].split("\n\n## How to take part")[0]
        self.assertTrue(context.startswith("It returns 10 today.\n\n"))
        self.assertIn(f"- {abandoned}, closed as outdated (abandoned: The scope moved to AF-140.)", context)
        self.assertIn(f"- {finished}, closed as resolved (finished)", context)
        self.assertEqual(board["title"], "Grilling: paging the PDP")
        self.assertIn(f"Board: {NEW_BOARD}", out)

    def test_stops_when_a_repo_cannot_be_searched(self):
        self.github.unlisted.add("Mindera/Alfie-Android")
        code, out, err = self.run_board(*self.ARGS, "--source", "AF-134")
        self.assertEqual(code, 1, out + err)
        self.assertIn("Mindera/Alfie-Android", err)
        self.assertEqual(self.github.writes, [])

    def test_agreements_sets_the_number_on_a_new_board(self):
        self.ok(*self.ARGS, "--agreements", "1")
        self.assertIn("## How to take part\n\nAgreements needed: 1\n\n", self.github.writes[0]["body"])

    def test_dry_run_creates_nothing(self):
        out = self.ok(*self.ARGS, "--source", "Mindera/Alfie-Home#39", "--dry-run")
        self.assertEqual(self.github.writes, [])
        self.assertIn("--- would create the board \"Grilling: paging the PDP\" in Mindera/Alfie-Home ---", out)
        self.assertIn("--- would comment on Mindera/Alfie-Home#39 ---", out)


class NoJiraWrite(OpenBoard):
    def test_no_path_writes_to_a_jira_source_ticket(self):
        self.assertIn("Source ticket: [AF-134](https://mindera.atlassian.net/", self.github.board["body"])
        self.ok(*Start.ARGS, "--source", "AF-134")
        self.ok("settle", BOARD, "Q21", "In the response body.")
        self.ok("summary", BOARD)
        self.ok("finish", BOARD, "--docs-to-write", "Nothing.", "--ticket-text", "AF-134's title is wrong.",
                "--follow-up", "Alfie-BFF: page the variants")
        self.github.open_board()
        self.ok("read", BOARD, "--abandon", "Dropped.")
        self.assertEqual({w["write"] for w in self.github.writes}, {"board", "question", "reply", "body", "close"})
        self.assertEqual(self.github.other_requests, [])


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
        self.assertEqual((marker["under"], marker["body"]), (self.q21["id"], "🤖 ↪️ Asked again as Q22 (round 1)"))
        self.assertIn("Q22", out)

    def test_a_board_that_landed_is_not_created_twice(self):
        self.github.fail_next_write = "landed"
        out = self.ok(*Start.ARGS)
        self.assertIn("Checked GitHub: posted.", out)
        self.assertIn(f"Board: {NEW_BOARD}", out)
        self.assertEqual(len(self.written("board")), 1)

    def test_a_board_whose_creation_is_not_known_is_not_created_again(self):
        self.github.fail_next_write, self.github.reads_fail_after_a_write = "landed", True
        code, _, err = self.run_board(*Start.ARGS)
        self.assertEqual(code, 1)
        self.assertIn("not known whether", err)
        self.github.reads_fail = self.github.reads_fail_after_a_write = False
        out = self.ok(*Start.ARGS)
        self.assertIn("not created again", out)
        self.assertIn(f"Board: {NEW_BOARD}", out)
        self.assertEqual(len(self.written("board")), 1)

    def test_a_ticket_comment_that_was_lost_is_posted_by_the_same_start(self):
        start = (*Start.ARGS, "--source", "Mindera/Alfie-Home#39")
        self.github.fail_next_write = [None, "lost"]
        code, _, err = self.run_board(*start)
        self.assertEqual(code, 1)
        self.assertIn("Missing: the comment on the ticket.", err)
        out = self.ok(*start)
        self.assertIn(f"Board: {NEW_BOARD}", out)
        self.assertEqual(len(self.written("board")), 1)
        comment, = self.written("issue comment")
        self.assertEqual(comment["issue"], "Mindera/Alfie-Home#39")
        self.assertIn(NEW_BOARD, comment["body"])

    def test_another_start_for_a_ticket_with_an_open_board_is_still_refused(self):
        self.ok(*Start.ARGS, "--source", "Mindera/Alfie-Home#39")
        self.github.writes.clear()
        err = self.refused("start", "--title", "paging the PDP", "--topic", "How the PDP pages.", "--context",
                           "Another session.", "--source", "Mindera/Alfie-Home#39")
        self.assertIn(f"has an open board already: {NEW_BOARD}", err)

    def test_a_board_that_was_lost_is_reported_not_posted(self):
        self.github.fail_next_write = "lost"
        code, _, err = self.run_board(*Start.ARGS)
        self.assertEqual(code, 1)
        self.assertIn("Checked GitHub: not posted.", err)
        self.assertEqual(self.github.writes, [])


class FailedWriteChecks(OpenBoard):
    OLD_BOARD = "https://github.com/Mindera/Alfie-Home/discussions/12"
    SAID = "Something went wrong (HTTP 502)"

    def failed(self, *args):
        code, out, err = self.run_board(*args)
        self.assertEqual(code, 1, out + err)
        return out, err

    def test_a_lost_board_is_not_taken_for_an_older_board_of_the_same_title(self):
        self.github.recent_discussions.append({"title": "Grilling: paging the PDP", "url": self.OLD_BOARD})
        self.github.fail_next_write = "lost"
        out, err = self.failed(*Start.ARGS, "--source", "Mindera/Alfie-Home#39")
        self.assertIn("Checked GitHub: not posted.", err)
        self.assertNotIn(self.OLD_BOARD, out + err)
        self.assertEqual(self.github.writes, [])

    def test_a_landed_board_is_found_beside_an_older_board_of_the_same_title(self):
        self.github.recent_discussions.append({"title": "Grilling: paging the PDP", "url": self.OLD_BOARD})
        self.github.fail_next_write = "landed"
        self.assertIn(f"Board: {NEW_BOARD}", self.ok(*Start.ARGS))

    def test_a_lost_post_on_a_board_that_cannot_be_read_again_is_reported_as_not_known(self):
        for args in (("context", BOARD, "--waiting", "- Rollout: waits on Q21"),
                     ("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r")):
            self.github.fail_next_write, self.github.reads_fail = "lost", False
            self.github.reads_fail_after_a_write = True
            out, err = self.failed(*args)
            self.assertNotIn("unbound variable", err)
            self.assertIn("not known whether", err)
            self.assertIn("posts nothing twice", err)
            self.assertEqual(self.github.writes, [])

    def test_a_failed_write_shows_what_github_said(self):
        self.github.fail_next_write = "lost"
        self.assertIn(self.SAID, self.failed("ask", BOARD, "--title", "Page size", "--body", "b", "--recommend", "r")[1])
        self.github.fail_next_write = "lost"
        self.assertIn(self.SAID, self.failed("context", BOARD, "--waiting", "- Rollout: waits on Q21")[1])
        self.github.fail_next_write = [None, "lost"]
        self.assertIn(self.SAID, self.failed(*Start.ARGS, "--source", "Mindera/Alfie-Home#39")[1])
        self.github.fail_next_write = "landed"
        self.assertIn(self.SAID, self.ok("close", BOARD))

    def test_a_failed_hide_shows_what_github_said(self):
        self.github.comment("🤖 ✅ Settled (round 2): In the response body.", under=self.q21)
        self.github.board["body"] = self.github.board["body"].replace(
            "## How to take part\n", "## How to take part\n\nRound 5\n")
        self.github.permissions = {"percy-ng": "admin"}
        self.github.fail_next_write = [None, "lost"]
        err = self.failed("context", BOARD)[1]
        self.assertIn("while hiding Q21", err)
        self.assertIn(self.SAID, err)

    def test_ticket_comments_that_cannot_be_listed_stop_the_comment(self):
        self.github.issue_comments_unlisted = True
        out, err = self.failed(*Start.ARGS, "--source", "Mindera/Alfie-Home#39")
        self.assertIn("could not list the comments of Mindera/Alfie-Home#39", err)
        self.assertEqual(self.written("issue comment"), [])
        self.assertIn(self.SAID, err)

    def test_a_read_whose_round_write_failed_but_landed_keeps_its_marks(self):
        self.github.permissions = {"percy-ng": "admin"}
        self.q21["reactions"] = thumbs("percy-ng")
        self.github.comment("C, after all", login="nhathoang-mindera", at="2027-01-05T10:00:00Z", under=self.q21)
        self.github.fail_next_write = "landed"
        thread = self.section(self.ok("read", BOARD), "Q21 ")
        self.assertIn("👍 on the question: @percy-ng team", thread)
        self.assertIn("- NEW @nhathoang-mindera team 2027-01-05T10:00:00Z", thread)


class ScriptFault(OpenBoard):
    def test_a_fault_in_the_script_is_not_blamed_on_github(self):
        self.github.board["body"] = None
        code, out, err = self.run_board("read", BOARD)
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("GitHub could not read", err)
        self.assertIn("fault in board.sh", err)
        self.assertEqual(self.github.writes, [])


class LongBoard(OpenBoard):
    def fill(self, replies, size):
        for n in range(replies):
            self.github.comment(f"reply {n} " + "long words " * (size // 11), login="percy-ng", under=self.q21)

    def test_a_board_with_long_replies_is_read_whole(self):
        self.fill(40, 10_000)
        thread = self.section(self.ok("read", BOARD), "Q21 ")
        self.assertIn("reply 39 long words", thread)
        self.assertGreater(len(thread), 400_000)

    def test_a_board_past_what_the_machine_carries_says_so(self):
        self.fill(40, 200_000)
        code, out, err = self.run_board("settle", BOARD, "Q21", "In the response body.")
        self.assertEqual(code, 1, out + err[:2000])
        self.assertNotIn("GitHub could not read", err)
        self.assertIn("more text than", err)
        self.assertIn("Nothing was posted", err)
        self.assertEqual(self.github.writes, [])


class Arguments(BareQuestion):
    inherited_env = {"GA_AGREEMENTS": "1", "GA_TOPIC": "LEAKED", "GA_ALL": "1"}

    def test_settings_left_in_the_environment_are_not_taken(self):
        self.reply("B", "percy-ng")
        self.assertIn("Q21 has 1 of 2", self.refused("settle", BOARD, "Q21", "B"))
        self.ok("context", BOARD)
        self.assertNotIn("LEAKED", self.github.board["body"])

    def test_a_decision_may_start_with_two_dashes(self):
        self.github.backed(self.q21, "percy-ng", "nhathoang-mindera")
        self.ok("settle", BOARD, "Q21", "--no-cache stays the default")
        self.assertEqual(self.github.posts()[0]["body"], "🤖 ✅ Settled (round 1): --no-cache stays the default")
        self.github.writes.clear()
        self.assertIn("--force", self.refused("fact", BOARD, "Q21", "a fact", "--force"))

    def test_a_missing_or_unknown_command_prints_the_usage_without_calling_github(self):
        self.assertIn("Usage", self.refused("delete", BOARD))
        self.assertIn("Usage", self.refused())
        self.assertIn("--agreements", self.refused("context", BOARD, "--agreements", "0"))
        self.assertEqual(self.github.requests, 0)


if __name__ == "__main__":
    unittest.main()
