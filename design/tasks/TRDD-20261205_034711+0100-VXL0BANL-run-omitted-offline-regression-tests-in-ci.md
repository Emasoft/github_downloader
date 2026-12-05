---
trdd-id: VXL0BANL
title: Run omitted offline regression tests in CI
column: backburner
status: tasked
created: 2026-12-05T03:47:11+0100
updated: 2026-12-05T03:47:11+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: infra
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-05T03:47:11+0100
---

# Run omitted offline regression tests in CI

## Problem
The matrix explicitly selects four suites, omitting atomic-write, export-reporting and other existing regression tests. User directive: “fix , test, push”.

## Scope
Use full portable modules on all three runners, with precise Windows exclusions for POSIX permissions, trailing-space names, symlink privilege and newline filenames. Run the downloader, resolver, LFS and pinned git-cliff version-gate integration suites on Ubuntu. The downloader fixture uses Windows-invalid names and symlinks. Keep strict suite selection and report explicit exclusions. No release or direct push to main. The legacy local runner intentionally remains unchanged; the pre-push check explicitly runs the additional gate tests.

## Acceptance criteria
- [ ] CI selects portable coverage on all three systems and runs the extra integration tests on Ubuntu.
- [ ] Static checks pass and the full tracked test inventory passes locally before the topic-branch push.

## Approval log

- 2026-12-05T03:47:11+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
