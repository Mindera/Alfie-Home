#!/usr/bin/env bash
# The board script of /grill-async: every fixed step on a board, one GitHub Discussion.
# Needs only `gh`. All JSON work rides on `gh --jq`, so the script holds no other tool.
set -euo pipefail

# Raise this with the "Version stamp" line of SKILL.md in every change to this folder.
STAMP="2026-12-29b"

usage() {
  cat <<'EOF'
Usage: board.sh --stamp <version stamp> [--dry-run] [--dev] <command> ...

  read <board>
  start <owner/repo> --title <t> --topic <text> --context <text> [--waiting <text>] [--source <ticket>]
        [--agreements <N>]
  ask <board> --title <t> --body <text> --recommend <text>
  fact <board> Q<n> <text> [--recommend <the new recommendation>]
  propose <board> Q<n> <decision>
  settle <board> Q<n> <decision>
  reask <board> Q<n> --title <t> --body <text> --recommend <text>
  reopen <board> Q<n> [--because <text>]
  summary <board> [--intro <text>]
  context <board> [--topic <text>] [--context <text>] [--waiting <text>] [--agreements <N>]
  close <board>
  finish <board> (--docs-pr <url> | --no-docs <why>) [--follow-up <text>]...

<board> is a discussion URL or <owner/repo>#<number>. A question is named by its number, Q7.
A text value of @<path> is read from that file. --dry-run shows each post without sending it.
--agreements sets how many teammates must take part before settle works: 2 on a new board, and
on a later run the new number holds for every open question. A teammate counts once per
question, by a reply or a 👍. fact --recommend drops the question's earlier replies and 👍 from
that count.
--stamp takes the version stamp written in SKILL.md, beside this script.
Every command first compares this folder with origin/main of Mindera/Alfie-Home and stops when
they differ. --dev lets a differing folder run, to try a skill change before it merges.
Exit codes: 0 done, 1 GitHub failed, 2 refused.
EOF
}

die() {
  echo "$2" >&2
  exit "$1"
}

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
SNAP="$WORK/snapshot"

COMMENT_FIELDS='fragment C on DiscussionComment{id url body createdAt author{login} authorAssociation
  reactions(first:20,content:THUMBS_UP){pageInfo{hasNextPage} nodes{createdAt user{login}}}}'

BOARD_QUERY='query($owner:String!,$repo:String!,$number:Int!,$endCursor:String){
  viewer{login}
  repository(owner:$owner,name:$repo){discussion(number:$number){
    id number title body url closed stateReason createdAt author{login}
    comments(first:50,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{
      ...C replies(first:50){pageInfo{hasNextPage endCursor} nodes{...C}}}}}}}
'"$COMMENT_FIELDS"

REPLIES_QUERY='query($id:ID!,$endCursor:String){node(id:$id){... on DiscussionComment{
  id replies(first:50,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{...C}}}}}
'"$COMMENT_FIELDS"

