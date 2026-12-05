---
trdd-id: EQT3PIDR
title: Refuse shared Windows attributes during ZIP-only cleanup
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

# Refuse shared Windows attributes during ZIP-only cleanup

Read-only retries must confirm the entry has exactly one link before chmod. Keep the verified ZIP and report a cleanup error when that condition is not met.

## Approval log

- 2026-12-05T14:00:28+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
