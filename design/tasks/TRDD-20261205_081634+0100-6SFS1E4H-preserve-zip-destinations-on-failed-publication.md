---
trdd-id: 6SFS1E4H
title: Preserve ZIP destinations on failed publication
column: todo
status: tasked
created: 2026-12-05T08:16:34+0100
updated: 2026-12-05T10:06:51+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T08:16:34+0100
---

# Preserve ZIP destinations on failed publication

The ZIP fallback currently reserves the destination, attempts replacement, then unconditionally unlinks the destination on replacement failure. Do not remove a destination whose ownership cannot be established. Preserve successful publication, no-overwrite behavior, and folder retention on ZIP failure. Validate with focused failure-path checks using mocks and synthetic files.

## Approval log

- 2026-12-05T08:16:34+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-05 — User selected “Authorize review (Recommended)” in AskUserQuestion, authorizing one more ZIP review round. ZIP drafts remain unstaged until review passes. UBS and release QA still apply.
