---
trdd-id: DOSJ8O8Z
title: Validate the Windows ZIP export root with a native no-follow handle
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

# Validate the Windows ZIP export root with a native no-follow handle

Check the destination export root by opening it without following its final component and rejecting reparse points by handle. Hold that handle through the archive read.

## Approval log

- 2026-12-05T14:35:37+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
