---
trdd-id: 8IIROU4I
title: Retry complete disk samples after fixture cleanup races
column: todo
status: tasked
created: 2026-12-05T11:58:05+0100
updated: 2026-12-05T21:53:12+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T11:58:05+0100
---

# Retry complete disk samples after fixture cleanup races

Exact candidate b0abfcab04d16182525728913e05c76c638a8da8 passed its nine pre-suite checks and six suites. The sampled 4 GB watchdog aborted after du encountered a disappearing resolver fixture directory. Discard failed traversals, promptly retry complete samples under a fixed deadline, and stop on persistent errors or an over-budget complete sample. Preserve the failed run as evidence. Run the exact candidate once more after validating the scratch sampler repair.

## Approval log

- 2026-12-05T11:58:05+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Evidence

The rerun of b0abfcab04d16182525728913e05c76c638a8da8 passed all eight suites and exited zero. The sampler skipped vanished entries in the same traversal; this does not prove whole-sample retry. Discard transiently failed samples and restart within the original deadline, bounding each attempt by the time remaining. Exit nonzero on nonretryable error, deadline exhaustion without a complete sample, or a complete sample over 4 GB.
