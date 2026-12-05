---
trdd-id: 05PL379O
title: Preserve ZIP-only cleanup on older supported Python
column: backburner
status: tasked
created: 2026-12-05T12:33:34+0100
updated: 2026-12-05T13:09:09+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T12:33:34+0100
---

# Preserve ZIP-only cleanup on older supported Python

Greptile PR #1 comment 4810676494. package_download uses shutil.rmtree onexc, unavailable before Python 3.12. Preserve the supported standalone Python range.

## Approval log

- 2026-12-05T12:33:34+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## User decision

Keep requested folder
