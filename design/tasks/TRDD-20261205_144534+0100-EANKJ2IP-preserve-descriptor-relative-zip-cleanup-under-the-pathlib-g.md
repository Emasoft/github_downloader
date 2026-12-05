---
trdd-id: EANKJ2IP
title: Preserve descriptor-relative ZIP cleanup under the pathlib gate
column: backburner
status: tasked
created: 2026-12-05T14:45:34+0100
updated: 2026-12-05T14:45:34+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:45:34+0100
---

# Preserve descriptor-relative ZIP cleanup under the pathlib gate

The staged pathlib gate reports PTH208 for os.listdir in _zip_cleanup_names. Use context-managed os.scandir(descriptor) without falling back to path traversal or changing allowances.

## Approval log

- 2026-12-05T14:45:34+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
