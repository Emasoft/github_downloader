---
trdd-id: 669GA1CD
title: Bound ZIP staging names independently of output name
column: backburner
status: tasked
created: 2026-12-05T12:38:03+0100
updated: 2026-12-05T12:38:03+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T12:38:03+0100
---

# Bound ZIP staging names independently of output name

create_zip at github_download.py:1614 embeds destination.name in its temporary basename. A valid final ZIP name at the filesystem component limit can fail during staging. Verify exact archive members and CRC with a supported maximum-length output name.

## Approval log

- 2026-12-05T12:38:03+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
