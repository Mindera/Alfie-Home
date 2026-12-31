#!/usr/bin/env bash
# The board script of /grill-async: every fixed step on a board, one GitHub Discussion.
# Needs only `gh`; lock and transcript also need `age`, and transcript `ssh-keygen`. All JSON work rides on `gh --jq`.
set -euo pipefail

# Raise this with the "Version stamp" line of SKILL.md in every change to this folder.
STAMP="2026-12-31d"

DEFAULT_AGREEMENTS=2
MAX_FACTS=2
HIDE_AFTER_ROUNDS=3
THUMBS_READ=20
ENV_CHUNK=100000
ARTIFACT="grill-async-transcript"
KEEP_DAYS=90
KEY_TYPES="ssh-ed25519 or ssh-rsa"
KEYS_PAGE="https://github.com/settings/keys"

unset ${!GA_@}

usage() {
  cat <<EOF
Usage: board.sh --stamp <version stamp> [--dry-run] [--dev] <command> ...

  read <board> [the driver's other arguments, word for word]
  read <board> --all | Q<n>
  where [--source <ticket>] [--repo <name>]
  start --title <t> --topic <text> --context <text> [--waiting <text>] [--source <ticket>]
        [--repo <name>] [--agreements <N>]
  ask <board> --title <t> --body <text> --recommend <text> [--from C<k> [--backs <answer>]]
  fact <board> Q<n> <text> [--recommend <the new recommendation>]
  propose <board> Q<n> <decision>
  settle <board> Q<n> <decision>
  reask <board> Q<n> --title <t> --body <text> --recommend <text>
  reopen <board> Q<n> [--because <text>]
  withdraw <board> Q<n>
  summary <board> [--intro <text>]
  context <board> [--topic <text>] [--context <text>] [--waiting <text>] [--agreements <N>]
  close <board>
  finish <board> [--docs-to-write <text>] [--ticket-text <text>] [--follow-up "<repo>: <ticket>"]...
        [--next-step <text>] [--map-line <the decision in one line>]
  lock <board> <transcript file> --to <folder>
  transcript <run> [--key <SSH private key>] [--to <file>]

<board> is a discussion URL or <owner/repo>#<number>. A question is named by its number, Q7.
A text value of @<path> is read from that file. --dry-run shows each post without sending it.
read takes what the driver typed beside the board: --agreements <N> sets the number first,
--abandon "<reason>" posts the reason, closes the board as outdated and tells a GitHub source
ticket, --dev is below. Anything else is refused with nothing read or posted.
read <board> starts a round, one for each run: it writes Round <k> to the board body, and each
marker that closes a thread records its round. It prints a closed thread as one line, or in full
when a team reply or 👍 is newer than the closing marker, and shows such a thread again when it
was hidden. read --all prints every thread in full and read Q<n> that one; they start no round.
read <board> also writes Read up to <time> to the board body, the newest comment or 👍 it read.
settle, reask, withdraw and ask --from are refused while their thread holds a team reply or 👍
newer than that: the run was not shown it, so the thread waits for the next run's read. finish
is refused the same way over one anywhere on the board, a new team comment included. A board
with no Read up to line, one no read has run on since this rule, refuses none of them for it,
and neither does --dry-run, whose read records nothing.
context ends a run: it hides a closed thread, question and replies, once the round is $HIDE_AFTER_ROUNDS or more
past its marker's round with no team reply or 👍 since. Settled threads are hidden as resolved,
the others as outdated. reopen shows a hidden thread again first. A thread whose marker records
no round is never hidden.
--agreements sets how many teammates must take part before settle works: $DEFAULT_AGREEMENTS on a new board, and
on a later run the new number holds for every open question. A teammate counts once per
question, by a reply or a 👍. fact --recommend drops the question's earlier replies and 👍 from
that count. A thread takes $MAX_FACTS facts; reask puts them into the new question.
fact, propose, settle and reask are refused on a closed question.
--source is a GitHub issue (owner/repo#12 or its URL) or a Jira key (AF-134). The board starts in
the issue's repo, or on Mindera/Alfie-Home for a Jira key or no ticket; --repo, from the driver
only, overrides that. where and start stop when Discussions is off there or the ticket has an
open board, and start links the ticket's closed boards in Context. start run again with the
same arguments after a failure, before anything else changed the board, takes up the board it
created and posts what is still missing.
ask --from C<k> asks a team comment, named as read prints it, as a question; --backs is the
answer that comment states, and counts its author once.
withdraw works when the teammate who started the board, or the one whose comment became the
question, replied "withdraw" in its thread. That right follows the question when it is asked again.
finish posts one resolution as the last comment on the board and on a GitHub source ticket,
then closes the board as resolved. It is refused while a question is open or the 🏁 summary is
missing. The script lists the decisions; the options carry the rest:
the glossary terms and ADRs still to write, the source ticket's title or description text that is
now wrong, each agreed follow-up ticket with its repo, the next step. It creates and edits
nothing else. A wayfinder source ticket is also closed, and --map-line, needed for it, is added
with the ticket's link to the map's Decisions so far.
lock is the job's step, not the agent's: it locks a run's saved session with age for the GitHub
SSH keys of every teammate with write access on the board's repo, and writes the locked file
alone to --to, the folder the job uploads as the artifact $ARTIFACT, and refuses a
folder that already holds anything. It takes $KEY_TYPES keys and skips the
other types. With no such key at all, when GitHub does not give the keys, or when the
locking fails, it says "Transcript not saved", leaves nothing in that folder and exits 1. A
call it refuses says "Transcript not saved" too, and exits 2.
transcript downloads that artifact of a run and unlocks it with your SSH key: --key, else
~/.ssh/id_ed25519 and ~/.ssh/id_rsa. <run> is the run's URL or <owner/repo>#<run id>. It writes
the transcript to --to, else to a file in this folder, never over a file that is there, and
posts nothing. A key that was not on your GitHub account when the run saved the transcript does
not open it: add one at $KEYS_PAGE, which works for later runs only. An
artifact is kept $KEEP_DAYS days, and then the transcript is gone. Both commands need age.
--stamp takes the version stamp written in SKILL.md, beside this script.
Every command first compares this folder with origin/main of Mindera/Alfie-Home and stops when
they differ. --dev lets a differing folder run, to try a skill change before it merges.
Exit codes: 0 done, 1 GitHub or this script failed, 2 refused.
EOF
}

die() {
  echo "$2" >&2
  exit "$1"
}

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
SNAP="$WORK/snapshot"

COMMENT_FIELDS='fragment C on DiscussionComment{id url body createdAt isMinimized author{login} authorAssociation
  reactions(first:'"$THUMBS_READ"',content:THUMBS_UP){pageInfo{hasNextPage} nodes{createdAt user{login}}}}'

BOARD_QUERY='query($owner:String!,$repo:String!,$number:Int!,$endCursor:String){
  viewer{login}
  repository(owner:$owner,name:$repo){discussion(number:$number){
    id number title body url closed stateReason createdAt lastEditedAt author{login}
    comments(first:50,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{
      ...C replies(first:50){pageInfo{hasNextPage endCursor} nodes{...C}}}}}}}
'"$COMMENT_FIELDS"

REPLIES_QUERY='query($id:ID!,$endCursor:String){node(id:$id){... on DiscussionComment{
  id replies(first:50,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{...C}}}}}
'"$COMMENT_FIELDS"

SHARED_JQ='
def unix_lines: values |= gsub("\r\n"; "\n");
def team_association: IN("OWNER", "MEMBER", "COLLABORATOR");
def github_source: [capture("Source ticket: (?<repo>[\\w.-]+/[\\w.-]+)?#(?<n>[0-9]+)")][0];
'

