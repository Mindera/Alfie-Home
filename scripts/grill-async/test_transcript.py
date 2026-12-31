import os
import shutil
import stat
import subprocess
import tempfile
import unittest

from test_board import BOARD, BoardTest

REPO = "Mindera/Alfie-Home"
RUN = "https://github.com/Mindera/Alfie-Home/actions/runs/4242"
SESSION = '{"type":"assistant","text":"private code: let secret = 42"}\n{"type":"result","input_tokens":77000}\n'


class Transcript(BoardTest):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp(prefix="transcript")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.session = os.path.join(self.dir, "session", "session.jsonl")
        self.upload = os.path.join(self.dir, "upload")
        self.opened = os.path.join(self.dir, "opened.jsonl")
        os.makedirs(os.path.dirname(self.session))
        with open(self.session, "w") as file:
            file.write(SESSION)
        self.github.permissions = {"percy-ng": "write", "nhathoang-mindera": "admin", "a-reader": "read"}

    def ssh_key(self, name, kind="ed25519"):
        path = os.path.join(self.dir, name)
        subprocess.run(["ssh-keygen", "-q", "-t", kind, "-N", "", "-C", name, "-f", path], check=True)
        with open(path + ".pub") as public:
            return path, public.read().strip()

    def teammate(self, login, kind="ed25519"):
        path, public = self.ssh_key(login, kind)
        self.github.ssh_keys[login] = [public]
        return path

    def lock(self):
        return self.run_board("lock", BOARD, self.session, "--to", self.upload)

    def locked(self):
        out = self.ok("lock", BOARD, self.session, "--to", self.upload)
        self.github.artifact(REPO, 4242, self.upload)
        return out

    def locked_for_percy(self):
        percy = self.teammate("percy-ng")
        self.locked()
        return percy

    def open_with(self, key):
        return self.run_board("transcript", RUN, "--key", key, "--to", self.opened)

    def uploaded(self):
        return sorted(os.listdir(self.upload)) if os.path.isdir(self.upload) else []

    def assert_opens_for(self, key):
        code, out, err = self.open_with(key)
        self.assertEqual(code, 0, out + err)
        with open(self.opened) as file:
            self.assertEqual(file.read(), SESSION)
        os.remove(self.opened)

    def assert_not_saved(self):
        code, out, err = self.lock()
        self.assertEqual(code, 1, out + err)
        self.assertIn("transcript not saved", err.lower())
        self.assertEqual(self.uploaded(), [])
        return err


