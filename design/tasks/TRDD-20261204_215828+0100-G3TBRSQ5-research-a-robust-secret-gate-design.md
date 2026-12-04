---
trdd-id: G3TBRSQ5
title: Research a robust secret-gate design
column: backburner
status: tasked
created: 2026-12-04T21:58:28+0100
updated: 2026-12-04T21:58:28+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: audit
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T21:58:28+0100
---

# Research a robust secret-gate design

## Why

The baseline commit proceeded with one recorded false positive: the pinned detector matches the Git credential-helper argument name at github_download.py:138. Owner directive 2026-12-04: file the research, proceed with the commit and the public release.

## Questions

- How should a staged-secret gate distinguish a credential-helper argument name from a credential value?
- How should the gate scan itself without matching its own positive control, without an allowlist and without literal splitting?
- Is a per-finding, printed, reviewed exemption record a better design than editing scanner allowlists? If so, what should its schema and review workflow be?
- What verification proves an exemption cannot silently widen?

## Output

An evidence-based recommendation, with the alternative approaches compared, and a follow-up TRDD for whichever change is chosen. No suppression or quiet allowlisting is acceptable.

## Constraint

Do not edit the upstream secrets-shield-core repository. Project-side decisions only.

## Approval log

- 2026-12-04T21:58:28+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
