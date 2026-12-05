---
trdd-id: N5YKAJ90
title: Correct stale generated help assertions in setup archive tests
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

# Correct stale generated help assertions in setup archive tests

Confirmed pre-fix observation, as verified by the coordinator: the generated-help assertions in `test_setup_archive_parts.py` (former lines 1012–1013) expected stale help text relative to `github_download.py:1208–1218`. This is distinct from TRDD-VSNPQNK8, which concerns counting option declarations rather than examples.

## Approval log

- 2026-12-05T14:27:11+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
