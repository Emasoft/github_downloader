---
trdd-id: 0ID28U3X
title: Keep ZIP verification and publication in an owned staging directory
column: backburner
status: tasked
created: 2026-12-05T13:39:48+0100
updated: 2026-12-05T13:39:48+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T13:39:48+0100
---

# Keep ZIP verification and publication in an owned staging directory

Review of TRDD-9X0ZQCYT found a public staging pathname can change after verification, and an initial fstat failure silently leaves staging. Put staging inside a private sibling directory, check final file identity before success, and report uncertain results while retaining the export. Test stage replacement before publication succeeds and no ZIP-only deletion on mismatch.

## Approval log

- 2026-12-05T13:39:48+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
