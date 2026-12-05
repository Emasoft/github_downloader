---
trdd-id: ZRUUEI3I
title: Use a documented absolute destination for Windows ZIP publication
column: backburner
status: tasked
created: 2026-12-05T15:25:49+0100
updated: 2026-12-05T15:25:49+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T15:25:49+0100
---

# Use a documented absolute destination for Windows ZIP publication

Hosted Windows CI at 49a0f87efb88ff99c244b76b566d251bfc57101d reported WinError 87 in _WindowsZipAPI.publish called from _create_windows_zip during native rename. Use the documented absolute destination form on the first handle-based request, retaining fail-closed publication and collision handling.

## Approval log

- 2026-12-05T15:25:49+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
