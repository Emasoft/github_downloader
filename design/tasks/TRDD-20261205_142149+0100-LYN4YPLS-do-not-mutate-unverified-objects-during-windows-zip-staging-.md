---
trdd-id: LYN4YPLS
title: Do not mutate unverified objects during Windows ZIP staging cleanup
column: backburner
status: tasked
created: 2026-12-05T14:21:49+0100
updated: 2026-12-05T14:21:49+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:21:49+0100
---

# Do not mutate unverified objects during Windows ZIP staging cleanup

✓ VERIFIED by draft source inspection only: `github_download.py:1698–1712` checks the staging file and directory by pathname, then calls `unlink()` and `rmdir()` by pathname. Windows ZIP staging cleanup must not mutate unverified objects.

## Approval log

- 2026-12-05T14:21:49+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
