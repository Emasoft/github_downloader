---
trdd-id: 0TGU9F6R
title: Disarm LFS staging cleanup after successful replace
column: complete
status: archived
created: 2026-12-05T07:04:54+0100
updated: 2026-12-06T11:42:26+0100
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
implementation-commits: [ba965c4, 82721ae]
---

# Disarm LFS staging cleanup after successful replace

## Problem
At `github_download.py:1799–1801`, the LFS staging cleanup still targets the old staging name after a successful replace. A different file recreated at that name before cleanup can be unlinked.

## Acceptance criteria
- [x] Disarm staging cleanup only after replace succeeds; an error before or during replace still removes the task-owned staging file.
- [x] Verify failure cleanup by forcing replace to fail after staging and checking that the staging file is removed.
- [x] Verify recreated-name retention deterministically: recreate the former staging name with distinct content immediately after a real successful replace and before cleanup would run. Check that the recreated file remains intact and that the destination contains the published LFS bytes.

## Approval log

- 2026-12-05T07:04:54+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-06T11:42:26+0100 — COMPLETE by main-agent@github_downloader. All three acceptance criteria verified on main plus 82721ae.

## Evidence

github_download.py hydrate_lfs_pointer sets temporary = None only after temporary.replace(destination). test_bare_smudge_preserves_reused_staging_path recreates the old staging name after a real replace and keeps it; test_bare_smudge_removes_staging_file_when_replace_fails (82721ae) forces replace to fail and checks the staging file is removed; a mutant disarming cleanup before replace fails that test.