class LockAndOpen(Transcript):
    def test_a_locked_transcript_opens_again_with_a_teammates_ssh_key(self):
        percy = self.teammate("percy-ng")
        nhat = self.teammate("nhathoang-mindera")
        out = self.locked()
        self.assertIn("@nhathoang-mindera, @percy-ng", out)
        self.assertEqual(self.uploaded(), ["session.jsonl.age"])
        with open(os.path.join(self.upload, "session.jsonl.age"), "rb") as file:
            self.assertNotIn(b"secret", file.read())
        self.assert_opens_for(percy)
        self.assert_opens_for(nhat)

    def test_a_teammate_whose_key_was_not_in_the_list_is_told_the_fix(self):
        self.teammate("percy-ng")
        self.locked()
        late, _ = self.ssh_key("joined-later")
        code, out, err = self.open_with(late)
        self.assertEqual(code, 2, out + err)
        self.assertIn("not among the keys", err)
        self.assertIn("https://github.com/settings/keys", err)
        self.assertIn("later runs only", err)
        self.assertFalse(os.path.exists(self.opened))

    def test_a_teammate_whose_ssh_keys_github_does_not_give_is_named(self):
        percy = self.teammate("percy-ng")
        self.teammate("nhathoang-mindera")
        self.github.keys_unlisted = {"nhathoang-mindera"}
        out = self.locked()
        self.assertIn("locked for 1 teammate: @percy-ng.", out)
        self.assertIn("GitHub did not give their SSH keys, so they cannot open it: @nhathoang-mindera.", out)
        self.assert_opens_for(percy)

    def test_a_login_without_write_access_is_not_in_the_key_list(self):
        self.teammate("percy-ng")
        reader = self.teammate("a-reader")
        out = self.locked()
        self.assertIn("locked for 1 teammate: @percy-ng.", out)
        self.assertNotIn("a-reader", out)
        code, out, err = self.open_with(reader)
        self.assertEqual(code, 2, out + err)
        self.assertIn("not among the keys", err)

    def test_an_unsupported_key_type_is_skipped(self):
        rsa = self.teammate("percy-ng", "rsa")
        ecdsa = self.teammate("nhathoang-mindera", "ecdsa")
        out = self.locked()
        self.assertIn("locked for 1 teammate: @percy-ng.", out)
        self.assertIn("No ssh-ed25519 or ssh-rsa key on GitHub, so they cannot open it: @nhathoang-mindera.", out)
        code, out, err = self.open_with(ecdsa)
        self.assertEqual(code, 2, out + err)
        self.assertIn("is an ecdsa-sha2-nistp256 key", err)
        self.assertIn("not among the keys", err)
        self.assertIn("https://github.com/settings/keys", err)
        self.assertFalse(os.path.exists(self.opened))
        self.assert_opens_for(rsa)

    def test_the_callers_own_ssh_key_is_used_when_none_is_named(self):
        percy = self.teammate("percy-ng")
        self.locked()
        os.mkdir(os.path.join(self.github.dir, ".ssh"))
        shutil.copy(percy, os.path.join(self.github.dir, ".ssh", "id_ed25519"))
        out = self.ok("transcript", RUN, "--to", self.opened)
        self.assertIn(self.opened, out)
        with open(self.opened) as file:
            self.assertEqual(file.read(), SESSION)

    def test_a_usable_key_opens_it_beside_one_of_an_unsupported_type(self):
        rsa = self.teammate("percy-ng", "rsa")
        ecdsa, _ = self.ssh_key("other", "ecdsa")
        self.locked()
        os.mkdir(os.path.join(self.github.dir, ".ssh"))
        shutil.copy(ecdsa, os.path.join(self.github.dir, ".ssh", "id_ed25519"))
        shutil.copy(rsa, os.path.join(self.github.dir, ".ssh", "id_rsa"))
        self.ok("transcript", RUN, "--to", self.opened)
        with open(self.opened) as file:
            self.assertEqual(file.read(), SESSION)

    def test_a_run_is_also_named_by_repo_and_id(self):
        percy = self.teammate("percy-ng")
        self.locked()
        self.ok("transcript", "Mindera/Alfie-Home#4242", "--key", percy, "--to", self.opened)
        with open(self.opened) as file:
            self.assertEqual(file.read(), SESSION)

    def test_the_opened_transcript_is_readable_by_its_owner_alone(self):
        percy = self.teammate("percy-ng")
        self.locked()
        self.assertEqual(self.open_with(percy)[0], 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.opened).st_mode), 0o600)

    def test_every_page_of_the_write_access_list_is_locked_for(self):
        self.teammate("percy-ng")
        nhat = self.teammate("nhathoang-mindera")
        self.github.permissions["zoe-last"] = "write"
        zoe = self.teammate("zoe-last")
        self.github.page_size = 1
        self.assertIn("locked for 3 teammates: @nhathoang-mindera, @percy-ng, @zoe-last.", self.locked())
        self.assert_opens_for(nhat)
        self.assert_opens_for(zoe)

    def test_opening_a_transcript_posts_nothing(self):
        percy = self.teammate("percy-ng")
        self.locked()
        self.github.rest_calls.clear()
        self.assert_opens_for(percy)
        self.assertEqual(self.github.writes, [])
        self.assertEqual(self.github.other_requests, [])
        self.assertEqual({method for method, path in self.github.rest_calls}, {"GET"})


