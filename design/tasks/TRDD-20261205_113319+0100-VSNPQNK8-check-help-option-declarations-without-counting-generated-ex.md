---
trdd-id: VSNPQNK8
title: Check help option declarations without counting generated examples
column: todo
status: tasked
created: 2026-12-05T11:33:19+0100
updated: 2026-12-05T21:53:11+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T11:33:19+0100
---

# Check help option declarations without counting generated examples

Exact pre-push candidate 0cc1600 failed test_setup_archive_parts.py:597 because the regex counted two epilog prose lines in addition to the declaration. Limit uniqueness checks to option declaration lines; retain help coverage and example validation. Do not edit help to satisfy this assertion.

## Approval log

- 2026-12-05T11:33:19+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Evidence

Correction: the regex matched one declaration and two epilog prose lines, not generated examples.
Commit 6a92c01 excludes the examples epilog and checks declaration-shaped lines before it. Exact merge 7460625 passed the archive suite and CLI example validation. Before closure, verify declaration-only scope and that the fix did not rely on editing help.
