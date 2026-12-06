---
trdd-id: K9UFC2SM
title: Restore committed pathlib gate for ZIP identity assertion
column: todo
status: tasked
created: 2026-12-05T11:53:20+0100
updated: 2026-12-05T21:53:11+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T11:53:20+0100
---

# Restore committed pathlib gate for ZIP identity assertion

Exact candidate 6a92c01 fails the committed pathlib gate with PTH121 in the ZIP staging cleanup test. Replace os.path.samefile(stage, archive) with stage.samefile(archive), preserving the inode identity assertion. Do not change the gate baseline. Verify against the committed candidate before push.

## Approval log

- 2026-12-05T11:53:20+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Evidence

Commit b0abfca uses stage.samefile(archive), preserving inode identity. Pre-push QA on b0abfca and 7460625 passed the pathlib gate and archive suite. Confirm baseline parity and terminal transition eligibility before closure.
