# Board operations

`gh` has no discussion commands, so every board operation is `gh api graphql`. `OWNER` and `REPO` come from `gh repo view --json owner,name` or from the URL the owner passed. Pass bodies with `-f body="$(cat file)"` so Markdown survives quoting.

## Read

Repo id, Discussions state, the General category:

```sh
gh api graphql -f owner=OWNER -f repo=REPO -f query='
query($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){
  id hasDiscussionsEnabled
  discussionCategories(first:25){nodes{id name}}
}}'
```

The whole board:

```sh
gh api graphql -f owner=OWNER -f repo=REPO -F number=N -f query='
query($owner:String!,$repo:String!,$number:Int!){viewer{login} repository(owner:$owner,name:$repo){
  discussion(number:$number){
    id title body url closed
    comments(first:100){pageInfo{hasNextPage endCursor} nodes{
      id url body createdAt author{login} authorAssociation
      reactions(content:THUMBS_UP){totalCount}
      replies(first:100){nodes{body createdAt author{login} authorAssociation}}
    }}
  }
}}'
```

When `hasNextPage` is true, repeat with `comments(first:100, after:"<endCursor>")` until every comment is read.

## Write

Create the session:

```sh
gh api graphql -f repositoryId=REPO_ID -f categoryId=CATEGORY_ID -f title="..." -f body="..." -f query='
mutation($repositoryId:ID!,$categoryId:ID!,$title:String!,$body:String!){
  createDiscussion(input:{repositoryId:$repositoryId,categoryId:$categoryId,title:$title,body:$body}){
    discussion{id number url}
  }
}'
```

Label it. Create the label once per repo with `gh label create grilling -R OWNER/REPO --description "Async grilling session"`, read its id with `gh api repos/OWNER/REPO/labels/grilling --jq .node_id`, then:

```sh
gh api graphql -f id=DISCUSSION_ID -f label=LABEL_ID -f query='
mutation($id:ID!,$label:ID!){addLabelsToLabelable(input:{labelableId:$id,labelIds:[$label]}){clientMutationId}}'
```

Post a question (top-level comment), or reply in a thread by adding `replyToId`, the id of the question comment:

```sh
gh api graphql -f discussionId=DISCUSSION_ID -f body="..." -f query='
mutation($discussionId:ID!,$body:String!){
  addDiscussionComment(input:{discussionId:$discussionId,body:$body}){comment{id url}}
}'

gh api graphql -f discussionId=DISCUSSION_ID -f replyToId=COMMENT_ID -f body="..." -f query='
mutation($discussionId:ID!,$replyToId:ID!,$body:String!){
  addDiscussionComment(input:{discussionId:$discussionId,replyToId:$replyToId,body:$body}){comment{id url}}
}'
```

Rewrite the body:

```sh
gh api graphql -f discussionId=DISCUSSION_ID -f body="..." -f query='
mutation($discussionId:ID!,$body:String!){
  updateDiscussion(input:{discussionId:$discussionId,body:$body}){discussion{id}}
}'
```

Close as resolved:

```sh
gh api graphql -f discussionId=DISCUSSION_ID -f query='
mutation($discussionId:ID!){
  closeDiscussion(input:{discussionId:$discussionId,reason:RESOLVED}){discussion{closed}}
}'
```
