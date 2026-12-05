---
trdd-id: 0IADJMQC
title: Check ZIP executable bits against independent Git modes on Windows
column: backburner
status: tasked
created: 2026-12-05T14:27:11+0100
updated: 2026-12-05T14:27:11+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:27:11+0100
---

# Check ZIP executable bits against independent Git modes on Windows

Confirmed pre-fix observation, as verified by the coordinator: the ZIP executable-bit test in `test_setup_archive_parts.py` (former lines 164–192) compared against the on-disk mode only. On Windows it omitted an independent expectation based on the Git mode. This is distinct from TRDD-0QCVULXZ, which concerns the verified archive bytes used for ZIP-only cleanup.

## Approval log

- 2026-12-05T14:27:11+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
