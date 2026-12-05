---
trdd-id: X8RGFDYP
title: Check writable ZIP staging at the fsync descriptor
column: backburner
status: tasked
created: 2026-12-05T15:18:32+0100
updated: 2026-12-05T15:18:32+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T15:18:32+0100
---

# Check writable ZIP staging at the fsync descriptor

The existing test mocks Path.open even though ZIP staging no longer uses it. Check writability at the real fsync descriptor and confirm the published ZIP payload is intact.

## Approval log

- 2026-12-05T15:18:32+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
