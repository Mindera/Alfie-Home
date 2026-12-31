# grill-async board script tests

Tests for [`board.sh`](../../.agents/skills/grill-async/board.sh), the script every `/grill-async` run reads and
writes its board through (`test_board.py`) and locks and opens a transcript with (`test_transcript.py`), and
the check that a change to the skill folder raised its version stamp.

**No test touches GitHub.** The `grill-async board script` workflow runs both on every pull request that
changes the skill folder, this folder or the workflow. It runs the tests twice: on the runner's `gh`, and on
`gh` 2.93.0, the oldest version the script supports. An older `gh` bundles an older jq that rejects newer syntax.
Both run `age` 1.4.0, pinned in the workflow: `transcript` tells a key the transcript was not locked for by
that version's "no identity matched" error, and any other wording gives age's own error with exit 1.

## Run it locally

Needs `gh`, `python3`, `git`, `age` and `ssh-keygen`. No login is used. The tests use the first `gh` on `PATH`,
so an older release binary put first runs them on that version.

```bash
python3 -m unittest discover -s scripts/grill-async
python3 scripts/grill-async/check_stamp.py origin/main
```

The first takes a minute or two. One class or one test:

```bash
cd scripts/grill-async && python3 -m unittest test_board.Finish
```

## The stand-in

`github_stand_in.py` is a local GitHub. The real `gh` talks to it, so the script's own `gh` calls and jq run
unchanged: `GH_HOST=github.localhost` makes `gh` use plain HTTP, and `http_unix_socket` in a throwaway
`GH_CONFIG_DIR` sends that HTTP to the stand-in's socket.

It starts from `fixtures/alfie-home-19.json`, a saved copy of a real board, and each test lays its case on
top: `open_board()`, `ask()`, `comment()`, `issue()`, `earlier_board()`, `permissions`, `ssh_keys`,
`artifact()`.

| To test | Use |
| --- | --- |
| What a command sent | `writes`, one record per write, in order |
| A write GitHub fails | `fail_next_write = "lost"` (never applied) or `"landed"` (applied, answered with an error); a list fails the command's writes in turn, `None` for one that works |
| A board that cannot be read | `reads_fail`, or `reads_fail_after_a_write` for the check after a failed write |
| A reply or 👍 that lands after a `read` | `at=` later than everything on the board at that `read`; the script compares GitHub's times only, never the local clock |
| What `lock` would upload | the folder given as `--to`; `artifact()` puts it on a run for `transcript`, `expired=True` for one past its days |
| A REST list GitHub fails | `collaborators_unlisted`, `keys_unlisted` (the logins), `artifacts_unlisted`, `downloads_fail` |
| A REST list in pages | `page_size` |
| Which REST calls a command made | `rest_calls`, one `(method, path)` each |
| A folder that differs from `main` | `skill_files`, what `main` holds, loaded from the local skill folder |

A new query, mutation or REST path in the script needs its branch in the stand-in.

## The version stamp

A change under `.agents/skills/grill-async/` raises the stamp to the same new value in the `Version stamp:`
line of `SKILL.md` and the `STAMP=` line of `board.sh`. `check_stamp.py <base>` fails when it did not.
