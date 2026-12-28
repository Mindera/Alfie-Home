# Board operations

`gh` has no discussion commands, so every board operation is `gh api graphql`. `REPO_OWNER` and `REPO` come from `gh repo view --json owner,name -q '.owner.login, .name'` or from the URL the driver passed. Write each body to a file and pass it with `-F body=@file`, so Markdown survives quoting.

## Read

Repo id, Discussions state, the General category:

```sh
gh api graphql -f owner=REPO_OWNER -f repo=REPO -f query='
query($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){
  id hasDiscussionsEnabled
  discussionCategories(first:25){nodes{id name}}
}}'
```

The whole board:

```sh
gh api graphql -f owner=REPO_OWNER -f repo=REPO -F number=N -f query='
query($owner:String!,$repo:String!,$number:Int!){viewer{login} repository(owner:$owner,name:$repo){
  discussion(number:$number){
    id title body url closed author{login}
    comments(first:100){pageInfo{hasNextPage endCursor} nodes{
      id url body createdAt author{login} authorAssociation
      reactions(content:THUMBS_UP,first:20){nodes{createdAt user{login}}}
      replies(first:100){pageInfo{hasNextPage endCursor} nodes{
        body createdAt author{login} authorAssociation
        reactions(content:THUMBS_UP,first:20){nodes{createdAt user{login}}}
      }}
    }}
  }
}}'
```

When a `hasNextPage` is true, the board was read in part, its first 100 comments or a thread's first 100 replies: say so in your report.

A 👍 carries a login and no `authorAssociation`. Its login is team when a comment on the board shows it with a team association, or when this prints `admin`, `maintain` or `write`:

```sh
gh api repos/REPO_OWNER/REPO/collaborators/LOGIN/permission -q .permission
```

## Write

Create the session:

```sh
gh api graphql -f repositoryId=REPO_ID -f categoryId=CATEGORY_ID -f title="..." -F body=@file -f query='
mutation($repositoryId:ID!,$categoryId:ID!,$title:String!,$body:String!){
  createDiscussion(input:{repositoryId:$repositoryId,categoryId:$categoryId,title:$title,body:$body}){
    discussion{id number url}
  }
}'
```

Reply in a thread, where `replyToId` is the id of the question comment. Leave `replyToId` out, in all three places, to post a question (top-level comment):

```sh
gh api graphql -f discussionId=DISCUSSION_ID -f replyToId=COMMENT_ID -F body=@file -f query='
mutation($discussionId:ID!,$replyToId:ID!,$body:String!){
  addDiscussionComment(input:{discussionId:$discussionId,replyToId:$replyToId,body:$body}){comment{id url}}
}'
```

Rewrite the body:

```sh
gh api graphql -f discussionId=DISCUSSION_ID -F body=@file -f query='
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
