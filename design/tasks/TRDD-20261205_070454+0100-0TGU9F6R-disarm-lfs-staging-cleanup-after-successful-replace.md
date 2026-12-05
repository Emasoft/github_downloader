---
trdd-id: 0TGU9F6R
title: Disarm LFS staging cleanup after successful replace
column: todo
status: tasked
created: 2026-12-05T07:04:54+0100
updated: 2026-12-05T07:04:54+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T07:04:54+0100
---

# Disarm LFS staging cleanup after successful replace

## Problem
At `github_download.py:1799–1801`, the LFS staging cleanup still targets the old staging name after a successful replace. A different file recreated at that name before cleanup can be unlinked.

## Acceptance criteria
- [ ] Disarm staging cleanup only after replace succeeds; an error before or during replace still removes the task-owned staging file.
- [ ] Verify failure cleanup by forcing replace to fail after staging and checking that the staging file is removed.
- [ ] Verify recreated-name retention deterministically: recreate the former staging name with distinct content immediately after a real successful replace and before cleanup would run. Check that the recreated file remains intact and that the destination contains the published LFS bytes.

## Approval log

- 2026-12-05T07:04:54+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
