---
trdd-id: D1LGFOYT
title: Retry detaching a verified read-only export on Linux
column: backburner
status: tasked
created: 2026-12-05T15:25:50+0100
updated: 2026-12-05T15:25:50+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T15:25:50+0100
---

# Retry detaching a verified read-only export on Linux

Hosted Ubuntu CI at 49a0f87efb88ff99c244b76b566d251bfc57101d reported PermissionError EACCES moving a read-only export root into the private cleanup directory in test_zip_only_removes_nested_read_only_posix_directories. Extend the existing Darwin verified descriptor chmod and retry to Linux.

## Approval log

- 2026-12-05T15:25:50+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
