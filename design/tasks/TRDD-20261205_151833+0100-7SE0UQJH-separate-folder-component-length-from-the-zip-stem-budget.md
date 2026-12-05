---
trdd-id: 7SE0UQJH
title: Separate folder component length from the ZIP stem budget
column: backburner
status: tasked
created: 2026-12-05T15:18:33+0100
updated: 2026-12-05T15:18:33+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T15:18:33+0100
---

# Separate folder component length from the ZIP stem budget

The existing component-length test expects a 253-byte folder name to fail. Keep rejecting names of 256 bytes but accept 253 and 255 bytes; the ZIP filename has a separate stem budget.

## Approval log

- 2026-12-05T15:18:33+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
