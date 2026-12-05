---
trdd-id: ZZZBWJE8
title: Keep Windows ZIP stage ownership across CRT handoff
column: backburner
status: tasked
created: 2026-12-05T14:35:37+0100
updated: 2026-12-05T14:35:37+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:35:37+0100
---

# Keep Windows ZIP stage ownership across CRT handoff

An asynchronous interruption during _create_windows_zip native-to-CRT transfer can leave ownership ambiguous. Keep the staging handle native-only; transfer a duplicate, report an indeterminate transfer, and use the original for disposition.

## Approval log

- 2026-12-05T14:35:37+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
