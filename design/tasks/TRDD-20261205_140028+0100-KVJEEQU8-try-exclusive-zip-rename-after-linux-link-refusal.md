---
trdd-id: KVJEEQU8
title: Try exclusive ZIP rename after Linux link refusal
column: backburner
status: tasked
created: 2026-12-05T14:00:28+0100
updated: 2026-12-05T14:00:28+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:00:28+0100
---

# Try exclusive ZIP rename after Linux link refusal

Linux EPERM can mean the filesystem does not support hard links. Try the checked exclusive rename on definite Linux EPERM, not on ambiguous I/O errors; preserve the export and never overwrite an occupied ZIP.

## Approval log

- 2026-12-05T14:00:28+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
