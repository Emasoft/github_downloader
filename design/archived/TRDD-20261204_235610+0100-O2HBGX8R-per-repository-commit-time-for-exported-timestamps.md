---
trdd-id: O2HBGX8R
title: Per-repository commit time for exported timestamps
column: complete
status: archived
created: 2026-12-04T23:56:10+0100
updated: 2026-12-05T00:00:09+0100
current-owner: user
created-by: user
task-type: bugfix
min-approval-requirement: none
assignee: user
mandate: true
mandated-by: none
approved: true
approval-judge: user
approval-datetime: 2026-12-04T23:56:10+0100
implementation-commits: [5d557c6]
---

# Per-repository commit time for exported timestamps

write_export stamps every exported file with one epoch taken from next(iter(by_repository), None) -- whichever repository happens to be first in insertion order. A download that resolves a submodule therefore stamps the submodule's files with the parent repository's commit time, and the summary line claims a single commit's time for content that came from several.

Correct behaviour: resolve the commit time per repository (Repository.commit_time already exists) and stamp each node with its own repository's epoch.

Related: os.utime runs before create_zip, and ZipInfo.from_file copies st_mtime, so the ZIP inherits the commit time only because of that ordering. No comment states the dependency and no test asserts it.

## Approval log

- 2026-12-04T23:56:10+0100 — MANDATE issued by user (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-05T00:00:09+0100 — COMPLETE by user. fixed in 5d557c6: per-repository commit epoch, mtime test, utime-before-ZIP ordering.

## Acceptance criteria

- [x] write_export resolves a commit epoch per repository, not one global epoch
- [x] each exported file is stamped from its own node repository epoch
- [x] a test asserts the stamped mtime equals the commit epoch
- [x] os.utime runs before create_zip so ZIP entries inherit the commit time
