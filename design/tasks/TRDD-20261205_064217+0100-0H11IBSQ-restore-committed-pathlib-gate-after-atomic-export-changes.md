---
trdd-id: 0H11IBSQ
title: Restore committed pathlib gate after atomic export changes
column: todo
status: tasked
created: 2026-12-05T06:42:17+0100
updated: 2026-12-06T13:06:39+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T06:42:17+0100
---

# Restore committed pathlib gate after atomic export changes

Hosted run 47483165969 on 97015a98487c00a6a19074663abedf9e308416b2 rejects PTH101, PTH105 and PTH116 on all three platforms. Preserve atomic publication and metadata without weakening the root baseline. Verify against original and corrected commits, then require the full hosted matrix.

## Approval log

- 2026-12-05T06:42:17+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Evidence

2026-12-06 progress, card stays open: with the current gate script, pathlib_gate.py --commit fails on original 97015a9 with exactly PTH101, PTH105 and PTH116 and passes on corrected abaea49 (implementation commit). Hosted matrix passed on later main a5ab5a0 (run 47637059508); no hosted run exists on abaea49 itself. Not yet verified by reading tests: that atomic publication and metadata are preserved after abaea49.