# A page of the board becomes one base64 record per line, plus plain "more-..." and "thumb" lines.
PAGE_JQ="$SHARED_JQ"'
def item: {id, url, body: (.body | unix_lines), createdAt, hidden: .isMinimized, login: (.author.login // "ghost"), assoc: .authorAssociation,
  thumbs: [.reactions.nodes[] | {login: (.user.login // "ghost"), at: .createdAt}],
  thumbsMore: .reactions.pageInfo.hasNextPage};
def record: @json | @base64;
def more_replies: select(.replies.pageInfo.hasNextPage) | "more-replies \(.id) \(.replies.pageInfo.endCursor)";
def thumb_logins: .reactions.nodes[] | "thumb \(.user.login // "ghost")";
if .data.node then
  .data.node
  | ({type: "replies", of: .id, replies: [.replies.nodes[] | item]} | record),
    more_replies, (.replies.nodes[] | thumb_logins)
else
  .data.viewer.login as $viewer
  | (.data.repository.discussion // error("no such discussion"))
  | ({type: "board", id, number, title, body: (.body | unix_lines), url, closed, stateReason, createdAt, editedAt: .lastEditedAt,
      startedBy: (.author.login // "ghost"), viewer: $viewer, repo: $ENV.GA_REPO} | record),
    (.comments.nodes[]
      | ((item + {type: "comment", replies: [.replies.nodes[] | item]}) | record),
        more_replies, thumb_logins, (.replies.nodes[] | thumb_logins)),
    (.comments.pageInfo | select(.hasNextPage) | "more-comments \(.endCursor)")
end'

LIB_JQ="$SHARED_JQ
def default_agreements: $DEFAULT_AGREEMENTS;
def max_facts: $MAX_FACTS;
def hide_after_rounds: $HIDE_AFTER_ROUNDS;
def thumbs_read: $THUMBS_READ;
"'
def records:
  [$ENV | to_entries[] | select(.key | startswith("GA_SNAP_")) | {i: (.key[8:] | tonumber), v: .value}]
  | sort_by(.i) | map(.v) | join("") | split(".") | map(select(length > 0) | @base64d | fromjson);

def team: .assoc | team_association;
def mark: if team | not then "outsider" elif .body | startswith("🤖") then "agent" else "team" end;
def block($pad): split("\n") | map(if . == "" then "" else $pad + . end) | join("\n");
def plural($one): if . == 1 then "1 \($one)" else "\(.) \($one | sub("y$"; "ie"))s" end;

def question:
  [.body | capture("^🤖 ❓ \\*\\*Q(?<n>[0-9]+)\\*\\* - \\*\\*(?<title>.+?)\\*\\*(?<rest>[\\s\\S]*)$")][0]
  | if . == null then {}
    else (.rest | sub("^:\\s*"; "") | split("\n\n➡️ ")) as $parts
      | {n: (.n | tonumber), title,
         text: (if ($parts | length) > 1 then $parts[:-1] | join("\n\n➡️ ") else $parts[0] end),
         rec: (if ($parts | length) > 1 then $parts[-1] else "" end)}
    end;

def marker_round: [split("\n")[0] | capture("\\(round (?<k>[0-9]+)\\)").k | tonumber][0];

def status:
  reduce (.replies[] | select(.mark == "agent")) as $r ({status: "open"};
    if $r.body | startswith("🤖 ✅ Settled") then
      {status: "settled", closedAt: $r.createdAt, round: ($r.body | split(":")[0] | marker_round),
       decision: ($r.body | ltrimstr("🤖 ✅ Settled") | sub("^[^:\\n]*:\\s*"; "") | split("\n")[0])}
    elif $r.body | startswith("🤖 ↪") then
      {status: "reasked", closedAt: $r.createdAt, round: ($r.body | marker_round), successor: ([$r.body | capture("as Q(?<n>[0-9]+)")][0].n)}
    elif $r.body | startswith("🤖 🚫 Withdrawn") then
      {status: "withdrawn", closedAt: $r.createdAt, round: ($r.body | marker_round), by: ([$r.body | capture("by @(?<login>[\\w-]+)").login][0])}
    elif $r.body | startswith("🤖 🔄 Reopened") then {status: "open", closedAt: $r.createdAt}
    else . end);

def asked_as:
  [.replies[] | select(.mark == "agent") | .createdAt as $at | .body
    | capture("^🤖 ↪\\S* Asked as Q(?<n>[0-9]+)( \\(round (?<round>[0-9]+)\\))?(\\. This comment counts as @\\S+ agreement for: (?<backs>[\\s\\S]*))?$")
    | . + {at: $at}]
  | last | select(. != null) | .n |= tonumber | if .round then .round |= tonumber else . end;

def model:
  records as $records
  | ($records | map(select(.type == "board"))[0]) as $board
  | ($records | map(select(.type == "replies")) | group_by(.of)
      | map({key: .[0].of, value: (map(.replies) | add)}) | from_entries) as $more
  | ($records | map(select(.type == "perm")) | map({key: .login, value: .team}) | from_entries) as $perm
  | [$records[] | select(.type == "comment") | .replies += ($more[.id] // [])] as $comments
  | ([($comments[] | ., .replies[] | select(mark == "agent") | .createdAt), ($board.editedAt // empty)]
      | max // $board.createdAt) as $lastRun
  | ([$board.createdAt, ($comments[] | ., .replies[] | .createdAt, .thumbs[].at)] | max) as $newest
  | def marked:
      . + {mark: mark}
      | .new = (.mark != "agent" and .createdAt > $lastRun)
      | .thumbs |= map(. + {mark: (if $perm[.login] then "team" else "outsider" end), new: (.at > $lastRun)});
    [$comments[] | marked | .replies |= map(marked)
      | . + (if .mark == "agent" then question else {} end)
      | if .n then . + status
        elif .mark == "agent" and (.body | startswith("🤖 🏁")) then . + {summary: true}
        else . end] as $threads
  | (reduce ($threads | map(select((.n or .summary) | not)) | sort_by(.createdAt))[] as $t ([];
      . + [$t + (if $t.mark == "team" then {c: ((map(select(.c)) | length) + 1), asked: ([$t | asked_as][0])} else {} end)])) as $others
  | ($threads | map(select(.n))) as $numbered
  | def origin($n):
      ($others | map(select(.asked.n == $n) | {login, at: .createdAt, backs: .asked.backs})[0])
      // ($numbered | map(select(.status == "reasked" and .n < $n and .successor == ($n | tostring)))[0]
          | select(. != null) | origin(.n) | {login, at});
    {board: $board, lastRun: $lastRun, newest: $newest,
     questions: ($numbered | map(. + {origin: [origin(.n)][0]}) | sort_by(.n)),
     threads: $threads,
     summary: ($threads | map(select(.summary)) | last),
     others: $others};

def strip: sub("^\\s+"; "") | sub("\\s+$"; "");
def arg($name): $ENV["GA_" + $name];
def body_parts:
  reduce split("\n")[] as $line ({at: "header", parts: {}};
    if $line | IN("## Topic", "## Context", "## How to take part", "## Open", "## Decisions so far", "## Waiting")
    then .at = $line[3:] else .parts[.at] += [$line] end)
  | .parts | map_values(join("\n") | strip);

def take_part_line($re): [.board.body // "" | body_parts["How to take part"] // "" | split("\n")[] | capture($re).v][0];

def needed: arg("AGREEMENTS") // take_part_line("^Agreements needed: (?<v>[0-9]+)$") // default_agreements | tonumber;

def round: .round // (arg("ROUND") // take_part_line("^Round (?<v>[0-9]+)$") // "1" | tonumber);

def read_up_to: .readUpTo // take_part_line("^Read up to (?<v>\\S+)$");

def recommendation_changed:
  .recommendedAt // ([.replies[]? | select(.mark == "agent" and (.body | test("\n\n➡️ Recommended now: "))) | .createdAt] | max) // "";
def took_part:
  recommendation_changed as $since
  | [(.thumbs[]? | select(.mark == "team") | {login, at, how: "👍 of \(.at) on the question, backs the recommendation"}),
     (.origin // empty | select(.backs) | {login, at, how: "their comment of \(.at) that became this question, backs: \(.backs)"}),
     (.replies[]?
       | (select(.mark == "team") | {login, at: .createdAt, how: "reply of \(.createdAt)"}),
         ((if .mark == "agent" then "the agent" else "@" + .login end) as $author | .createdAt as $posted
           | .thumbs[] | select(.mark == "team") | {login, at, how: "👍 of \(.at) on \($author)'"'"'s reply of \($posted)"}))]
  | map(select(.at > $since)) | group_by(.login) | map(max_by(.at)) | sort_by(.at);
def count($needed): took_part | "\(length) of \($needed)" + (if length > 0 then " (" + (map("@" + .login) | join(", ")) + ")" else "" end);

def started_by: [.board.body // "" | split("\n")[0] | capture("Started by @(?<login>[\\w-]+)").login][0] // .board.startedBy;
def withdrawn_text: "withdrawn" + (if .by then " by @\(.by)" else "" end);

def facts:
  [.replies[]? | select(.mark == "agent" and (.body | startswith("🤖 Fact:")))
    | .body | ltrimstr("🤖 Fact:") | split("\n\n➡️ Recommended now: ")[0] | strip];

def closing:
  if .n then select(.status != "open") | {at: .closedAt, round} else .asked // empty | {at, round} end;
def team_after($at):
  {replies: ([.replies[] | select(.mark == "team" and .createdAt > $at)] | length),
   thumbs: ([.thumbs[], .replies[].thumbs[] | select(.mark == "team" and .at > $at)] | length)};
def team_since: team_after([closing][0].at // "9999");
def team_counts:
  [(.replies | select(. > 0) | "\(.) team " + (if . == 1 then "reply" else "replies" end)),
   (.thumbs | select(. > 0) | "\(.) team 👍")] | join(", ");
def has_unread($at): $at != null and (team_after($at) | .replies + .thumbs > 0);
def quiet: [closing][0] != null and (team_since | .replies + .thumbs == 0);
def detail: arg("ALL") != null or arg("Q") != null;
def brief: quiet and (detail | not);
def since_line:
  team_since | select(.replies + .thumbs > 0) | "  newer than its closing marker: " + team_counts;

def thread_label:
  (if .n then "Q\(.n)" else "C\(.c)" end) + (.replies | length | if . > 0 then " and its " + plural("reply") else "" end);
def ids_where(hidden): [., .replies[] | select((.hidden // false) == hidden) | .id] | select(length > 0) | join(",");
def unhide_line: "unhide \(thread_label | @base64) \(ids_where(true))";
def hide_lines:
  round as $now
  | .questions[], .others[]
  | select(quiet and ([closing][0].round | . != null and $now - . >= hide_after_rounds))
  | "hide \(if .status == "settled" then "RESOLVED" else "OUTDATED" end) \(thread_label | @base64) \(ids_where(false))";
def unhide_lines: .questions[], .others[] | select([closing][0] != null and (quiet | not)) | unhide_line;

def byline: (if .new then "NEW " else "" end) + "@\(.login) \(.mark) \(.createdAt)";
def thumb_line($label):
  select((.thumbs | length) > 0)
  | $label + ": " + (.thumbs | map("@\(.login) \(.mark)" + (if .new then " NEW" else "" end)) | join(", "));
def comment_note:
  if .c then " · C\(.c), " + (if .asked then "asked as Q\(.asked.n)" else "not yet asked as a question" end) else "" end;
def reply_lines: "  - " + byline + comment_note, (.body | block("      ")), thumb_line("      👍 on this reply");
def reported: .mark != "outsider" or .new or detail;
def replies_lines:
  [.replies[] | select(reported)] | if length > 0 then "  replies:", (.[] | reply_lines) else "  replies: none" end;
def tally:
  [.thumbs[], .replies[].thumbs[]] | select(length > 0) | group_by(.login)
  | "  👍 per login: " + (map("@\(.[0].login) \(.[0].mark) \(length)") | join(", "));

def question_lines($needed):
  if brief then
    if .status == "settled" then "Q\(.n) settled: \(.title) · decision: \(.decision)"
    elif .status == "reasked" then "Q\(.n) asked again as Q\(.successor // "?"): \(.title)"
    else "Q\(.n) \(withdrawn_text): \(.title)" end
  else
  (if .status == "settled" then "Q\(.n) settled: \(.title)", "  decision: \(.decision)"
   elif .status == "reasked" then "Q\(.n) asked again as Q\(.successor // "?"): \(.title)"
   elif .status == "withdrawn" then "Q\(.n) \(withdrawn_text): \(.title)"
   else "Q\(.n) open: \(.title)", "  question:", (.text | block("      ")),
        "  recommended:", (.rec | block("      ")),
        "  facts: \(facts | length) of \(max_facts)" + (if (facts | length) >= max_facts then ", the most a thread takes" else "" end),
        "  teammates who took part: \(took_part | length) of \($needed) needed", (took_part[] | "      @\(.login): \(.how)")
   end),
  since_line, thumb_line("  👍 on the question"), replies_lines, tally
  end;

def new_counts:
  {replies: ([.replies[] | select(.new)] | length),
   thumbs: ([.thumbs[], .replies[].thumbs[] | select(.new)] | length)};
def news:
  ([.questions[] | {n} + new_counts | select(.replies + .thumbs > 0)
     | "Q\(.n) (" + ([(.replies | select(. > 0) | plural("reply")), (.thumbs | select(. > 0) | "\(.) 👍")] | join(", ")) + ")"]
   + [[.others[], (.summary // empty) | (select(.new) | 1), (.replies[] | select(.new) | 1)] | length
      | select(. > 0) | plural("comment") + " outside the questions"])
  | if length > 0 then join(", ") else "nothing" end;

def summary_state:
  if .summary == null then "none"
  else .summary.createdAt as $at
    | "posted \($at), "
      + (if any(.questions[]; (.closedAt // "") > $at) then "older than the latest decision" else "matches the decisions" end)
  end;

def closed_as: .board.stateReason // "resolved" | ascii_downcase;
def numbers($status): map(select(.status == $status));
def read:
  (.questions | numbers("open")) as $open
  | needed as $needed
  | if arg("Q") then .questions[] | select(.n == (arg("Q") | tonumber)) | question_lines($needed) else
    "Board \(.board.repo)#\(.board.number): \(.board.title)",
    .board.url,
    "State: " + (if .board.closed then "closed as \(closed_as)" else "open" end),
    ([.board.body | split("\n")[0] | capture("(?<line>Started by .*)$").line][0] // "Started by @\(.board.startedBy)."),
    "Driver: @\(.board.viewer)",
    "Agreements needed: \($needed)",
    "Round: \(round)",
    "Last run: \(.lastRun)",
    "Questions: \(.questions | length). Open: \(if ($open | length) > 0 then $open | map("Q\(.n)") | join(", ") else "none" end). Settled: \(.questions | numbers("settled") | length). Asked again: \(.questions | numbers("reasked") | length). Withdrawn: \(.questions | numbers("withdrawn") | length).",
    "New since the last run: " + news,
    "🏁 summary: " + summary_state,
    (select(any(.questions[], .others[] | ., .replies[]; .thumbsMore))
      | "Warning: a comment has more than \(thumbs_read) 👍; only the first \(thumbs_read) were read."),
    "",
    (.questions[] | question_lines($needed)),
    (.summary // empty | "🏁 summary thread:", replies_lines),
    ([.others[] | select(reported or any(.replies[]; .new))] | select(length > 0)
      | "Other comments:",
        (.[] | if brief then "  - " + byline + comment_note
               else reply_lines, (.replies[] | select(reported) | reply_lines | "    " + .) end))
    end;

def say($text): "say \($text | @base64)";
def refuse($text): "die 2 \($text | @base64)";
def post($parent; $label; $body): "comment \($parent // "-") \($label | @base64) \($body | strip | @base64)";

def how_to_take_part($needed; $round; $readUpTo):
  "Agreements needed: \($needed)\n\nRound \($round)" + ($readUpTo | if . then "\n\nRead up to \(.)" else "" end) + "\n\nEach comment below is one question with a recommended answer. To answer, reply in its thread or give a 👍: a 👍 on the question backs the recommendation, a 👍 on a reply backs that reply. A question settles when that many teammates back the same answer, and stays open until then, however long that takes. Each teammate counts once per question, by their latest reply or 👍, and the teammate who runs a round counts as one like anyone else. Open lists each open question with the teammates who have answered it so far. Start your reply with plain text: a comment that starts with 🤖 is read as the agent'"'"'s. Any teammate starts the next round. When teammates back different answers, the question is asked again under a new number; once that one is settled, it stays settled. A closed question is hidden on the page \(hide_after_rounds) rounds after it closed; a round is one run of the agent. Decisions so far still lists it, and a team reply or 👍 in its thread shows it again. Read up to is the newest reply or 👍 the agent read in its last round: a newer one keeps its question open until the next round.";

def decision_line: "- **Q\(.n) \(.title)**: \(if .status == "withdrawn" then withdrawn_text else .decision end) ([thread](\(.url)))";
def decisions: map(select(.status == "settled" or .status == "withdrawn") | decision_line) | join("\n");
def or_else($text): if . == null or . == "" then $text else . end;

def render_body($header; $context):
  (.board.body // "" | body_parts) as $old
  | needed as $needed
  | [($header // $old.header),
     "## Topic", (arg("TOPIC") // $old.Topic // ""),
     "## Context", ($context // $old.Context // ""),
     "## How to take part", how_to_take_part($needed; round; read_up_to),
     "## Open", (.questions | map(select(.status == "open") | "- Q\(.n): \(count($needed)) · **\(.title)** ([thread](\(.url)))") | join("\n") | or_else("No question is open.")),
     "## Decisions so far", (.questions | decisions | or_else("None yet.")),
     "## Waiting", (arg("WAITING") // $old.Waiting | or_else("Nothing is waiting."))]
  | map(strip) | join("\n\n");

def sync: render_body(null; arg("CONTEXT")) as $new | select(($new | strip) != (.board.body | strip)) | "body \($new | @base64)";

def question_body($n; $more): "🤖 ❓ **Q\($n)** - **\(arg("TITLE"))**: \(arg("BODY") | strip)\($more)\n\n➡️ \(arg("RECOMMEND") | strip)";
def question_body($n): question_body($n; "");
def folded_facts($n):
  facts | if length > 0 then "\n\nFacts found under Q\($n):\n\n" + (map("- " + gsub("\n"; "\n  ")) | join("\n")) else "" end;
def next_number: ((.questions | map(.n) | max) // 0) + 1;
def open_with_title($title; $not): .questions | map(select(.status == "open" and .title == $title and .n != $not))[0];
def with_question($n; change): .questions |= map(if .n == $n then change else . end);
def asked($n): .questions += [{n: $n, title: arg("TITLE"), url: "@@NEW_URL@@", status: "open"}];
def closed_reason: if .status == "settled" then "is settled" elif .status == "withdrawn" then "was withdrawn" else "was asked again as Q\(.successor // "?")" end;
def refuse_unread($what; $see):
  refuse("\($what) newer than the last read of the board, so this run was not shown it and closes nothing over it. See it with \($see) and name it in your report: the next run reads and judges it. Nothing was posted.");
def refuse_unread_thread($label; $at; $see): refuse_unread("\($label) has \(team_after($at) | team_counts)"; $see);
def reply($thread; $where; $body):
  if any($thread.replies[]; .mark == "agent" and (.body | strip) == ($body | strip))
  then say("Already on the board, not posted again: reply in \($where).")
  else post($thread.id; "reply in \($where)"; $body) end;

def source_ticket:
  (.board.body | split("\n")[0] | github_source) as $found
  | select($found != null) | {repo: ($found.repo // .board.repo), n: $found.n};

def part($name; $none): arg($name) // "" | strip | or_else($none);
def follow_ups: arg("FOLLOW_UPS") // "" | split([30] | implode) | map(strip | select(length > 0));
def resolution:
  ["🤖 **Resolution** of the grilling session [\(.board.title | ltrimstr("Grilling: "))](\(.board.url)).",
   "**Decisions**", (.questions | decisions | or_else("None.")),
   "**Glossary terms and ADRs still to write**", part("DOCS_TO_WRITE"; "None."),
   "**Source ticket text that is now wrong**", part("TICKET_TEXT"; "None."),
   "**Follow-up tickets agreed, none created yet**", (follow_ups | map("- " + .) | join("\n") | or_else("None.")),
   "**Next step**", part("NEXT_STEP"; "Run `/to-spec` on this board when the work needs a spec. The driver starts it, as they start every step listed above.")]
  | join("\n\n");

def plan:
  . as $m
  | arg("MODE") as $command
  | (arg("Q") // "0" | tonumber) as $n
  | (.questions | map(select(.n == $n))[0]) as $q
  | needed as $needed
  | round as $round
  | (if arg("DRY_RUN") then null else read_up_to end) as $readUpTo
  | "board \(.board.id)",
    if .board.closed then refuse("This board is closed as \(closed_as): its session \(if closed_as == "outdated" then "was abandoned" else "is finished" end). Nothing was posted.")
    elif ($command | IN("fact", "propose", "settle", "reask", "reopen", "withdraw")) and $q == null then
      refuse("There is no Q\($n) on this board.")
    elif ($command | IN("fact", "propose", "settle", "reask")) and $q.status != "open" then
      refuse("Q\($n) \($q | closed_reason). Nothing was posted.")
    elif ($command | IN("settle", "reask", "withdraw")) and $q.status == "open" and ($q | has_unread($readUpTo)) then
      $q | refuse_unread_thread("Q\($n)"; $readUpTo; "read \($m.board.url) Q\($n)")
    elif $command == "ask" then
      next_number as $next | open_with_title(arg("TITLE"); 0) as $same
      | (arg("FROM") // "0" | tonumber) as $c
      | (.others | map(select(.c == $c))[0]) as $from
      | if arg("FROM") == null then
          if $same then refuse("\"\(arg("TITLE"))\" is already asked as Q\($same.n) and still open.")
          else post(null; "question Q\($next)"; question_body($next)), (asked($next) | sync) end
        elif $from == null then refuse("There is no C\($c) on this board: read names each team comment that can become a question. Nothing was posted.")
        elif $from.asked then refuse("C\($c) is already asked as Q\($from.asked.n). Nothing was posted.")
        elif $from | has_unread($readUpTo) then $from | refuse_unread_thread("C\($c)"; $readUpTo; "read \($m.board.url) --all")
        else ($same.n // $next) as $number
          | (if $same then say("Q\($number) already asks this, so no new question was posted.")
             else post(null; "question Q\($number)"; question_body($number)) end),
            post($from.id; "reply under C\($c)"; "🤖 ↪️ Asked as Q\($number) (round \($round))"
              + (arg("BACKS") | if . then ". This comment counts as @\($from.login)'"'"'s agreement for: " + . else "" end)),
            ((if $same then . else asked($number) end)
              | with_question($number; .origin = {login: $from.login, at: $from.createdAt, backs: arg("BACKS")}) | sync)
        end
    elif $command == "fact" and ($q | facts | length) >= max_facts
      and (any($q.replies[]; .mark == "agent" and (.body | startswith("🤖 Fact: " + (arg("TEXT") | strip)))) | not) then
      refuse("Q\($n) has \(max_facts) facts, the most a thread takes. When the team still does not agree, ask it again with reask: its facts go into the new question, and you give a fresh recommendation. Nothing was posted.")
    elif $command == "fact" then
      if arg("RECOMMEND") then
        reply($q; "Q\($n)"; "🤖 Fact: \(arg("TEXT") | strip)\n\n➡️ Recommended now: \(arg("RECOMMEND"))"),
        say("The recommendation of Q\($n) changed, so earlier replies and 👍 no longer count towards its \($needed)."),
        (with_question($n; .recommendedAt = "9999") | sync)
      else reply($q; "Q\($n)"; "🤖 Fact: " + arg("TEXT")), sync end
    elif $command == "propose" then reply($q; "Q\($n)"; "🤖 Proposed: " + arg("TEXT")), sync
    elif $command == "settle" then
      if ($q | took_part | length) < $needed then
        refuse("Q\($n) has \($q | count($needed)): settle takes \($needed) teammates who replied or gave a 👍 in its thread. The agent and outsiders do not count. Q\($n) stays open. Nothing was posted.")
      else post($q.id; "reply in Q\($n)"; "🤖 ✅ Settled (round \($round)): " + arg("TEXT")),
        (with_question($n; . + {status: "settled", decision: (arg("TEXT") | strip | split("\n")[0])}) | sync) end
    elif $command == "reask" then
      open_with_title(arg("TITLE"); $n) as $same
      | ($same.n // next_number) as $next
      | (if $same then say("Q\($next) already asks this, so no new question was posted.")
         else post(null; "question Q\($next)"; question_body($next; $q | folded_facts($n))) end),
        post($q.id; "reply in Q\($n)"; "🤖 ↪️ Asked again as Q\($next) (round \($round))"),
        ((if $same then . else asked($next) end) | with_question($n; .status = "reasked") | sync)
    elif $command == "reopen" then
      if $q.status == "open" then refuse("Q\($n) is open already. Nothing was posted.")
      elif $q.status == "reasked" then refuse("Q\($n) \($q | closed_reason): that is the question to reopen. Nothing was posted.")
      elif $q.status == "withdrawn" and (any($q.replies[]; .mark == "team" and .createdAt > $q.closedAt) | not) then
        refuse("Q\($n) was withdrawn and no teammate replied in its thread since. Only a later team reply reopens it. Nothing was posted.")
      else ($q | unhide_line), post($q.id; "reply in Q\($n)"; "🤖 🔄 Reopened" + (arg("BECAUSE") | if . then ": " + . else "" end)),
        (with_question($n; .status = "open") | sync) end
    elif $command == "withdraw" then
      started_by as $starter
      | [$q.replies[] | select(.mark != "agent" and .createdAt > ($q.closedAt // "") and (.body | strip | test("^withdraw\\W*$"; "i")))] as $said
      | ($said | map(select(.mark == "team" and (.login == $starter or .login == $q.origin.login))) | last) as $by
      | if $q.status != "open" then refuse("Q\($n) \($q | closed_reason). Nothing was posted.")
        elif $by == null then
          refuse("Q\($n) is not withdrawn: "
            + (if ($said | length) > 0 then ($said | map("@" + .login) | unique | join(", ")) + " replied \"withdraw\" in its thread and may not withdraw it."
               else "no reply in its thread says \"withdraw\" and nothing else." end)
            + " Only @\($starter), who started the board"
            + (if $q.origin then ", and @\($q.origin.login), whose comment became Q\($n)," else "" end)
            + " may withdraw it, with a reply that says \"withdraw\". Q\($n) stays open. Nothing was posted.")
        else post($q.id; "reply in Q\($n)"; "🤖 🚫 Withdrawn by @\($by.login) (round \($round))"),
          (with_question($n; . + {status: "withdrawn", by: $by.login}) | sync) end
    elif $command == "summary" then
      (.questions | map(select(.status == "open"))) as $open
      | (["🤖 🏁 **Summary.** " + (arg("INTRO") // "Every question is settled. The decisions:"), (.questions | decisions),
          "Reply here or in a question'"'"'s thread to reopen anything. The next run posts the resolution and closes the board."] | join("\n\n")) as $body
      | if ($open | length) > 0 then refuse("Q\($open[0].n) is still open: the 🏁 summary waits until no question is open.")
        elif (.questions | decisions) == "" then refuse("Nothing is settled yet, so there is no 🏁 summary to post.")
        elif (.summary.body // "" | strip) == $body then say("Already on the board, not posted again: the 🏁 summary."), sync
        else post(null; "🏁 summary"; $body), sync end
    elif $command == "begin" then (.round = $round + 1 | .readUpTo = .newest) | "round \(.round)", unhide_lines, sync
    elif $command == "context" then (sync // empty), hide_lines, say("The board body is up to date.")
    elif $command == "close" then "close"
    elif $command == "abandon" then
      "🤖 🚫 Abandoned: \(arg("ABANDON") | strip)" as $reason
      | (if any(.threads[]; .mark == "agent" and (.body | strip) == $reason)
         then say("Already on the board, not posted again: the reason.")
         else post(null; "the reason"; $reason) end),
        (source_ticket | "issue \(.repo) \(.n) \("🤖 The board that grilled this ticket was abandoned: \(arg("ABANDON") | strip)\n\nBoard: \($m.board.url)" | @base64)"),
        "close outdated",
        say("The board is abandoned: no question on it is open any more.")
    elif $command == "finish" then
      resolution as $resolution
      | [source_ticket][0] as $ticket
      | arg("WAYFINDER_URL") as $wayfinder
      | (arg("MAP_LINE") // "" | strip | gsub("\\s*\n\\s*"; " ")) as $gist
      | "- [\(arg("WAYFINDER_TITLE"))](\($wayfinder)): \($gist)" as $line
      | (.questions | numbers("open")) as $open
      | if ($open | length) > 0 then
          refuse("Q\($open[0].n) is still open: finish waits until no question is open. Nothing was posted.")
        elif .summary == null then refuse("There is no 🏁 summary on this board yet: post it and let the team confirm before Finish.")
        elif any(.threads[]; has_unread($readUpTo) or (.mark == "team" and .createdAt > ($readUpTo // "9999")))
        then refuse_unread("This board has a team comment, reply or 👍"; "read \(.board.url) --all")
        elif any(follow_ups[]; test("^[\\w./-]+: \\S") | not) then
          refuse("Write each --follow-up as \"<repo>: <ticket>\", like \"Alfie-iOS: build the menus from options\": the resolution lists a follow-up ticket with the repo it belongs to. Nothing was posted.")
        elif $wayfinder and $gist == "" then
          refuse("\($ticket.repo)#\($ticket.n) is a wayfinder ticket: finish closes it and adds its line to the map, so it needs --map-line <the decision in one line>. Nothing was posted.")
        else
          (if any(.threads[]; .mark == "agent" and (.body | strip) == $resolution)
           then say("Already on the board, not posted again: the resolution.")
           else post(null; "the resolution"; $resolution) end),
          ($ticket // empty | "issue \(.repo) \(.n) \($resolution | @base64)"),
          (select($wayfinder) | $ticket
            | "close-ticket \(.repo) \(.n)",
              if arg("MAP") then "map \(.repo) \(arg("MAP")) \($line | @base64)"
              else say("The map of \(.repo)#\(.n) was not found, so its line is still owed. Add it to the map'"'"'s Decisions so far:\n\n\($line)") end),
          "close", say("Resolution:\n\n" + $resolution)
        end
    else error("unknown command") end;

def find:
  (arg("FIND_BODY") // "" | strip) as $body
  | arg("FIND") as $where
  | if $where == "closed" then select(.board.closed) | "closed"
    elif $where == "body" then select((.board.body | strip) == $body) | "rewritten"
    else [.threads[] | if $where == "-" then . else select(.id == $where) | .replies[] end
          | select((.body | strip) == $body) | .url][0] // empty
    end;

def earlier:
  arg("EARLIER") // "" | split("\n")
  | map(select(length > 0) | split(" ") | {state: .[0], url: .[1], closed: (.[2] // "" | @base64d)});

def start:
  arg("REPO") as $repo
  | (arg("SOURCE_KEY") // (arg("SOURCE_REPO") | select(. != null) | "\(.)#\(arg("SOURCE_N"))") // null) as $ticket
  | (if arg("SOURCE_KEY") then "[\($ticket)](https://mindera.atlassian.net/browse/\($ticket))"
     elif arg("SOURCE_REPO") == $repo then "#\(arg("SOURCE_N"))"
     else $ticket end) as $source
  | .data.repository as $r
  | ($r.discussionCategories.nodes | map(select(.name == "General"))[0]) as $category
  | "Grilling: \(arg("TITLE"))" as $title
  | (earlier | map(select(.state == "open"))[0]) as $open
  | (earlier | map(select(.state == "closed") | "\(.url), \(.closed)")) as $closed
  | (arg("KNOWN_BOARDS") // "" | split("\n")) as $known
  | def new_body:
      ("> 🤖 Async grilling session, run with `/grill-async`. Started by @\(.data.viewer.login)."
        + (if $source then " Source ticket: \($source)" else "" end)) as $header
      | (arg("CONTEXT") + (if ($closed | length) > 0
          then "\n\nEarlier boards for this ticket, closed. Their decisions are not carried over:\n\n" + ($closed | map("- " + .) | join("\n"))
          else "" end)) as $context
      | {board: {body: ""}, questions: []} | render_body($header; $context);
    def started_already:
      new_body as $body
      | $r.discussions.nodes
      | map(select(.title == $title and (.closed | not) and (.body | unix_lines // "" | strip) == $body))[0];
    def link_from_the_ticket:
      (select(arg("SOURCE_REPO")) | "issue \(arg("SOURCE_REPO")) \(arg("SOURCE_N")) \("🤖 The team is grilling this ticket on a board: @@NEW_URL@@" | @base64)"),
      say("Board: @@NEW_URL@@");
    (if arg("MODE") == "start" then started_already else null end) as $started
    | if arg("MODE") == "find-board" then
      ($r.discussions.nodes | map(select(.title == $title and (.url | IN($known[]) | not)))[0].url) // empty
    elif $r.hasDiscussionsEnabled | not then
      refuse("Discussions is off for \($repo), so a board cannot start there. Nothing was created. Turn it on with:\n\n    gh api -X PATCH repos/\($repo) -F has_discussions=true\n\nThen start again. The script picks no other repo; only the driver names one, with --repo <name>.")
    elif $category == null then refuse("\($repo) has no General discussion category to hold the board.")
    elif arg("MODE") == "check" then $r.discussions.nodes[] | "known \(.url)"
    elif $started then
      "adopt \($started.url)", say("Already on GitHub, not created again: the board."), link_from_the_ticket
    elif $open then
      refuse("\($ticket) has an open board already: \($open.url)\nNothing was created. The driver advances that board, or abandons it first with --abandon \"<reason>\".")
    elif arg("MODE") == "where" then
      say("Host repo: \($repo)\nDiscussions: on\nSame ticket: "
        + (if $ticket == null then "no source ticket, so no board was looked for"
           elif ($closed | length) == 0 then "no board yet for \($ticket)"
           else "closed for \($ticket), read as evidence only, no decision carried over:\n" + ($closed | map("  - " + .) | join("\n")) end)
        + "\nA fresh board can start in \($repo).")
    else "create \($r.id) \($category.id) \($title | @base64) \(new_body | @base64)", link_from_the_ticket
    end;
'

REPO_QUERY='query($owner:String!,$repo:String!){
  viewer{login}
  repository(owner:$owner,name:$repo){
    id hasDiscussionsEnabled discussionCategories(first:25){nodes{id name}}
    discussions(first:10,orderBy:{field:CREATED_AT,direction:DESC}){nodes{title url body closed}}}}'

BOARDS_QUERY='query($owner:String!,$repo:String!,$endCursor:String){repository(owner:$owner,name:$repo){
  discussions(first:100,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{
    url body closed stateReason comments(last:10){nodes{body authorAssociation}}}}}}'

BOARDS_JQ="$SHARED_JQ"'
def ticket:
  .body | split("\n")[0]
  | (github_source | select(. != null)
      | "\(.repo // $ENV.GA_SEARCHED)#\(.n)" | ascii_downcase)
    // [capture("Source ticket: \\[?(?<key>[A-Z][A-Z0-9]+-[0-9]+)\\b").key][0];
def abandoned:
  [.comments.nodes[] | select(.authorAssociation | team_association)
    | .body | select(startswith("🤖 🚫 Abandoned: ")) | ltrimstr("🤖 🚫 Abandoned: ") | split("\n")[0]] | last;
def closed_as:
  (.stateReason // "resolved" | ascii_downcase) as $reason
  | "closed as \($reason)"
    + (if $reason == "resolved" then " (finished)"
       elif $reason == "outdated" then " (abandoned" + (abandoned | if . then ": " + . else "" end) + ")"
       else "" end);
.data.repository.discussions.nodes[] | select(ticket == $ENV.GA_TICKET)
| if .closed then "closed \(.url) \(closed_as | @base64)" else "open \(.url)" end'

MAP_JQ='
def rstrip: sub("\\s+$"; "");
.body // "" | split("\n") as $lines
| if any($lines[]; startswith("- [") and contains("](" + $ENV.GA_WAYFINDER_URL + ")")) then empty
  else [$lines | to_entries[] | select(.value | test("^## Decisions so far\\s*$")) | .key][0] as $at
    | if $at == null then rstrip + "\n\n## Decisions so far\n\n" + $ENV.GA_LINE
      else ([range($at + 1; $lines | length) | select($lines[.] | startswith("## "))][0] // ($lines | length)) as $end
        | ($lines[:$end] | join("\n") | rstrip) as $head
        | ($lines[$end:] | join("\n") | rstrip) as $tail
        | $head + (if $head | endswith("## Decisions so far") then "\n\n" else "\n" end) + $ENV.GA_LINE
          + (if $tail == "" then "" else "\n\n" + $tail end)
      end
  end'

FOLDER_QUERY='query($owner:String!,$repo:String!,$expression:String!){repository(owner:$owner,name:$repo){
  object(expression:$expression){... on Tree{entries{name type object{...F ... on Tree{entries{name type object{...F}}}}}}}}}
fragment F on Blob{text}'

FOLDER_JQ='
def files($dir):
  .entries[]? | ($dir + .name) as $path
  | if .type != "tree" then "file \($path | @base64) \(.object.text // "" | @base64)"
    elif .object.entries then .object | files($path + "/")
    else "folder \($path | @base64)" end;
.data.repository.object // {} | files($ENV.GA_FOLDER)'

MAIN_FOLDER="main:.agents/skills/grill-async"

folder_matches_main() {
  local inside="" pending="" listing kind path text
  mkdir "$WORK/main"
  while :; do
    listing=$(GA_FOLDER="$inside" gh api graphql -f owner=Mindera -f repo=Alfie-Home \
      -f expression="$MAIN_FOLDER${inside:+/${inside%/}}" -f query="$FOLDER_QUERY" --jq "$FOLDER_JQ" \
      2>"$WORK/error" </dev/null) ||
      die 1 "GitHub could not be reached to compare the skill folder with origin/main. Nothing was read or posted. $(cat "$WORK/error")
See what is wrong with:

    gh auth status"
    while read -r kind path text; do
      case $kind in
        folder) pending+=$(decode "$path")/$'\n' ;;
        file)
          path=$WORK/main/$(decode "$path")
          mkdir -p "$(dirname "$path")"
          decode "$text" >"$path"
          ;;
      esac
    done <<<"$listing"
    [ -n "$pending" ] || break
    inside=${pending%%$'\n'*}
    pending=${pending#*$'\n'}
  done
  diff -r -x .DS_Store "$WORK/main" "$SKILL_DIR" >/dev/null 2>&1
}

stop_when_stale() {
  local checkout
  folder_matches_main && return 0
  if [ -n "$DEV" ]; then
    echo "Dev run (--dev): the skill folder differs from origin/main, so this run used unmerged rules. Say so in your report."
    return 0
  fi
  checkout=$(git -C "$SKILL_DIR" rev-parse --show-toplevel 2>/dev/null) || checkout="<your Alfie-Home checkout>"
  die 2 "The skill folder $SKILL_DIR differs from origin/main of Mindera/Alfie-Home, so its rules may be old. Nothing was read or posted. Bring it up to date with:

    git -C $checkout pull

Then load the skill again."
}

parse_board() {
  local ref=${1:-}
  if [[ $ref =~ ^https://[^/]+/([^/]+)/([^/]+)/discussions/([0-9]+) ]] || [[ $ref =~ ^([^/#]+)/([^/#]+)#([0-9]+)$ ]]; then
    OWNER=${BASH_REMATCH[1]} REPO=${BASH_REMATCH[2]} NUMBER=${BASH_REMATCH[3]}
    export GA_REPO="$OWNER/$REPO"
  else
    die 2 "Name the board by its discussion URL or as <owner/repo>#<number>."
  fi
}

read_failed() {
  die 1 "GitHub could not read ${NUMBER:+the board }$GA_REPO${NUMBER:+#$NUMBER}. $(cat "$WORK/error" 2>/dev/null)"
}

FAULT="@@FAULT@@"

guarded() {
  printf '%s try (%s) catch "%s \\(tostring | @base64)"' "$LIB_JQ" "$1" "$FAULT"
}

stop_on_fault() {
  local fault
  fault=$(grep "^$FAULT " <<<"$1") || return 0
  die 1 "A fault in board.sh, not in GitHub, stopped $COMMAND: $(decode "${fault#"$FAULT "}"). Nothing more was sent. Report it with the command you ran."
}

fetch_page() {
  gh api graphql "$@" --jq "$PAGE_JQ" 2>"$WORK/error" </dev/null || read_failed
}

keep_page() {
  grep -v ' ' <<<"$1" >>"$SNAP" || true
  sed -n 's/^thumb //p' <<<"$1" >>"$WORK/thumbs"
}

snapshot() {
  local with_permissions=${1:-} page cursor="" pending="" id login
  : >"$SNAP"
  : >"$WORK/thumbs"
  while :; do
    page=$(fetch_page -f owner="$OWNER" -f repo="$REPO" -F number="$NUMBER" ${cursor:+-f endCursor="$cursor"} -f query="$BOARD_QUERY") || return 1
    keep_page "$page"
    pending+=$(sed -n 's/^more-replies //p' <<<"$page")$'\n'
    cursor=$(sed -n 's/^more-comments //p' <<<"$page")
    [ -n "$cursor" ] || break
  done
  while read -r id cursor; do
    while [ -n "$cursor" ]; do
      page=$(fetch_page -f id="$id" -f endCursor="$cursor" -f query="$REPLIES_QUERY") || return 1
      keep_page "$page"
      cursor=$(sed -n 's/^more-replies [^ ]* //p' <<<"$page")
    done
  done <<<"$pending"
  [ -n "$with_permissions" ] || return 0
  for login in $(sort -u "$WORK/thumbs"); do
    if page=$(GA_LOGIN="$login" gh api "repos/$OWNER/$REPO/collaborators/$login/permission" --jq '
      {type: "perm", login: $ENV.GA_LOGIN, team: (.permission == "admin" or .permission == "write")}
      | @json | @base64' 2>/dev/null </dev/null); then
      echo "$page" >>"$SNAP"
    else
      echo "Warning: GitHub did not say whether @$login is on the team, so their 👍 is marked outsider." >&2
    fi
  done
}

snapshot_bytes() {
  wc -c <"$SNAP" | tr -d ' '
}

too_long_to_carry() {
  die 1 "The board $GA_REPO#$NUMBER holds more text than this machine lets board.sh hand to gh: $(snapshot_bytes) bytes were read, and \`getconf ARG_MAX\`, $(getconf ARG_MAX) here, caps a command with its environment. GitHub answered fine. Nothing was posted by this step."
}

# gh's jq reads only a GitHub answer, so the snapshot travels in the environment, cut to fit its limits.
derive() {
  local data chunks=() i=0 status=0 derived
  [ $(($(snapshot_bytes) + $(env | wc -c) + ${#LIB_JQ} * 2)) -lt "$(getconf ARG_MAX)" ] || too_long_to_carry
  data=$(tr '\n' '.' <"$SNAP")
  while [ -n "$data" ]; do
    chunks+=("GA_SNAP_$i=${data:0:$ENV_CHUNK}")
    data=${data:$ENV_CHUNK}
    i=$((i + 1))
  done
  derived=$(env ${chunks[@]+"${chunks[@]}"} GA_MODE="$1" gh api graphql -f query='query{viewer{login}}' \
    --jq "$(guarded 'model | arg("MODE") as $mode
      | if $mode == "read" then read elif $mode == "find" then find
        elif $mode == "source" then source_ticket | "\(.repo) \(.n)" else plan end')" \
    2>"$WORK/error" </dev/null) || status=$?
  [ $status -ne 126 ] || too_long_to_carry
  [ $status -eq 0 ] || read_failed
  stop_on_fault "$derived"
  [ -z "$derived" ] || printf '%s\n' "$derived"
}

decode() {
  printf %s "$1" | base64 --decode
}

NEW_URL=""
to_file() {
  local text
  text=$(decode "$1")
  printf %s "${text//@@NEW_URL@@/$NEW_URL}" >"$WORK/body"
}

dry_run() {
  [ -n "$DRY_RUN" ] || return 1
  printf -- '--- would %s ---\n' "$1"
  if [ -n "${2:-}" ]; then
    cat "$WORK/body"
    echo
  fi
  echo
}

on_board() {
  local SNAP="$WORK/recheck"
  snapshot || return 1
  GA_FIND="$1" GA_FIND_BODY="$(cat "$WORK/body")" derive find
}

github_said() {
  echo "GitHub said: $(tr '\n' ' ' <"$WORK/reason")"
}

# send <where> <what is owed> <check> <the write...>: the check prints something when the write is on GitHub.
send() {
  local where=$1 owed=$2 check=$3
  shift 3
  ANSWER=$("$@" 2>"$WORK/reason" </dev/null) && return 0
  ANSWER=$($check) ||
    die 1 "GitHub answered with an error, and $where could not be read to check: it is not known whether this was posted. Run the command again: it posts nothing twice. $(github_said)"
  [ -n "$ANSWER" ] ||
    die 1 "GitHub answered with an error. Checked $where: not posted. $owed Nothing was posted twice and nothing more was sent; run the command again. $(github_said)"
  echo "GitHub answered with an error. Checked $where: posted. $(github_said)"
}

post_comment() {
  local parent=$1 label
  label=$(decode "$2")
  to_file "$3"
  if dry_run "post $label" with-body; then
    [ "$parent" != - ] || NEW_URL="<link to the new comment>"
    return 0
  fi
  local reply=() mutation='mutation($discussionId:ID!,$body:String!){
    addDiscussionComment(input:{discussionId:$discussionId,body:$body}){comment{url}}}'
  if [ "$parent" != - ]; then
    reply=(-f replyToId="$parent")
    mutation='mutation($discussionId:ID!,$replyToId:ID!,$body:String!){
      addDiscussionComment(input:{discussionId:$discussionId,replyToId:$replyToId,body:$body}){comment{url}}}'
  fi
  send "the board" "Missing: $label." "on_board $parent" \
    gh api graphql -f discussionId="$BOARD_ID" ${reply[@]+"${reply[@]}"} -F body=@"$WORK/body" -f query="$mutation" \
    --jq '.data.addDiscussionComment.comment.url'
  echo "Posted $label: $ANSWER"
  [ "$parent" != - ] || NEW_URL=$ANSWER
}

rewrite_body() {
  to_file "$1"
  dry_run "rewrite the board body" with-body && return 0
  send "the board" "Missing: the rewritten board body." "on_board body" \
    gh api graphql -f discussionId="$BOARD_ID" -F body=@"$WORK/body" -f query='mutation($discussionId:ID!,$body:String!){
      updateDiscussion(input:{discussionId:$discussionId,body:$body}){discussion{id}}}'
  echo "Board body rewritten."
}

close_board() {
  local reason=${1:-resolved}
  dry_run "close the board as $reason" && return 0
  send "the board" "The board is still open." "on_board closed" \
    gh api graphql -f discussionId="$BOARD_ID" -f query='mutation($discussionId:ID!){
      closeDiscussion(input:{discussionId:$discussionId,reason:'"$(tr a-z A-Z <<<"$reason")"'}){discussion{closed}}}'
  echo "Board closed as $reason."
}

each_comment() {
  local doing=$1 ids=$2 mutation=$3 id
  shift 3
  for id in ${ids//,/ }; do
    gh api graphql -f subjectId="$id" "$@" -f query="$mutation" >/dev/null 2>"$WORK/reason" </dev/null ||
      die 1 "GitHub answered with an error while $doing. Nothing was posted twice; run the command again: it takes up where this one stopped. $(github_said)"
  done
}

hide_thread() {
  local reason label
  reason=$(tr A-Z a-z <<<"$1")
  label=$(decode "$2")
  dry_run "hide $label as $reason" && return 0
  each_comment "hiding $label" "$3" 'mutation($subjectId:ID!,$classifier:ReportedContentClassifiers!){
    minimizeComment(input:{subjectId:$subjectId,classifier:$classifier}){minimizedComment{isMinimized}}}' -f classifier="$1"
  echo "Hidden as $reason: $label."
}

unhide_thread() {
  local label
  label=$(decode "$1")
  dry_run "show $label again" && return 0
  each_comment "showing $label again" "$2" 'mutation($subjectId:ID!){
    unminimizeComment(input:{subjectId:$subjectId}){unminimizedComment{isMinimized}}}'
  echo "Shown again: $label."
}

on_ticket() {
  local urls
  urls=$(GA_FIND_BODY="$(cat "$WORK/body")" gh api "repos/$1/issues/$2/comments" --paginate --jq '
    def strip: sub("^\\s+"; "") | sub("\\s+$"; "");
    .[] | select((.body | strip) == ($ENV.GA_FIND_BODY | strip)) | .html_url' 2>"$WORK/error" </dev/null) || return 1
  sed -n 1p <<<"$urls"
}

comment_on_ticket() {
  local repo=$1 number=$2 url
  to_file "$3"
  dry_run "comment on $repo#$number" with-body && return 0
  url=$(on_ticket "$repo" "$number") ||
    die 1 "GitHub could not list the comments of $repo#$number, so the comment for it was not sent: it may be there already. Nothing was posted twice; run the command again. $(cat "$WORK/error")"
  if [ -n "$url" ]; then
    echo "Already on $repo#$number, not posted again: $url"
    return 0
  fi
  send "$repo#$number" "Missing: the comment on the ticket." "on_ticket $repo $number" \
    gh api "repos/$repo/issues/$number/comments" -F body=@"$WORK/body" --jq .html_url
  echo "Commented on $repo#$number: $ANSWER"
}

wayfinder_ticket() {
  local ticket repo number found title parent
  ticket=$(derive source)
  [ -n "$ticket" ] || return 0
  read -r repo number <<<"$ticket"
  found=$(gh api "repos/$repo/issues/$number" --jq '
    select(any(.labels[]; .name | startswith("wayfinder:") and . != "wayfinder:map"))
    | "\(.html_url) \(.title | @base64) \([.body // "" | capture("(?m)^Part of #(?<n>[0-9]+)").n][0] // "")"' \
    2>"$WORK/error" </dev/null) ||
    die 1 "GitHub could not read the source ticket $repo#$number, so Finish cannot tell whether it is a wayfinder ticket. Nothing was posted. $(cat "$WORK/error")"
  [ -n "$found" ] || return 0
  read -r GA_WAYFINDER_URL title GA_MAP <<<"$found"
  GA_WAYFINDER_TITLE=$(decode "$title")
  parent=$(gh api "repos/$repo/issues/$number/parent" \
    --jq 'select(any(.labels[]; .name == "wayfinder:map")) | .number' 2>/dev/null </dev/null) || parent=""
  GA_MAP=${parent:-$GA_MAP}
  export GA_WAYFINDER_URL GA_WAYFINDER_TITLE
  [ -z "$GA_MAP" ] || export GA_MAP
}

ticket_closed() {
  local state
  state=$(gh api "repos/$1/issues/$2" --jq .state 2>"$WORK/error" </dev/null) || return 1
  [ "$state" != closed ] || echo closed
}

close_ticket() {
  local ticket="$1#$2"
  dry_run "close $ticket" && return 0
  if [ "$(ticket_closed "$1" "$2")" = closed ]; then
    echo "Already closed, left as it is: $ticket"
    return 0
  fi
  send "$ticket" "The ticket is still open." "ticket_closed $1 $2" \
    gh api -X PATCH "repos/$1/issues/$2" -f state=closed -f state_reason=completed
  echo "Closed $ticket."
}

with_the_line() {
  GA_LINE="$(cat "$WORK/body")" gh api "repos/$1/issues/$2" --jq "$MAP_JQ" 2>"$WORK/error" </dev/null
}

line_on_map() {
  local missing
  missing=$(with_the_line "$1" "$2") || return 1
  [ -n "$missing" ] || echo there
}

add_to_map() {
  local map="$1#$2" owed="Missing: the ticket's line under Decisions so far."
  to_file "$3"
  dry_run "add to Decisions so far of the map $map" with-body && return 0
  with_the_line "$1" "$2" >"$WORK/map" ||
    die 1 "GitHub could not read the map $map, so nothing was added to it. $owed Nothing was posted twice; run the command again. $(cat "$WORK/error")"
  if [ ! -s "$WORK/map" ]; then
    echo "Already on the map $map, not added again."
    return 0
  fi
  send "the map $map" "$owed" "line_on_map $1 $2" gh api -X PATCH "repos/$1/issues/$2" -F body=@"$WORK/map"
  echo "Added to Decisions so far of the map $map."
}

repo_query() {
  local found
  found=$(GA_MODE="$1" gh api graphql -f owner="$OWNER" -f repo="$REPO" -f query="$REPO_QUERY" --jq "$(guarded start)" \
    2>"$WORK/error" </dev/null) || read_failed
  stop_on_fault "$found"
  [ -z "$found" ] || printf '%s\n' "$found"
}

same_ticket_boards() {
  local repo
  for repo in Mindera/Alfie-Home Mindera/Alfie-iOS Mindera/Alfie-Android "$GA_REPO"; do
    echo "$repo"
  done | awk '!listed[tolower($0)]++' | while read -r repo; do
    GA_SEARCHED="$repo" gh api graphql --paginate -f owner="${repo%/*}" -f repo="${repo#*/}" -f query="$BOARDS_QUERY" \
      --jq "$BOARDS_JQ" 2>"$WORK/error" </dev/null ||
      die 1 "GitHub could not list the discussions of $repo to look for a board of the same ticket. Nothing was created. $(cat "$WORK/error")"
  done
}

host_and_source() {
  local source=${GA_SOURCE:-} host=${GA_REPO:-}
  if [[ $source =~ ^(https://github\.com/)?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(#|/issues/)([0-9]+)$ ]]; then
    export GA_SOURCE_REPO=${BASH_REMATCH[2]} GA_SOURCE_N=${BASH_REMATCH[4]}
    GA_TICKET=$(tr A-Z a-z <<<"$GA_SOURCE_REPO#$GA_SOURCE_N")
  elif [[ $source =~ ^[A-Z][A-Z0-9]+-[0-9]+$ ]]; then
    export GA_SOURCE_KEY=$source
    GA_TICKET=$source
  elif [ -n "$source" ]; then
    die 2 "--source takes a GitHub issue with its repo (owner/repo#12 or its URL) or a Jira key (AF-134), not \"$source\"."
  fi
  if [ -z "$host" ]; then
    host=${GA_SOURCE_REPO:-Mindera/Alfie-Home}
  elif [[ $host =~ ^[A-Za-z0-9_.-]+$ ]]; then
    host=Mindera/$host
  fi
  [[ $host =~ ^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$ ]] || die 2 "--repo takes a repo name, like Alfie-iOS or Mindera/Alfie-iOS."
  OWNER=${BASH_REMATCH[1]} REPO=${BASH_REMATCH[2]} NUMBER=""
  export GA_REPO=$host GA_TICKET=${GA_TICKET:-}
}

create_board() {
  local title
  title=$(decode "$3")
  to_file "$4"
  if dry_run "create the board \"$title\" in $GA_REPO" with-body; then
    NEW_URL="<link to the new board>"
    return 0
  fi
  send GitHub "Missing: the board." "repo_query find-board" \
    gh api graphql -f repositoryId="$1" -f categoryId="$2" -f title="$title" -F body=@"$WORK/body" -f query='
      mutation($repositoryId:ID!,$categoryId:ID!,$title:String!,$body:String!){
        createDiscussion(input:{repositoryId:$repositoryId,categoryId:$categoryId,title:$title,body:$body}){discussion{url}}}' \
    --jq '.data.createDiscussion.discussion.url'
  NEW_URL=$ANSWER
}

say() {
  local text
  text=$(decode "$1")
  echo "${text//@@NEW_URL@@/$NEW_URL}"
}

stop_when_refused() {
  local verb code text
  if grep -q '^die ' <<<"$1"; then
    read -r verb code text <<<"$(grep '^die ' <<<"$1" | head -1)"
    die "$code" "$(decode "$text")"
  fi
}

# Each plan line is a verb and its arguments: ids, repo names and base64 text, none with a space.
run() {
  local plan=$1 verb arguments
  stop_when_refused "$plan"
  [ -z "$DRY_RUN" ] || printf 'Dry run: nothing is sent.\n\n'
  while read -r verb arguments; do
    case $verb in
      board) BOARD_ID=$arguments ;;
      round) export GA_ROUND=$arguments ;;
      hide) hide_thread $arguments ;;
      unhide) unhide_thread $arguments ;;
      say) say $arguments ;;
      comment) post_comment $arguments ;;
      body) rewrite_body $arguments ;;
      close) close_board $arguments ;;
      issue) comment_on_ticket $arguments ;;
      create) create_board $arguments ;;
      adopt) NEW_URL=$arguments ;;
      close-ticket) close_ticket $arguments ;;
      map) add_to_map $arguments ;;
    esac
  done <<<"$plan"
}

listed() {
  local list
  list=$(printf '%s, ' "$@")
  echo "${list%, }"
}

not_saved() {
  die 1 "Transcript not saved: $1 Nothing was put in $TO for an upload. The board work stands."
}

not_locked() {
  die 2 "Transcript not saved: $1 Nothing was locked."
}

lock_transcript() {
  local file=$1 name held logins login keys locked=() keyless=() unread=()
  [ -f "$file" ] || not_locked "lock takes the transcript file to lock, and \"$file\" is no file."
  [ -n "${GA_TO:-}" ] || not_locked "lock needs --to <folder>, the folder the job uploads. See board.sh --help."
  TO=$GA_TO
  mkdir -p "$TO" || die 1 "The folder $TO could not be made."
  [[ $(cd "$(dirname "$file")" && pwd -P)/ != "$(cd "$TO" && pwd -P)"/* ]] ||
    not_locked "$file is inside $TO, the folder that is uploaded, and nothing unlocked may be there. Keep the transcript elsewhere."
  held=$(ls -A "$TO" | sed -n 1p)
  [ -z "$held" ] ||
    not_locked "$TO already holds $held, and everything in that folder is uploaded. Give lock an empty folder."
  command -v age >/dev/null || not_saved "age is not installed."
  logins=$(gh api "repos/$GA_REPO/collaborators" --paginate --jq '.[] | select(.permissions.push) | .login' \
    2>"$WORK/error" </dev/null) ||
    not_saved "GitHub did not list who has write access on $GA_REPO. $(cat "$WORK/error")"
  : >"$WORK/recipients"
  for login in $(sort <<<"$logins"); do
    if ! keys=$(gh api "users/$login/keys" --paginate \
      --jq '.[].key | select(test("^ssh-(ed25519|rsa) "))' 2>/dev/null </dev/null); then
      unread+=("@$login")
    elif [ -n "$keys" ]; then
      echo "$keys" >>"$WORK/recipients"
      locked+=("@$login")
    else
      keyless+=("@$login")
    fi
  done
  [ ${#locked[@]} -gt 0 ] || [ ${#unread[@]} -eq 0 ] ||
    not_saved "GitHub did not give the SSH keys of $(listed "${unread[@]}"), and no other teammate with write access on $GA_REPO has a key to lock it for."
  [ ${#locked[@]} -gt 0 ] || not_saved "no teammate with write access on $GA_REPO has an $KEY_TYPES key on GitHub."
  age -R "$WORK/recipients" -o "$WORK/locked" "$file" 2>"$WORK/error" </dev/null ||
    not_saved "age could not lock it. $(cat "$WORK/error")"
  name=$(basename "$file").age
  mv "$WORK/locked" "$TO/$name" || not_saved "the locked file could not be moved there."
  echo "Transcript locked for ${#locked[@]} teammate$([ ${#locked[@]} -eq 1 ] || echo s): $(listed "${locked[@]}")."
  [ ${#keyless[@]} -eq 0 ] || echo "No $KEY_TYPES key on GitHub, so they cannot open it: $(listed "${keyless[@]}")."
  [ ${#unread[@]} -eq 0 ] || echo "GitHub did not give their SSH keys, so they cannot open it: $(listed "${unread[@]}")."
  echo "Locked file: $TO/$name"
  echo "Upload it as the artifact $ARTIFACT, kept $KEEP_DAYS days."
}

key_fix() {
  echo "The fix is to add an $KEY_TYPES key of yours on GitHub, at $KEYS_PAGE. It works for later runs only: this transcript stays closed to that key."
}

closed_to_key() {
  die 2 "${1:+$1 }Your SSH key, $(listed "${keys[@]}"), is not among the keys the transcript of $run was locked for: the $KEY_TYPES keys that teammates with write access on $GA_REPO had on GitHub when the run saved it. $(key_fix) With another key that was on GitHub then, pass it as --key <SSH private key>."
}

open_transcript() {
  local run="$GA_REPO run $RUN" kept locked key kind keys=() identities=() unusable=() to
  [ ! -d "${GA_TO:-}" ] ||
    die 2 "--to takes the file to write the transcript to, and \"$GA_TO\" is a folder. Name a file in it. Nothing was downloaded."
  [ -z "${GA_KEY:-}" ] || [ -f "$GA_KEY" ] || die 2 "--key takes your SSH private key, and \"$GA_KEY\" is no file."
  kept=$(GA_NAME="$ARTIFACT" gh api "repos/$GA_REPO/actions/runs/$RUN/artifacts" --paginate \
    --jq '.artifacts[] | select(.name == $ENV.GA_NAME) | if .expired then "gone" else "kept" end' \
    2>"$WORK/error" </dev/null) || die 1 "GitHub could not read $run. $(cat "$WORK/error")"
  if [ -z "$kept" ]; then
    die 2 "$run has no transcript. Its summary page says \"transcript not saved\" when the save failed. A transcript is also kept $KEEP_DAYS days only: after that it is gone for good."
  elif ! grep -q kept <<<"$kept"; then
    die 2 "The transcript of $run is gone: a transcript is kept $KEEP_DAYS days, and they have passed."
  fi
  if [ -n "${GA_KEY:-}" ]; then
    keys=("$GA_KEY")
  else
    for key in "$HOME/.ssh/id_ed25519" "$HOME/.ssh/id_rsa"; do
      [ ! -f "$key" ] || keys+=("$key")
    done
    [ ${#keys[@]} -gt 0 ] ||
      die 2 "No SSH key at ~/.ssh/id_ed25519 or ~/.ssh/id_rsa. Name yours with --key <SSH private key>: the transcript of $run opens with a key that was on your GitHub account when the run saved it. With no such key, it cannot be opened. $(key_fix)"
  fi
  for key in "${keys[@]}"; do
    kind=$(ssh-keygen -y -P "" -f "$key" 2>/dev/null </dev/null | sed -n '1s/ .*//p') || true
    case $kind in
      "" | ssh-ed25519 | ssh-rsa) identities+=(-i "$key") ;;
      *) unusable+=("$key is an $kind key") ;;
    esac
  done
  [ ${#identities[@]} -gt 0 ] || closed_to_key "$(listed "${unusable[@]}")."
  command -v age >/dev/null || die 1 "transcript needs age, and it is not installed. Install it, with \`brew install age\` on a Mac."
  gh run download "$RUN" -R "$GA_REPO" -n "$ARTIFACT" -D "$WORK/artifact" >/dev/null 2>"$WORK/error" </dev/null ||
    die 1 "GitHub could not download the transcript of $run. $(cat "$WORK/error")"
  locked=$(find "$WORK/artifact" -type f -name '*.age' | sed -n 1p)
  [ -n "$locked" ] || die 1 "The artifact $ARTIFACT of $run holds no locked transcript."
  to=$(basename "$locked")
  to=${GA_TO:-grill-async-$RUN-${to%.age}}
  [ ! -e "$to" ] || die 2 "$to is already there, and transcript overwrites nothing. Move it away or name another file with --to."
  umask 077
  if ! age -d "${identities[@]}" -o "$WORK/open" "$locked" 2>"$WORK/error"; then
    grep -q "no identity matched" "$WORK/error" ||
      die 1 "age could not unlock the transcript of $run with $(listed "${keys[@]}"). $(cat "$WORK/error")"
    closed_to_key
  fi
  mv "$WORK/open" "$to" || die 1 "The unlocked transcript could not be written to $to."
  echo "Transcript of $run, unlocked: $to"
}

parse_run() {
  local ref=${1:-}
  if [[ $ref =~ ^https://[^/]+/([^/]+)/([^/]+)/actions/runs/([0-9]+) ]] || [[ $ref =~ ^([^/#]+)/([^/#]+)#([0-9]+)$ ]]; then
    GA_REPO="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}" RUN=${BASH_REMATCH[3]}
  else
    die 2 "Name the run by its URL, https://github.com/<owner>/<repo>/actions/runs/<id>, or as <owner/repo>#<run id>."
  fi
}

text_value() {
  if [[ $1 == @* && -f ${1#@} ]]; then cat "${1#@}"; else printf %s "$1"; fi
}

options_of() {
  case $1 in
    read) echo "--agreements --abandon" ;;
    start) echo "--title --topic --context --waiting --source --repo --agreements" ;;
    where) echo "--source --repo" ;;
    ask) echo "--title --body --recommend --from --backs" ;;
    reask) echo "--title --body --recommend" ;;
    fact) echo "--recommend" ;;
    reopen) echo "--because" ;;
    summary) echo "--intro" ;;
    context) echo "--topic --context --waiting --agreements" ;;
    finish) echo "--docs-to-write --ticket-text --follow-up --next-step --map-line" ;;
    lock) echo "--to" ;;
    transcript) echo "--key --to" ;;
  esac
}

is_option() {
  [[ " $(options_of "$COMMAND") " == *" $1 "* ]]
}

reads_as_plain_text() {
  ! is_option "$1" || return 1
  case $COMMAND in
    read) return 0 ;;
    fact | propose | settle) [ ${#POSITIONAL[@]} -eq 2 ] ;;
    *) return 1 ;;
  esac
}

require_options() {
  local option name
  for option in "$@"; do
    name=GA_$(tr 'a-z-' 'A-Z_' <<<"${option#--}")
    [ -n "${!name:-}" ] || die 2 "$COMMAND needs $option. See board.sh --help."
  done
}

DRY_RUN=""
DEV=""
GIVEN_STAMP=""
COMMAND=""
POSITIONAL=()
GA_FOLLOW_UPS=""
while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) DRY_RUN=1 && export GA_DRY_RUN=1 ;;
    --dev) DEV=1 ;;
    --stamp)
      GIVEN_STAMP=${2:-}
      [ $# -lt 2 ] || shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    --*)
      if [ "$COMMAND" = read ] && [ "$1" = --all ]; then
        export GA_ALL=1
      elif reads_as_plain_text "$1"; then
        POSITIONAL+=("$1")
      else
        is_option "$1" || die 2 "${COMMAND:-board.sh} takes no $1. See board.sh --help."
        if [ "$1" = --abandon ] && [[ ! ${2:-} =~ ^[[:space:]]*[^-[:space:]] ]]; then
          die 2 "--abandon needs its reason, as --abandon \"<reason>\". Nothing was read or posted."
        fi
        [ $# -ge 2 ] || die 2 "$1 needs a value."
        if [ "$1" = --follow-up ]; then
          GA_FOLLOW_UPS+=$(text_value "$2")$'\x1e'
        else
          export "GA_$(tr 'a-z-' 'A-Z_' <<<"${1#--}")=$(text_value "$2")"
        fi
        shift
      fi
      ;;
    *) if [ -z "$COMMAND" ]; then COMMAND=$1; else POSITIONAL+=("$1"); fi ;;
  esac
  shift
done
export GA_FOLLOW_UPS

SKILL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
[ "$GIVEN_STAMP" = "$STAMP" ] ||
  die 2 "Load the skill again: this command did not carry the current version stamp of /grill-async. Read $SKILL_DIR/SKILL.md in full, follow it, and pass the stamp it names as --stamp. Nothing was read or posted."
case $COMMAND in
  read | where | start | ask | fact | propose | settle | reask | reopen | withdraw | summary | context | close | finish | lock | transcript) ;;
  *)
    usage >&2
    exit 2
    ;;
esac
DETAIL=""
if [ "$COMMAND" = read ]; then
  if [ ${#POSITIONAL[@]} -eq 2 ] && [ -z "${GA_ALL:-}" ] && [[ ${POSITIONAL[1]} =~ ^[Qq]([0-9]+)$ ]]; then
    export GA_Q=${BASH_REMATCH[1]}
    POSITIONAL=("${POSITIONAL[0]}")
  fi
  [ ${#POSITIONAL[@]} -le 1 ] ||
    die 2 "A run on a board takes --agreements <N>, --abandon \"<reason>\" and --dev, and nothing else. It got \"${POSITIONAL[*]:1}\". Nothing was read or posted. To steer the session, put this on the board as a reply."
  DETAIL=${GA_ALL:-}${GA_Q:-}
  [ -z "$DETAIL" ] || [ -z "${GA_AGREEMENTS:-}${GA_ABANDON:-}" ] ||
    die 2 "read --all and read Q<n> only print a board: they take no --agreements and no --abandon. Nothing was read or posted."
fi
[[ ${GA_AGREEMENTS-1} =~ ^[1-9][0-9]*$ ]] || die 2 "--agreements takes a whole number from 1 up."
stop_when_stale

if [ "$COMMAND" = transcript ]; then
  [ ${#POSITIONAL[@]} -le 1 ] || die 2 "transcript takes one run. See board.sh --help."
  parse_run "${POSITIONAL[0]:-}"
  open_transcript
  exit 0
fi

if [ "$COMMAND" = lock ]; then
  parse_board "${POSITIONAL[0]:-}"
  [ ${#POSITIONAL[@]} -eq 2 ] || die 2 "lock takes <board> <transcript file> --to <folder>. See board.sh --help."
  lock_transcript "${POSITIONAL[1]}"
  exit 0
fi

if [ "$COMMAND" = start ] || [ "$COMMAND" = where ]; then
  [ ${#POSITIONAL[@]} -eq 0 ] ||
    die 2 "$COMMAND takes no host repo: the board goes where --source says, or where the driver said with --repo <name>."
  [ "$COMMAND" = where ] || require_options --title --topic --context
  host_and_source
  CHECK=$(repo_query check)
  stop_when_refused "$CHECK"
  GA_KNOWN_BOARDS=$(sed -n 's/^known //p' <<<"$CHECK")
  export GA_KNOWN_BOARDS
  if [ -n "$GA_TICKET" ]; then
    GA_EARLIER=$(same_ticket_boards)
    export GA_EARLIER
  fi
  PLAN=$(repo_query "$COMMAND")
  if [ "$COMMAND" = where ]; then DRY_RUN=""; fi
  run "$PLAN"
  exit 0
fi

parse_board "${POSITIONAL[0]:-}"
expected=1
case $COMMAND in
  fact | propose | settle) expected=3 ;;
  reask | reopen | withdraw) expected=2 ;;
esac
[ ${#POSITIONAL[@]} -eq $expected ] || die 2 "$COMMAND got ${#POSITIONAL[@]} plain arguments and takes $expected. See board.sh --help."
if [ $expected -gt 1 ]; then
  [[ ${POSITIONAL[1]} =~ ^[Qq]([0-9]+)$ ]] || die 2 "Name the question by its number, like Q7."
  export GA_Q=${BASH_REMATCH[1]}
fi
if [ $expected -eq 3 ]; then
  GA_TEXT=$(text_value "${POSITIONAL[2]}")
  export GA_TEXT
  [ -n "$GA_TEXT" ] || die 2 "$COMMAND needs its text."
fi
case $COMMAND in
  ask)
    require_options --title --body --recommend
    [ -z "${GA_BACKS:-}" ] || [ -n "${GA_FROM:-}" ] || die 2 "--backs goes with --from: it is the answer a team comment states."
    if [ -n "${GA_FROM:-}" ]; then
      [[ $GA_FROM =~ ^[Cc]([0-9]+)$ ]] || die 2 "Name the team comment as read prints it, like C1."
      export GA_FROM=${BASH_REMATCH[1]}
    fi
    ;;
  reask) require_options --title --body --recommend ;;
esac

snapshot with-permissions
if [ -n "$DETAIL" ]; then
  FOUND=$(derive read)
  [ -n "$FOUND" ] || die 2 "There is no Q$GA_Q on this board."
  echo "$FOUND"
elif [ "$COMMAND" = read ] && [ -n "${GA_ABANDON:-}" ]; then
  PLAN=$(derive abandon)
  run "$PLAN"
elif [ "$COMMAND" = read ]; then
  PLAN=$(derive begin)
  if ! grep -q '^die ' <<<"$PLAN"; then
    run "$PLAN"
    echo
  fi
  derive read
else
  [ "$COMMAND" != finish ] || wayfinder_ticket
  PLAN=$(derive "$COMMAND")
  run "$PLAN"
fi
