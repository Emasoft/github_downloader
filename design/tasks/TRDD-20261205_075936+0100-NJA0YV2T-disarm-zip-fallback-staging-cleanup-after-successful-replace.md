---
trdd-id: NJA0YV2T
title: Disarm ZIP fallback staging cleanup after successful replace
column: todo
status: tasked
created: 2026-12-05T07:59:36+0100
updated: 2026-12-05T07:59:36+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T07:59:36+0100
---

# Disarm ZIP fallback staging cleanup after successful replace

## Problem
At `github_download.py:1723–1744`, the ZIP publication fallback uses `Path.replace` after the hard-link attempt fails. After a successful replacement, the `finally` block still unlinks the old staging name, which may now refer to a different file. This is separate from LFS staging cleanup in TRDD-0TGU9F6R.

## Acceptance criteria
- [ ] Disarm cleanup of the ZIP staging name only after `Path.replace` succeeds. Preserve cleanup on replacement failure and after successful hard-link publication, when the staging name still belongs to the operation.
- [ ] Add a focused regression that forces the hard-link fallback, performs the real replacement, and recreates the old staging name with sentinel content before `finally` runs. Verify that the sentinel remains intact and that the destination contains the published ZIP.

## Approval log

- 2026-12-05T07:59:36+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
