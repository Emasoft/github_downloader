---
trdd-id: BDWL7D4B
title: Preserve downloads when ZIP packaging fails
column: backburner
status: tasked
created: 2026-12-04T21:41:31+0100
updated: 2026-12-04T21:41:31+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T21:41:31+0100
npt: [1PV04M8G]
---

# Preserve downloads when ZIP packaging fails

## Scope

After the verified local baseline, make ZIP packaging failures recoverable without losing a completed download or overwriting an existing archive. Keep the retained path visible in the error.

## Acceptance checks

- A controlled packaging failure preserves the completed folder in default and --zip-only modes.
- The error identifies the retained folder and a safe way to finish packaging it.
- Recovery does not overwrite an existing archive.
- Verify with the focused local archive tests before a separate local commit. No push.

## Approval log

- 2026-12-04T21:41:31+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
