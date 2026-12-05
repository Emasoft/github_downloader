---
trdd-id: YT8JLFW8
title: Clean ZIP-only exports with unwritable POSIX directories
column: backburner
status: tasked
created: 2026-12-05T12:33:35+0100
updated: 2026-12-05T12:33:35+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T12:33:35+0100
---

# Clean ZIP-only exports with unwritable POSIX directories

Greptile PR #1 comment 4810676498. Retrying deletion after changing the child mode cannot fix an unwritable parent. Scope permission changes to the verified export tree and regression-test permissions.

## Approval log

- 2026-12-05T12:33:35+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
