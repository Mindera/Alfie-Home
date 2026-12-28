# Where the Advance job's log is kept

Research for [Alfie-Home #27](https://github.com/Mindera/Alfie-Home/issues/27), part of map [#24](https://github.com/Mindera/Alfie-Home/issues/24). Read 2026-12-28.

Case: a GitHub Actions job in a public repo runs Claude Code. We want its full transcript for retros. The transcript may quote code from a private repo.

Each claim is marked **docs** (GitHub's own documentation), **observed** (anonymous `curl` against github.com / api.github.com on 2026-12-28, public repo `actions/upload-artifact`), or **inference**.

## Short answer

Anything the job leaves on a public repo (run log, job summary, artifact) is readable by every signed-in GitHub user, and lives 90 days at most. Neither fits a transcript that quotes private code. Keep the transcript out of the run, and push it to a private repo.

## 1. Who can read what on a public repo

| Thing | Anonymous | Any signed-in user | Source |
| --- | --- | --- | --- |
| Run page, job list, artifact names and metadata | Yes | Yes | observed: run page 200, `GET /actions/artifacts` 200, artifact name in page HTML |
| Run log (web) | No, "Sign in to view logs" | Yes | docs [1], observed |
| Run log (REST) | No, 403 | Yes | docs [2], observed |
| Artifact download (web or REST) | No, 401 | Yes | docs [3][4][5], observed |
| Job summary | Not tested | Yes | docs [1][6] |

- **docs** "You must be logged in to a GitHub account to view workflow run information, including for public repositories." Viewing, searching and downloading logs need "Read access to the repository". [1]
- **docs** Downloading an artifact needs "Read access to the repository". [3] The artifact URL: "Users must be logged-in in order for this URL to work." [5]
- **docs** REST: "Anyone with read access to the repository can use this endpoint" for artifacts and job logs. [2][4]
- **docs** "Public repositories are accessible to everyone on the internet." [7] So read access on a public repo = everyone.
- **inference** from the above: any signed-in GitHub user, with no tie to the org, can read the log and download the artifact. Write access is not needed. Sign-in is the only gate.
- **docs** Write access is needed only to delete logs or artifacts. [1][8]
- **docs** Job summaries "are shown on the workflow run summary page". The docs give no separate access rule for them, so the run-information rule in [1] applies. [6]
- **docs** Summaries mask registered secrets only: "Summaries automatically mask any secrets that might have been added accidentally." [6] Private code is not a secret to the masker (**inference**).

## 2. Retention

| | Default | Range | Source |
| --- | --- | --- | --- |
| Public repo | 90 days | 1 to 90 days | docs [9] |
| Private repo | 90 days | 1 to 400 days | docs [9] |

- **docs** Set in repo Settings > Actions > General > "Check, workflow run, status, artifact and log retention". Same setting at organization and enterprise level; a repo cannot exceed the org or enterprise limit. [9][10]
- **docs** A change applies to new objects only, not existing ones. [9]
- **docs** Per artifact: `retention-days` on `actions/upload-artifact`, "Minimum 1 day. Maximum 90 days unless changed from the repository settings page"; it "cannot exceed the retention limit set by the repository, organization, or enterprise". [5][11]
- **docs** From 2026-10-01 the same policy also covers checks, workflow runs and commit statuses, not only artifacts and logs. [9][10]
- **docs** Logs and artifacts can be deleted early by anyone with write access. Deleted artifacts cannot be restored. [1][8]
- **docs** Logs and job summaries "do not count towards the repository owner's artifact storage allowance". Artifacts do. [12]

## 3. Options to keep it private or longer

| Option | Private? | Longer than 90 days? | Cost | Status |
| --- | --- | --- | --- | --- |
| A. Do not print the transcript to the run log or summary | Needed by every other option | No | Debugging a failed run from the log gets harder | inference |
| B. Encrypted artifact on the public repo | Yes, while the key is safe | No, 90 days max | A key as a secret; decrypt by hand; ciphertext is public to all signed-in users for 90 days | docs for the pieces, inference for the whole |
| C. Push transcript to a private repo | Yes | Yes, no expiry | A credential for the private repo stored as a secret in the public repo | docs for the pieces, inference for the whole |
| D. Push transcript to a branch of the public repo | No | Yes | None | inference, ruled out |
| E. Run the workflow from a private repo | Yes | Up to 400 days | Paid minutes and storage; trigger and posting must cross repos | docs for limits and billing, inference for wiring |
| F. External storage (S3 or similar, via OIDC) | Yes | Yes | New infra and cloud account | inference |

Notes per option:

- **A.** **docs** The only log redaction GitHub offers is for secrets and `::add-mask::` values; it masks per whitespace-separated word and "automatic redaction is not guaranteed". [6][13] **inference** It cannot hide a transcript; the job must simply not write it to stdout or `GITHUB_STEP_SUMMARY`. Whether the Claude Code action prints the transcript by default was not checked here: check its options before building.
- **B.** **docs** GitHub documents no artifact encryption and no per-artifact access control. [5][11] **docs** GitHub does document encrypting a file with `gpg` and a passphrase kept as a secret, for large secrets. [14] **inference** The same pattern works for a transcript before upload. Still bound by 90 days.
- **C.** **docs** `GITHUB_TOKEN` "permissions are limited to the repository that contains your workflow". [15] **docs** `actions/checkout` takes `repository` plus a `token` (PAT) or `ssh-key` for another private repo. [16] **inference** Commit the transcript there; git history has no retention limit and access follows the private repo's members. The credential should be write-scoped to that one repo only (fine-grained PAT, deploy key or GitHub App token). Risk: a secret in a public repo that can write to a private one; it is not exposed to fork pull requests, and Advance starts by hand or label, not by PR.
- **D.** **inference** A branch of a public repo is public to anonymous readers too: worse than the run log.
- **E.** **docs** Private repo retention goes to 400 days; logs and artifacts need read access to that repo. [1][9] **docs** Standard GitHub-hosted runners are free in public repos; private repos draw on the plan's included allowance, then pay; extra artifact storage is $0.25 per GB per month. [12] **inference** A label on a public-repo issue does not start a workflow in another repo, so the trigger needs a relay or manual `workflow_dispatch`, and posting to the board needs a cross-repo token (already planned: the driver's account posts, #26). 400 days is still a limit.
- **F.** **inference** Not offered by GitHub's Actions docs as a log store; possible with any upload step. Most setup of all.

## 4. Recommendation

Keep the Advance job in the public repo (free, label trigger works). Do A + C:

1. Keep the transcript out of the run log and the job summary. Log only status lines.
2. At job end, commit the transcript to a private repo (e.g. one file per run), with a credential that can write to that repo only.
3. Upload no artifact. If a quick-look copy is wanted, use B and accept 90 days.

Why: it is the only option that is both private and unlimited in time, with no new infra and no paid minutes. E is the fallback if a write credential in the public repo is not acceptable.

Open points for the spec: confirm the Claude Code action can run without echoing the transcript; pick the private repo and credential type.

## Sources

1. https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs
2. https://docs.github.com/en/rest/actions/workflow-jobs
3. https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts
4. https://docs.github.com/en/rest/actions/artifacts
5. https://github.com/actions/upload-artifact/blob/main/README.md
6. https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands
7. https://docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories
8. https://docs.github.com/en/actions/how-tos/manage-workflow-runs/remove-workflow-artifacts
9. https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository
10. https://docs.github.com/en/organizations/managing-organization-settings/configuring-the-retention-period-for-github-actions-artifacts-and-logs-in-your-organization
11. https://docs.github.com/en/actions/how-tos/writing-workflows/choosing-what-your-workflow-does/storing-and-sharing-data-from-a-workflow
12. https://docs.github.com/en/billing/concepts/product-billing/github-actions
13. https://docs.github.com/en/actions/reference/security/secure-use
14. https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
15. https://docs.github.com/en/actions/concepts/security/github_token
16. https://github.com/actions/checkout/blob/main/README.md
