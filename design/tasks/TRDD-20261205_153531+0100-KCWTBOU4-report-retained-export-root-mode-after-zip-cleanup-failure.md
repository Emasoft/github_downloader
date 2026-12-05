---
trdd-id: KCWTBOU4
title: Report retained export root mode after ZIP cleanup failure
column: backburner
status: tasked
created: 2026-12-05T15:35:31+0100
updated: 2026-12-05T15:35:31+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T15:35:31+0100
---

# Report retained export root mode after ZIP cleanup failure

Verified read-only POSIX ZIP-only cleanup may grant owner write before a failed detach. Recovery identifies the retained export path but does not report any observed mode change. Report the original and observed permission modes only for a retained root whose identity can be confirmed, without changing recovery behavior.

## Approval log

- 2026-12-05T15:35:31+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
