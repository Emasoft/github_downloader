---
trdd-id: DG5G9C06
title: Export claims a commit timestamp the shallow clone cannot always supply
column: complete
status: archived
created: 2026-12-05T00:00:39+0100
updated: 2026-12-05T00:01:59+0100
current-owner: user
created-by: user
task-type: bugfix
min-approval-requirement: none
assignee: user
mandate: true
mandated-by: none
approved: true
approval-judge: user
approval-datetime: 2026-12-05T00:00:39+0100
implementation-commits: []
---

# Export claims a commit timestamp the shallow clone cannot always supply

Repository.commit_time() runs git log -1 --format=%ct against the pinned commit in a cache cloned with --depth=1. That works for the exported commit, but the export then prints one unconditional summary line: 'Timestamps: every file carries the exported commit time'.

Two gaps follow.

First, when commit_times.get(repository) is None the os.utime call is skipped, so files keep run time while the summary still claims the commit time. Nothing in the output distinguishes the two cases.

Second, the summary is printed even when zero files were exported and no timestamp was applied, so a --zip-only run of an empty selection still asserts a stamping that never happened.

Acceptance criteria:
- the summary counts how many files were actually stamped and only claims what was applied
- a repository whose commit time cannot be resolved is named in the output rather than silently skipped
- a test covers the None-epoch path

## Approval log

- 2026-12-05T00:00:39+0100 — MANDATE issued by user (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-05T00:01:59+0100 — COMPLETE by user. fixed in 8d1493a.

## Acceptance criteria

- [x] the summary counts stamped files instead of claiming all of them
- [x] an unresolvable commit time is named in the output
