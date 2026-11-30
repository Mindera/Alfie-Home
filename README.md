# Alfie Home

The Home Repo for the Alfie project: one folder that holds every Alfie repo, the shared agent skills
and the cross-repo docs. Agent sessions start here.

## Setup

```bash
git clone git@github.com:Mindera/alfie-home.git ~/Workspace/Alfie-Home
~/Workspace/Alfie-Home/bootstrap.sh
```

`bootstrap.sh` checks your access to each Alfie repo, clones the ones that are missing into this
folder and prints a readiness report. It never touches a repo that is already cloned, so it is safe
to re-run. Add `--deps` to also install each repo's dependencies.

## Use

```bash
cd ~/Workspace/Alfie-Home && claude
```

## Add a repo

Add a pointer line under `## Repos` in `CLAUDE.md`, then run `./bootstrap.sh`.

## Skills

`.claude/skills/` holds the [mattpocock/skills](https://github.com/mattpocock/skills) `engineering`
and `productivity` groups at the tag in `.claude/skills/.mattpocock-skills`. To move to a new tag,
change `SKILLS_TAG` in `bootstrap.sh`, run `./bootstrap.sh --update-skills` and commit the result.