class NotSaved(Transcript):
    def test_no_usable_key_at_all_saves_nothing(self):
        self.teammate("percy-ng", "ecdsa")
        self.assertIn("ssh-ed25519 or ssh-rsa", self.assert_not_saved())

    def test_a_failed_encryption_leaves_no_unlocked_file_to_upload(self):
        self.teammate("percy-ng")
        tools = os.path.join(self.dir, "tools")
        os.mkdir(tools)
        with open(os.path.join(tools, "age"), "w") as age:
            age.write('#!/bin/sh\nwhile [ $# -gt 1 ]; do [ "$1" = -o ] && out=$2; shift; done\n'
                      'cp "$1" "$out"\necho "age: disk full" >&2\nexit 1\n')
        os.chmod(os.path.join(tools, "age"), 0o755)
        self.inherited_env = {"PATH": tools + os.pathsep + self.github.env["PATH"]}
        self.assertIn("age: disk full", self.assert_not_saved())

    def test_a_write_access_list_github_does_not_give_saves_nothing(self):
        self.teammate("percy-ng")
        self.github.collaborators_unlisted = True
        self.assertIn("GitHub did not list who has write access on Mindera/Alfie-Home", self.assert_not_saved())

    def test_ssh_keys_github_does_not_give_save_nothing_and_say_so(self):
        self.teammate("percy-ng")
        self.github.keys_unlisted = {"percy-ng", "nhathoang-mindera"}
        err = self.assert_not_saved()
        self.assertIn("GitHub did not give the SSH keys of @nhathoang-mindera, @percy-ng", err)
        self.assertNotIn("has an ssh-ed25519 or ssh-rsa key", err)

    def test_an_upload_folder_that_already_holds_a_file_is_refused(self):
        self.teammate("percy-ng")
        os.mkdir(self.upload)
        with open(os.path.join(self.upload, "left-over.jsonl"), "w") as file:
            file.write(SESSION)
        code, out, err = self.lock()
        self.assertEqual(code, 2, out + err)
        self.assertIn("already holds left-over.jsonl", err)
        self.assertIn("Transcript not saved", err)
        self.assertIn("Nothing was locked", err)
        self.assertEqual(self.uploaded(), ["left-over.jsonl"])

    def test_lock_without_an_upload_folder_is_refused(self):
        self.teammate("percy-ng")
        code, out, err = self.run_board("lock", BOARD, self.session)
        self.assertEqual(code, 2, out + err)
        self.assertIn("lock needs --to <folder>", err)
        self.assertIn("Transcript not saved", err)

    def test_a_transcript_that_is_no_file_is_refused_as_not_saved(self):
        err = self.refused("lock", BOARD, os.path.join(self.dir, "none.jsonl"), "--to", self.upload)
        self.assertIn("is no file", err)
        self.assertIn("Transcript not saved", err)
        self.assertEqual(self.uploaded(), [])

    def assert_refused_inside(self, folder):
        self.teammate("percy-ng")
        code, out, err = self.run_board("lock", BOARD, os.path.join(folder, "session.jsonl"), "--to", folder)
        self.assertEqual(code, 2, out + err)
        self.assertIn("nothing unlocked may be there", err)
        self.assertIn("Transcript not saved", err)
        self.assertEqual(os.listdir(folder), ["session.jsonl"])

    def test_a_transcript_inside_the_upload_folder_is_refused(self):
        self.assert_refused_inside(os.path.dirname(self.session))

    def test_a_transcript_inside_an_upload_folder_named_like_a_pattern_is_refused(self):
        folder = os.path.join(self.dir, "a[1] *?")
        os.mkdir(folder)
        shutil.copy(self.session, folder)
        self.assert_refused_inside(folder)


class Gone(Transcript):
    def assert_gone(self):
        key, _ = self.ssh_key("percy-ng")
        code, out, err = self.open_with(key)
        self.assertEqual(code, 2, out + err)
        self.assertIn("90 days", err)
        self.assertFalse(os.path.exists(self.opened))
        return err

    def test_an_artifact_past_its_90_days_is_gone(self):
        self.github.artifact(REPO, 4242, expired=True)
        self.assertIn("have passed", self.assert_gone())

    def test_a_gone_transcript_is_not_blamed_on_the_key(self):
        self.github.artifact(REPO, 4242, expired=True)
        ecdsa, _ = self.ssh_key("other", "ecdsa")
        for key in (["--key", ecdsa], []):
            err = self.refused("transcript", RUN, "--to", self.opened, *key)
            self.assertIn("90 days, and they have passed", err)
            self.assertNotIn("settings/keys", err)

    def test_a_run_with_no_transcript_says_so(self):
        self.github.artifact(REPO, 4242, self.dir, name="something-else")
        self.assertIn("transcript not saved", self.assert_gone())

    def test_a_run_github_cannot_read_fails(self):
        self.github.artifacts_unlisted = True
        code, out, err = self.open_with(self.ssh_key("percy-ng")[0])
        self.assertEqual(code, 1, out + err)
        self.assertIn("GitHub could not read Mindera/Alfie-Home run 4242", err)

    def test_a_transcript_github_does_not_hand_over_fails(self):
        percy = self.teammate("percy-ng")
        self.locked()
        self.github.downloads_fail = True
        code, out, err = self.open_with(percy)
        self.assertEqual(code, 1, out + err)
        self.assertIn("GitHub could not download the transcript of Mindera/Alfie-Home run 4242", err)
        self.assertFalse(os.path.exists(self.opened))

    def test_an_artifact_without_a_locked_file_fails(self):
        self.github.artifact(REPO, 4242, os.path.dirname(self.session))
        code, out, err = self.open_with(self.ssh_key("percy-ng")[0])
        self.assertEqual(code, 1, out + err)
        self.assertIn("holds no locked transcript", err)
        self.assertFalse(os.path.exists(self.opened))