# A page of the board becomes one base64 record per line, plus plain "more-..." and "thumb" lines.
PAGE_JQ='
def item: {id, url, body, createdAt, login: (.author.login // "ghost"), assoc: .authorAssociation,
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
  | ({type: "board", id, number, title, body, url, closed, stateReason, createdAt,
      startedBy: (.author.login // "ghost"), viewer: $viewer, repo: $ENV.GA_REPO} | record),
    (.comments.nodes[]
      | ((item + {type: "comment", replies: [.replies.nodes[] | item]}) | record),
        more_replies, thumb_logins, (.replies.nodes[] | thumb_logins)),
    (.comments.pageInfo | select(.hasNextPage) | "more-comments \(.endCursor)")
end'

LIB_JQ='
def records:
  [$ENV | to_entries[] | select(.key | startswith("GA_SNAP_")) | {i: (.key[8:] | tonumber), v: .value}]
  | sort_by(.i) | map(.v) | join("") | split(".") | map(select(length > 0) | @base64d | fromjson);

def team: .assoc == "OWNER" or .assoc == "MEMBER" or .assoc == "COLLABORATOR";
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

def status:
  reduce (.replies[] | select(.mark == "agent")) as $r ({status: "open"};
    if $r.body | startswith("🤖 ✅ Settled") then
      {status: "settled", closedAt: $r.createdAt,
       decision: ($r.body | ltrimstr("🤖 ✅ Settled") | sub("^[^:\\n]*:\\s*"; "") | split("\n")[0])}
    elif $r.body | startswith("🤖 ↪") then
      {status: "reasked", closedAt: $r.createdAt, successor: ([$r.body | capture("as Q(?<n>[0-9]+)")][0].n)}
    elif $r.body | startswith("🤖 🔄 Reopened") then {status: "open", closedAt: $r.createdAt}
    else . end);

def model:
  records as $records
  | ($records | map(select(.type == "board"))[0]) as $board
  | ($records | map(select(.type == "replies")) | group_by(.of)
      | map({key: .[0].of, value: (map(.replies) | add)}) | from_entries) as $more
  | ($records | map(select(.type == "perm")) | map({key: .login, value: .team}) | from_entries) as $perm
  | [$records[] | select(.type == "comment") | .replies += ($more[.id] // [])] as $comments
  | ([$comments[] | ., .replies[] | select(mark == "agent") | .createdAt] | max // $board.createdAt) as $lastRun
  | def seen:
      . + {mark: mark}
      | .new = (.mark != "agent" and .createdAt > $lastRun)
      | .thumbs |= map(. + {mark: (if $perm[.login] then "team" else "outsider" end), new: (.at > $lastRun)});
    [$comments[] | seen | .replies |= map(seen)
      | . + (if .mark == "agent" then question else {} end)
      | if .n then . + status
        elif .mark == "agent" and (.body | startswith("🤖 🏁")) then . + {summary: true}
        else . end] as $threads
  | {board: $board, lastRun: $lastRun,
     questions: ($threads | map(select(.n)) | sort_by(.n)),
     threads: $threads,
     summary: ($threads | map(select(.summary)) | last),
     others: ($threads | map(select((.n or .summary) | not)))};

def strip: sub("^\\s+"; "") | sub("\\s+$"; "");
def arg($name): $ENV["GA_" + $name];
def body_parts:
  reduce split("\n")[] as $line ({at: "header", parts: {}};
    if $line | IN("## Topic", "## Context", "## How to take part", "## Open", "## Decisions so far", "## Waiting")
    then .at = $line[3:] else .parts[.at] += [$line] end)
  | .parts | map_values(join("\n") | strip);

def needed:
  arg("AGREEMENTS")
  // ([.board.body // "" | body_parts["How to take part"] // "" | split("\n")[]
       | capture("^Agreements needed: (?<n>[0-9]+)$").n][0])
  // "2" | tonumber;

def recommendation_changed:
  .recommendedAt // ([.replies[]? | select(.mark == "agent" and (.body | test("\n\n➡️ Recommended now: "))) | .createdAt] | max) // "";
def took_part:
  recommendation_changed as $since
  | [(.thumbs[]? | select(.mark == "team") | {login, at, how: "👍 of \(.at) on the question, backs the recommendation"}),
     (.replies[]?
       | (select(.mark == "team") | {login, at: .createdAt, how: "reply of \(.createdAt)"}),
         ((if .mark == "agent" then "the agent" else "@" + .login end) as $author | .createdAt as $posted
           | .thumbs[] | select(.mark == "team") | {login, at, how: "👍 of \(.at) on \($author)'"'"'s reply of \($posted)"}))]
  | map(select(.at > $since)) | group_by(.login) | map(max_by(.at)) | sort_by(.at);
def count($needed): took_part | "\(length) of \($needed)" + (if length > 0 then " (" + (map("@" + .login) | join(", ")) + ")" else "" end);

def stamp: (if .new then "NEW " else "" end) + "@\(.login) \(.mark) \(.createdAt)";
def thumb_line($label):
  select((.thumbs | length) > 0)
  | $label + ": " + (.thumbs | map("@\(.login) \(.mark)" + (if .new then " NEW" else "" end)) | join(", "));
def reply_lines: "  - " + stamp, (.body | block("      ")), thumb_line("      👍 on this reply");
def replies_lines:
  if (.replies | length) > 0 then "  replies:", (.replies[] | reply_lines) else "  replies: none" end;
def tally:
  [.thumbs[], .replies[].thumbs[]] | select(length > 0) | group_by(.login)
  | "  👍 per login: " + (map("@\(.[0].login) \(.[0].mark) \(length)") | join(", "));

def question_lines($needed):
  (if .status == "settled" then "Q\(.n) settled: \(.title)", "  decision: \(.decision)"
   elif .status == "reasked" then "Q\(.n) asked again as Q\(.successor // "?"): \(.title)"
   else "Q\(.n) open: \(.title)", "  question:", (.text | block("      ")),
        "  recommended:", (.rec | block("      ")),
        "  teammates who took part: \(took_part | length) of \($needed) needed", (took_part[] | "      @\(.login): \(.how)")
   end),
  thumb_line("  👍 on the question"), replies_lines, tally;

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

def numbers($status): map(select(.status == $status));
def read:
  (.questions | numbers("open")) as $open
  | needed as $needed
  | "Board \(.board.repo)#\(.board.number): \(.board.title)",
    .board.url,
    "State: " + (if .board.closed then "closed as \(.board.stateReason // "resolved" | ascii_downcase)" else "open" end),
    ([.board.body | split("\n")[0] | capture("(?<line>Started by .*)$").line][0] // "Started by @\(.board.startedBy)."),
    "Driver: @\(.board.viewer)",
    "Agreements needed: \($needed)",
    "Last run: \(.lastRun)",
    "Questions: \(.questions | length). Open: \(if ($open | length) > 0 then $open | map("Q\(.n)") | join(", ") else "none" end). Settled: \(.questions | numbers("settled") | length). Asked again: \(.questions | numbers("reasked") | length).",
    "New since the last run: " + news,
    "🏁 summary: " + summary_state,
    (select(any(.questions[], .others[] | ., .replies[]; .thumbsMore))
      | "Warning: a comment has more than 20 👍; only the first 20 were read."),
    "",
    (.questions[] | question_lines($needed)),
    (.summary // empty | "🏁 summary thread:", replies_lines),
    (select((.others | length) > 0) | "Other comments:", (.others[] | reply_lines, (.replies[] | reply_lines | "    " + .)));

def say($text): "say \($text | @base64)";
def refuse($text): "die 2 \($text | @base64)";
def post($parent; $label; $body): "comment \($parent // "-") \($label | @base64) \($body | strip | @base64)";

def how_to_take_part($needed):
  "Agreements needed: \($needed)\n\nEach comment below is one question with a recommended answer. To answer, reply in its thread or give a 👍: a 👍 on the question backs the recommendation, a 👍 on a reply backs that reply. A question settles when that many teammates back the same answer, and stays open until then, however long that takes. Each teammate counts once per question, by their latest reply or 👍, and the teammate who runs a round counts as one like anyone else. Open lists each open question with the teammates who have answered it so far. Start your reply with plain text: a comment that starts with 🤖 is read as the agent'"'"'s. Any teammate starts the next round. When teammates back different answers, the question is asked again under a new number; once that one is settled, it stays settled.";

def decision_line: "- **Q\(.n) \(.title)**: \(.decision) ([thread](\(.url)))";
def decisions: map(select(.status == "settled") | decision_line) | join("\n");
def or_else($text): if . == null or . == "" then $text else . end;

def render_body($header):
  (.board.body // "" | body_parts) as $old
  | needed as $needed
  | [($header // $old.header),
     "## Topic", (arg("TOPIC") // $old.Topic // ""),
     "## Context", (arg("CONTEXT") // $old.Context // ""),
     "## How to take part", how_to_take_part($needed),
     "## Open", (.questions | map(select(.status == "open") | "- Q\(.n): \(count($needed)) · **\(.title)** ([thread](\(.url)))") | join("\n") | or_else("No question is open.")),
     "## Decisions so far", (.questions | decisions | or_else("None yet.")),
     "## Waiting", (arg("WAITING") // $old.Waiting | or_else("Nothing is waiting."))]
  | map(strip) | join("\n\n");

def sync: render_body(null) as $new | select(($new | strip) != (.board.body | strip)) | "body \($new | @base64)";

def question_body($n): "🤖 ❓ **Q\($n)** - **\(arg("TITLE"))**: \(arg("BODY") | strip)\n\n➡️ \(arg("RECOMMEND") | strip)";
def next_number: ((.questions | map(.n) | max) // 0) + 1;
def open_with_title($title; $not): .questions | map(select(.status == "open" and .title == $title and .n != $not))[0];
def with_question($n; change): .questions |= map(if .n == $n then change else . end);
def asked($n): .questions += [{n: $n, title: arg("TITLE"), url: "@@NEW_URL@@", status: "open"}];
def closed_reason: if .status == "settled" then "is settled" else "was asked again as Q\(.successor // "?")" end;
def reply($thread; $where; $body):
  if any($thread.replies[]; .mark == "agent" and (.body | strip) == ($body | strip))
  then say("Already on the board, not posted again: reply in \($where).")
  else post($thread.id; "reply in \($where)"; $body) end;

def source_ticket:
  [.board.body | split("\n")[0] | capture("Source ticket: (?<repo>[\\w.-]+/[\\w.-]+)?#(?<n>[0-9]+)")][0] as $found
  | select($found != null) | {repo: ($found.repo // .board.repo), n: $found.n};

def resolution($docs):
  ["🤖 **Resolution** of the grilling session [\(.board.title | ltrimstr("Grilling: "))](\(.board.url)).",
   "**Decisions**", (.questions | decisions | or_else("None.")),
   "**Follow-ups**", (arg("FOLLOW_UPS") // "" | split([30] | implode) | map(select(length > 0) | "- " + strip) | join("\n") | or_else("None.")),
   "**Docs**: " + $docs]
  | join("\n\n");

def plan:
  . as $m
  | arg("MODE") as $command
  | (arg("Q") // "0" | tonumber) as $n
  | (.questions | map(select(.n == $n))[0]) as $q
  | needed as $needed
  | "board \(.board.id)",
    if .board.closed then refuse("This board is closed: its session is finished. Nothing was posted.")
    elif ($command | IN("fact", "propose", "settle", "reask", "reopen")) and $q == null then
      refuse("There is no Q\($n) on this board.")
    elif $command == "ask" then
      next_number as $next | open_with_title(arg("TITLE"); 0) as $same
      | if $same then refuse("\"\(arg("TITLE"))\" is already asked as Q\($same.n) and still open.")
        else post(null; "question Q\($next)"; question_body($next)), (asked($next) | sync) end
    elif $command == "fact" then
      if arg("RECOMMEND") then
        reply($q; "Q\($n)"; "🤖 Fact: \(arg("TEXT") | strip)\n\n➡️ Recommended now: \(arg("RECOMMEND"))"),
        say("The recommendation of Q\($n) changed, so earlier replies and 👍 no longer count towards its \($needed)."),
        (with_question($n; .recommendedAt = "9999") | sync)
      else reply($q; "Q\($n)"; "🤖 Fact: " + arg("TEXT")), sync end
    elif $command == "propose" then reply($q; "Q\($n)"; "🤖 Proposed: " + arg("TEXT")), sync
    elif $command == "settle" then
      if $q.status != "open" then refuse("Q\($n) \($q | closed_reason). Nothing was posted.")
      elif ($q | took_part | length) < $needed then
        refuse("Q\($n) has \($q | count($needed)): settle takes \($needed) teammates who replied or gave a 👍 in its thread. The agent and outsiders do not count. Q\($n) stays open. Nothing was posted.")
      else post($q.id; "reply in Q\($n)"; "🤖 ✅ Settled: " + arg("TEXT")),
        (with_question($n; . + {status: "settled", decision: (arg("TEXT") | strip | split("\n")[0])}) | sync) end
    elif $command == "reask" then
      if $q.status != "open" then refuse("Q\($n) \($q | closed_reason). Nothing was posted.")
      else open_with_title(arg("TITLE"); $n) as $same
        | ($same.n // next_number) as $next
        | (if $same then say("Q\($next) already asks this, so no new question was posted.")
           else post(null; "question Q\($next)"; question_body($next)) end),
          post($q.id; "reply in Q\($n)"; "🤖 ↪️ Asked again as Q\($next)"),
          ((if $same then . else asked($next) end) | with_question($n; .status = "reasked") | sync) end
    elif $command == "reopen" then
      if $q.status == "open" then refuse("Q\($n) is open already. Nothing was posted.")
      elif $q.status == "reasked" then refuse("Q\($n) \($q | closed_reason): that is the question to reopen. Nothing was posted.")
      else post($q.id; "reply in Q\($n)"; "🤖 🔄 Reopened" + (arg("BECAUSE") | if . then ": " + . else "" end)),
        (with_question($n; .status = "open") | sync) end
    elif $command == "summary" then
      (.questions | map(select(.status == "open"))) as $open
      | (["🤖 🏁 **Summary.** " + (arg("INTRO") // "Every question is settled. The decisions:"), (.questions | decisions),
          "Reply here or in a question'"'"'s thread to reopen anything. The next run turns this into docs."] | join("\n\n")) as $body
      | if ($open | length) > 0 then refuse("Q\($open[0].n) is still open: the 🏁 summary waits until no question is open.")
        elif (.questions | decisions) == "" then refuse("Nothing is settled yet, so there is no 🏁 summary to post.")
        elif (.summary.body // "" | strip) == $body then say("Already on the board, not posted again: the 🏁 summary."), sync
        else post(null; "🏁 summary"; $body), sync end
    elif $command == "context" then (sync // empty), say("The board body is up to date.")
    elif $command == "close" then "close"
    elif $command == "finish" then
      (if arg("DOCS_PR") then "Docs PR: " + arg("DOCS_PR") else "No docs needed: " + arg("NO_DOCS") end) as $docs
      | resolution($docs) as $resolution
      | if .summary == null then refuse("There is no 🏁 summary on this board yet: post it and let the team confirm before Finish.")
        else reply(.summary; "the 🏁 summary thread"; "🤖 " + $docs),
          (source_ticket | "issue \(.repo) \(.n) \($resolution | @base64)"),
          "close", say("Resolution:\n\n" + $resolution) end
    else error("unknown command") end;

def find:
  (arg("FIND_BODY") // "" | strip) as $body
  | arg("FIND") as $where
  | if $where == "closed" then select(.board.closed) | "closed"
    elif $where == "body" then select((.board.body | strip) == $body) | "rewritten"
    else [.threads[] | if $where == "-" then . else select(.id == $where) | .replies[] end
          | select((.body | strip) == $body) | .url][0] // empty
    end;

def source($repo):
  arg("SOURCE") as $s
  | if $s == null then null
    else [$s | capture("^(https://github\\.com/)?(?<repo>[\\w.-]+/[\\w.-]+)?(#|/issues/)(?<n>[0-9]+)$")][0] as $issue
      | if $issue then ($issue.repo // $repo) as $in
          | {repo: $in, n: $issue.n, text: (if $in == $repo then "#\($issue.n)" else "\($in)#\($issue.n)" end)}
        elif $s | test("^[A-Z][A-Z0-9]+-[0-9]+$") then {text: "[\($s)](https://mindera.atlassian.net/browse/\($s))"}
        else {unknown: $s} end
    end;

def start:
  arg("REPO") as $repo
  | source($repo) as $source
  | .data.repository as $r
  | ($r.discussionCategories.nodes | map(select(.name == "General"))[0]) as $category
  | "Grilling: \(arg("TITLE"))" as $title
  | if arg("MODE") == "find-board" then ($r.discussions.nodes | map(select(.title == $title))[0].url) // empty
    elif $r.hasDiscussionsEnabled | not then
      refuse("Discussions is off for \($repo). Tick Discussions under the repo'"'"'s Settings → Features, then start again.")
    elif $category == null then refuse("\($repo) has no General discussion category to hold the board.")
    elif $source.unknown then
      refuse("--source takes a GitHub issue (#12, owner/repo#12 or its URL) or a Jira key (AF-134), not \"\($source.unknown)\".")
    else
      "> 🤖 Async grilling session, run with `/grill-async`. Started by @\(.data.viewer.login)."
        + (if $source then " Source ticket: \($source.text)" else "" end) as $header
      | "create \($r.id) \($category.id) \($title | @base64) \({board: {body: ""}, questions: []} | render_body($header) | @base64)",
        ($source | select(.n) | "issue \(.repo) \(.n) \("🤖 The team is grilling this ticket on a board: @@NEW_URL@@" | @base64)"),
        say("Board: @@NEW_URL@@")
    end;
'

REPO_QUERY='query($owner:String!,$repo:String!){
  viewer{login}
  repository(owner:$owner,name:$repo){
    id hasDiscussionsEnabled discussionCategories(first:25){nodes{id name}}
    discussions(first:10,orderBy:{field:CREATED_AT,direction:DESC}){nodes{title url}}}}'

FOLDER_QUERY='query($owner:String!,$repo:String!,$expression:String!){repository(owner:$owner,name:$repo){
  object(expression:$expression){... on Tree{entries{name object{...F ... on Tree{entries{name object{...F}}}}}}}}}
fragment F on Blob{text}'

FOLDER_JQ='
def files($dir):
  .entries[]? | ($dir + .name) as $path
  | if .object.entries then .object | files($path + "/") else "\($path | @base64) \(.object.text // "" | @base64)" end;
.data.repository.object // {} | files("")'

folder_matches_main() {
  local files path text
  files=$(gh api graphql -f owner=Mindera -f repo=Alfie-Home -f expression="main:.agents/skills/grill-async" \
    -f query="$FOLDER_QUERY" --jq "$FOLDER_JQ" 2>"$WORK/error" </dev/null) ||
    die 1 "GitHub could not be reached to compare the skill folder with origin/main. Nothing was read or posted. $(cat "$WORK/error")
See what is wrong with:

    gh auth status"
  mkdir "$WORK/main"
  while read -r path text; do
    [ -n "$path" ] || continue
    path=$WORK/main/$(decode "$path")
    mkdir -p "$(dirname "$path")"
    decode "$text" >"$path"
  done <<<"$files"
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
    page=$(fetch_page -f owner="$OWNER" -f repo="$REPO" -F number="$NUMBER" ${cursor:+-f endCursor="$cursor"} -f query="$BOARD_QUERY")
    keep_page "$page"
    pending+=$(sed -n 's/^more-replies //p' <<<"$page")$'\n'
    cursor=$(sed -n 's/^more-comments //p' <<<"$page")
    [ -n "$cursor" ] || break
  done
  while read -r id cursor; do
    while [ -n "$cursor" ]; do
      page=$(fetch_page -f id="$id" -f endCursor="$cursor" -f query="$REPLIES_QUERY")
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

# gh's jq reads only a GitHub answer, so the snapshot travels in the environment, cut to fit its limits.
derive() {
  local data chunks=() i=0
  data=$(tr '\n' '.' <"$SNAP")
  while [ -n "$data" ]; do
    chunks+=("GA_SNAP_$i=${data:0:100000}")
    data=${data:100000}
    i=$((i + 1))
  done
  env "${chunks[@]}" GA_MODE="$1" gh api graphql -f query='query{viewer{login}}' \
    --jq "$LIB_JQ"' model | if arg("MODE") == "read" then read elif arg("MODE") == "find" then find else plan end' \
    2>"$WORK/error" </dev/null || read_failed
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

would() {
  printf -- '--- would %s ---\n' "$1"
  cat "$WORK/body"
  printf '\n\n'
}

on_board() {
  snapshot
  GA_FIND="$1" GA_FIND_BODY="$(cat "$WORK/body")" derive find
}

unconfirmed() {
  die 1 "GitHub answered with an error. Checked $1: not posted. $2 Nothing was posted twice and nothing more was sent; run the command again."
}

post_comment() {
  local parent=$1 label url
  label=$(decode "$2")
  to_file "$3"
  if [ -n "$DRY_RUN" ]; then
    would "post $label"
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
  url=$(gh api graphql -f discussionId="$BOARD_ID" ${reply[@]+"${reply[@]}"} -F body=@"$WORK/body" -f query="$mutation" \
    --jq '.data.addDiscussionComment.comment.url' 2>/dev/null </dev/null) || url=""
  if [ -z "$url" ]; then
    url=$(on_board "$parent")
    [ -n "$url" ] || unconfirmed "the board" "Missing: $label."
    echo "GitHub answered with an error. Checked the board: posted."
  fi
  echo "Posted $label: $url"
  [ "$parent" != - ] || NEW_URL=$url
}

rewrite_body() {
  to_file "$1"
  if [ -n "$DRY_RUN" ]; then
    would "rewrite the board body"
    return 0
  fi
  gh api graphql -f discussionId="$BOARD_ID" -F body=@"$WORK/body" -f query='mutation($discussionId:ID!,$body:String!){
    updateDiscussion(input:{discussionId:$discussionId,body:$body}){discussion{id}}}' >/dev/null 2>&1 </dev/null ||
    [ -n "$(on_board body)" ] || unconfirmed "the board" "Missing: the rewritten board body."
  echo "Board body rewritten."
}

close_board() {
  if [ -n "$DRY_RUN" ]; then
    echo "--- would close the board as resolved ---"
    return 0
  fi
  gh api graphql -f discussionId="$BOARD_ID" -f query='mutation($discussionId:ID!){
    closeDiscussion(input:{discussionId:$discussionId,reason:RESOLVED}){discussion{closed}}}' >/dev/null 2>&1 </dev/null ||
    [ -n "$(on_board closed)" ] || unconfirmed "the board" "The board is still open."
  echo "Board closed as resolved."
}

on_ticket() {
  GA_FIND_BODY="$(cat "$WORK/body")" gh api "repos/$1/issues/$2/comments" --paginate --jq '
    def strip: sub("^\\s+"; "") | sub("\\s+$"; "");
    .[] | select((.body | strip) == ($ENV.GA_FIND_BODY | strip)) | .html_url' 2>/dev/null </dev/null | head -1 || true
}

comment_on_ticket() {
  local repo=$1 number=$2 url
  to_file "$3"
  if [ -n "$DRY_RUN" ]; then
    would "comment on $repo#$number"
    return 0
  fi
  url=$(on_ticket "$repo" "$number")
  if [ -n "$url" ]; then
    echo "Already on $repo#$number, not posted again: $url"
    return 0
  fi
  url=$(gh api "repos/$repo/issues/$number/comments" -F body=@"$WORK/body" --jq .html_url 2>/dev/null </dev/null) || url=""
  if [ -z "$url" ]; then
    url=$(on_ticket "$repo" "$number")
    [ -n "$url" ] || unconfirmed "$repo#$number" "Missing: the comment on the ticket."
    echo "GitHub answered with an error. Checked $repo#$number: posted."
  fi
  echo "Commented on $repo#$number: $url"
}

repo_query() {
  GA_MODE="$1" gh api graphql -f owner="$OWNER" -f repo="$REPO" -f query="$REPO_QUERY" --jq "$LIB_JQ start" \
    2>"$WORK/error" </dev/null || read_failed
}

create_board() {
  local title url
  title=$(decode "$3")
  to_file "$4"
  if [ -n "$DRY_RUN" ]; then
    would "create the board \"$title\" in $GA_REPO"
    NEW_URL="<link to the new board>"
    return 0
  fi
  url=$(gh api graphql -f repositoryId="$1" -f categoryId="$2" -f title="$title" -F body=@"$WORK/body" -f query='
    mutation($repositoryId:ID!,$categoryId:ID!,$title:String!,$body:String!){
      createDiscussion(input:{repositoryId:$repositoryId,categoryId:$categoryId,title:$title,body:$body}){discussion{url}}}' \
    --jq '.data.createDiscussion.discussion.url' 2>/dev/null </dev/null) || url=""
  if [ -z "$url" ]; then
    url=$(repo_query find-board)
    [ -n "$url" ] || unconfirmed "GitHub" "Missing: the board."
    echo "GitHub answered with an error. Checked GitHub: posted."
  fi
  NEW_URL=$url
}

run() {
  local plan=$1 verb a b c d text
  if grep -q '^die ' <<<"$plan"; then
    read -r verb a b <<<"$(grep '^die ' <<<"$plan" | head -1)"
    die "$a" "$(decode "$b")"
  fi
  [ -z "$DRY_RUN" ] || printf 'Dry run: nothing is sent.\n\n'
  while read -r verb a b c d; do
    case $verb in
      board) BOARD_ID=$a ;;
      say)
        text=$(decode "$a")
        echo "${text//@@NEW_URL@@/$NEW_URL}"
        ;;
      comment) post_comment "$a" "$b" "$c" ;;
      body) rewrite_body "$a" ;;
      close) close_board ;;
      issue) comment_on_ticket "$a" "$b" "$c" ;;
      create) create_board "$a" "$b" "$c" "$d" ;;
    esac
  done <<<"$plan"
}

text_value() {
  if [[ $1 == @* && -f ${1#@} ]]; then cat "${1#@}"; else printf %s "$1"; fi
}

options_of() {
  case $1 in
    start) echo "--title --topic --context --waiting --source --agreements" ;;
    ask | reask) echo "--title --body --recommend" ;;
    fact) echo "--recommend" ;;
    reopen) echo "--because" ;;
    summary) echo "--intro" ;;
    context) echo "--topic --context --waiting --agreements" ;;
    finish) echo "--docs-pr --no-docs --follow-up" ;;
  esac
}

need() {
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
    --dry-run) DRY_RUN=1 ;;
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
      [[ " $(options_of "$COMMAND") " == *" $1 "* ]] || die 2 "${COMMAND:-board.sh} takes no $1. See board.sh --help."
      [ $# -ge 2 ] || die 2 "$1 needs a value."
      if [ "$1" = --follow-up ]; then
        GA_FOLLOW_UPS+=$(text_value "$2")$'\x1e'
      else
        export "GA_$(tr 'a-z-' 'A-Z_' <<<"${1#--}")=$(text_value "$2")"
      fi
      shift
      ;;
    *) if [ -z "$COMMAND" ]; then COMMAND=$1; else POSITIONAL+=("$1"); fi ;;
  esac
  shift
done
export GA_FOLLOW_UPS

SKILL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
[ "$GIVEN_STAMP" = "$STAMP" ] ||
  die 2 "Load the skill again: this command did not carry the current version stamp of /grill-async. Read $SKILL_DIR/SKILL.md in full, follow it, and pass the stamp it names as --stamp. Nothing was read or posted."
stop_when_stale
[[ ${GA_AGREEMENTS-1} =~ ^[1-9][0-9]*$ ]] || die 2 "--agreements takes a whole number from 1 up."

case $COMMAND in
  read | ask | fact | propose | settle | reask | reopen | summary | context | close | finish) ;;
  start)
    need --title --topic --context
    [[ ${POSITIONAL[0]:-} =~ ^([^/#]+)/([^/#]+)$ ]] || die 2 "start needs the host repo as <owner/repo>."
    OWNER=${BASH_REMATCH[1]} REPO=${BASH_REMATCH[2]} NUMBER=""
    export GA_REPO="$OWNER/$REPO"
    PLAN=$(repo_query start)
    run "$PLAN"
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

parse_board "${POSITIONAL[0]:-}"
expected=1
case $COMMAND in
  fact | propose | settle) expected=3 ;;
  reask | reopen) expected=2 ;;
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
  ask | reask) need --title --body --recommend ;;
  finish) [ -n "${GA_DOCS_PR:-}${GA_NO_DOCS:-}" ] && [ -z "${GA_DOCS_PR:+${GA_NO_DOCS:-}}" ] || die 2 "finish needs --docs-pr or --no-docs, one of them." ;;
esac

snapshot with-permissions
if [ "$COMMAND" = read ]; then
  derive read
else
  PLAN=$(derive "$COMMAND")
  run "$PLAN"
fi
