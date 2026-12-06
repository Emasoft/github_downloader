---
trdd-id: 8XYBXJAC
title: Resolve release planner UBS command taint finding
column: todo
status: tasked
created: 2026-12-05T07:52:59+0100
updated: 2026-12-06T11:55:38+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: security
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T07:52:59+0100
---

# Resolve release planner UBS command taint finding

## Finding
Reported scanner result: UBS exit 1, `python.taint.command`, at `scripts/release_plan.py:33`. This is a scanner finding, not a verified exploit. The reported call uses subprocess argv without a shell; fixed command names are resolved through `PATH`. No-shell invocation alone does not establish that the selected executable is trusted.

## Acceptance criteria
- [ ] Trace executable selection, the provenance of `PATH`, and argv inputs through the planner and supported release entry points. Document the trust boundary and address any unsafe resolution or input flow confirmed by the trace.
- [ ] Obtain a green UBS result on the release candidate without suppressing, excluding, or weakening the check before release.

## Approval log

- 2026-12-05T07:52:59+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## Evidence

2026-12-06: every subprocess argv[0] in scripts/release_plan.py is absolute or pinned (/bin/ls, /usr/bin/codesign, the fixed Apple Git path, the SHA-256-checked git-cliff staged under the private root, and sys.executable after an is_absolute() check); child processes get PATH=/usr/bin:/bin. Not yet traced: where tag, SHA and path arguments come from, and whether any other release entry point exists, so criterion 1 stays open. Criterion 2 is not met for v1.0.0: no UBS record from before that tag exists. ubs scripts/release_plan.py --fail-on-warning exited 0 on 2026-12-06 on bytes identical to v1.0.0.
