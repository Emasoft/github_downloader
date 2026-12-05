---
trdd-id: 0QCVULXZ
title: Bind ZIP-only cleanup to the archive bytes verified in staging
column: backburner
status: tasked
created: 2026-12-05T14:01:19+0100
updated: 2026-12-05T14:01:19+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:01:19+0100
---

# Bind ZIP-only cleanup to the archive bytes verified in staging

Review found a publication-time same-inode rewrite can become the new cleanup baseline. Bind cleanup to the digest computed from the verified private stage; refuse changed public bytes without deleting the export.

## Approval log

- 2026-12-05T14:01:19+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
