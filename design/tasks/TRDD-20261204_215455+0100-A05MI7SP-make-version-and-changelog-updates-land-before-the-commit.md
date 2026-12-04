---
trdd-id: A05MI7SP
title: Make version and changelog updates land before the commit
column: backburner
status: tasked
created: 2026-12-04T21:54:55+0100
updated: 2026-12-04T21:56:50+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: infra
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T21:54:55+0100
npt: [WNENUU19]
---

# Make version and changelog updates land before the commit

## Evidence

Probe on git 2.56.1, isolated repositories: a commit-msg hook that stages files does not affect the commit that runs it; the new index entry appears only in the next commit. pre-commit staging does land, but pre-commit runs before a message exists. A named repo-only hook (hook.<name>.event/command) also fails to land.

## Decision

Do not activate a hook that mutates the index from commit-msg. Implement a managed preparation command that derives the version from the parent and the pending message, renders the changelog entry, updates pyproject.toml and CHANGELOG.md, stages only those two files, and then revalidates the staged snapshot. A commit-msg hook may only verify that the message matches the staged version and changelog, and fail closed on mismatch.

## Acceptance checks

- Root commit starts at 0.1.0 with only the stable changelog header.
- Consecutive patch, feature and breaking messages each advance exactly once without tags.
- A blocked message never reaches the changelog.
- uv.lock stays consistent when root metadata changes.
- Verification hook rejects a mismatched or partially staged candidate; no bypass path.
- Focused local tests only; no full suite before a push.

## Approval log

- 2026-12-04T21:54:55+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
