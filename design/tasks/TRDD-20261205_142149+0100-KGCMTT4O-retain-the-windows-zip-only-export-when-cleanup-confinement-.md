---
trdd-id: KGCMTT4O
title: Retain the Windows ZIP-only export when cleanup confinement is unavailable
column: backburner
status: tasked
created: 2026-12-05T14:21:49+0100
updated: 2026-12-05T14:21:49+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:21:49+0100
---

# Retain the Windows ZIP-only export when cleanup confinement is unavailable

✓ VERIFIED by draft source inspection only: `github_download.py:1958–1975` checks the Windows directory by pathname and yields no directory descriptor. `github_download.py:2090–2120` checks entry paths and then mutates by pathname, including `chmod()` on the read-only retry. Windows ZIP-only cleanup must retain the export when confinement is unavailable.

## Approval log

- 2026-12-05T14:21:49+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
