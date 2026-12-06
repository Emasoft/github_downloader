---
trdd-id: XYU4I9JU
title: Plan releases from a published tag range with git-cliff
column: todo
status: tasked
created: 2026-12-05T07:24:15+0100
updated: 2026-12-05T21:53:11+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: infra
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T07:24:15+0100
---

# Plan releases from a published tag range with git-cliff

## Scope
Add a release-scope planner that prepares and verifies release notes from a committed tag range with the pinned git-cliff version and repository configuration. Planning and verification do not create tags or publish releases. This does not close TRDD-A05MI7SP, which owns commit-time version and changelog preparation and hook verification.
Maintainer implementation decision, 2026-12-05: the initial release planner runs on macOS arm64 with Apple Command Line Tools Git and the SHA-256-pinned official git-cliff archive. This is a release-host requirement only; downloader and CI platform support are unchanged. Release verification must pass on the maintainer host before promotion. The caller verifies the latest applicable published baseline against GitHub; the offline planner verifies its local tag and ancestry and rejects a missing baseline.
User directive, 2026-12-05: “there should be only one branch, the main branch”. Keep `main` as the only long-lived branch. Do not rewrite history or bypass CI.

Completed milestones by role: content — PR #1; release bookkeeping — PR #2; release — v1.0.0; install docs — PR #3; local cleanup — preserved `4dade35` via merge `7460625`. As last verified on 2026-12-05, PR #4 was open. Recheck its state when resuming; this card remains open.

Remote branch deletion is a separate maintainer action, never part of planner preview or verify. On the same remote where deletion would occur, obtain the exact live topic ref SHA and the current `refs/heads/main` SHA and prove the topic SHA is an ancestor of that main SHA (for example, `git merge-base --is-ancestor <topic-sha> <main-sha>` must exit 0). Bind any deletion to the exact verified topic ref and SHA with `--force-with-lease=refs/heads/<topic>:<verified-topic-sha>`. If the topic ref moves or the lease fails, stop and reverify; never refresh the lease without repeating the proof. The topic lease does not protect `main`: skip deletion if `main` can lose the verified ancestry before deletion completes. Use complete, unaltered commit history: disable replacement objects, reject grafts and shallow history, and skip deletion if ancestry cannot be proved.

## Acceptance criteria
- [ ] Select the latest published release tag reachable from the candidate commit. Ignore unpublished and unreachable tags; verify the selected tag resolves to an ancestor and define the first-release case explicitly. Fail closed if publication status or ancestry cannot be verified.
- [ ] Render notes with git-cliff from the verified baseline tag (exclusive) through the exact candidate SHA (inclusive). Verify byte-for-byte parity with the committed release-notes section and the exact notes payload intended for publication; fail on a mismatch.
- [ ] Verify the candidate ancestry, expected tag, and committed release version at the candidate SHA, not from the index or working tree. Reject wrong ancestry, stale plans, and version mismatches.
- [ ] Do not create a release tag until required checks are green for the exact merged SHA on the release branch. A green PR head or earlier commit is not sufficient. Reverify range, notes, and version against that merged SHA and tag only that SHA.

## Approval log

- 2026-12-05T07:24:15+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