class Refused(Transcript):
    def test_a_run_named_any_other_way_is_refused(self):
        for run in ("4242", "Mindera/Alfie-Home", "https://github.com/Mindera/Alfie-Home/pull/53"):
            self.assertIn("Name the run by its URL", self.refused("transcript", run, "--to", self.opened))
        self.assertEqual(self.github.rest_calls, [])

    def test_no_ssh_key_to_open_with_is_refused(self):
        self.locked_for_percy()
        err = self.refused("transcript", RUN, "--to", self.opened)
        self.assertIn("No SSH key at ~/.ssh/id_ed25519 or ~/.ssh/id_rsa", err)
        self.assertIn("--key <SSH private key>", err)
        self.assertIn("add an ssh-ed25519 or ssh-rsa key of yours on GitHub, at https://github.com/settings/keys", err)
        self.assertIn("later runs only", err)

    def test_a_folder_to_write_to_is_refused_with_nothing_put_in_it(self):
        percy = self.locked_for_percy()
        os.mkdir(self.opened)
        err = self.refused("transcript", RUN, "--key", percy, "--to", self.opened)
        self.assertIn("--to takes the file to write the transcript to", err)
        self.assertIn("is a folder", err)
        self.assertEqual(os.listdir(self.opened), [])

    def test_a_file_already_there_is_not_overwritten(self):
        percy = self.locked_for_percy()
        with open(self.opened, "w") as file:
            file.write("mine")
        err = self.refused("transcript", RUN, "--key", percy, "--to", self.opened)
        self.assertIn("is already there", err)
        with open(self.opened) as file:
            self.assertEqual(file.read(), "mine")

    def test_a_key_that_is_no_file_is_refused(self):
        self.locked_for_percy()
        self.assertIn("is no file", self.refused("transcript", RUN, "--key", os.path.join(self.dir, "none")))


class WithoutAge(Transcript):
    def setUp(self):
        super().setUp()
        self.percy = self.locked_for_percy()
        shutil.rmtree(self.upload)
        tools = os.path.join(self.dir, "tools")
        os.mkdir(tools)
        for folder in reversed(self.github.env["PATH"].split(os.pathsep)):
            for name in os.listdir(folder) if os.path.isdir(folder) else ():
                if name != "age":
                    link = os.path.join(tools, name)
                    if os.path.lexists(link):
                        os.remove(link)
                    os.symlink(os.path.join(folder, name), link)
        self.inherited_env = {"PATH": tools}

    def test_lock_saves_nothing(self):
        self.assertIn("age is not installed", self.assert_not_saved())

    def test_transcript_fails_and_names_age(self):
        code, out, err = self.open_with(self.percy)
        self.assertEqual(code, 1, out + err)
        self.assertIn("transcript needs age, and it is not installed", err)
        self.assertFalse(os.path.exists(self.opened))


class Help(Transcript):
    def test_the_help_describes_lock_and_transcript(self):
        code, out, err = self.run_unstamped("--help")
        self.assertEqual(code, 0, err)
        self.assertIn("lock <board> <transcript file> --to <folder>", out)
        self.assertIn("transcript <run> [--key <SSH private key>] [--to <file>]", out)
        self.assertIn("90 days", out)
        self.assertIn("posts nothing", out)
        self.assertEqual(self.github.requests, 0)


if __name__ == "__main__":
    unittest.main()
