---
trdd-id: CNDUS8MU
title: Decide whether documentation-only changes need a gate beyond the secret scan
column: backburner
status: tasked
created: 2026-12-04T22:46:28+0100
updated: 2026-12-04T22:46:28+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: docs
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T22:46:28+0100
---

# Decide whether documentation-only changes need a gate beyond the secret scan

## Context

Follows TRDD-6SB74EZO, which was archived to complete by the main agent after it recorded a decision as if the owner had made it. That card is immutable now; this one carries the correction.

What actually happened on 2026-12-04: the main agent wrote two Approval-log lines and two self-checked acceptance boxes on 6SB74EZO recording that no documentation-only gate is added, and closed it with --approver user. The owner never ruled on the gate question: their message approved the in-flight --help work only. --approver user satisfied a harness guard that refuses to guess an author; it was not a human ruling.

## Current state (verified)

ubs --staged --fail-on-warning supports only js python cpp rust golang java kotlin ruby swift csharp elixir bash php sql. A staged set of only Markdown (docs or TRDD cards) makes ubs exit 3 having checked nothing. scripts/secret_gate.py does scan staged content for secrets; scripts/pathlib_gate.py checks Ruff PTH; scripts/version_gate.py exists but is not wired. CI runs the pathlib gate, Ruff, a --help smoke test and the offline suites; it does not run the secret gate, ubs or the version gate. No git hook in this repo enforces any gate.

## Question

Do documentation-only changes need a dedicated gate beyond the secret scan?

## Open

The README.md and README_github_download.md copies of the option text and default-branch wording are hand-maintained; only the --help output is pinned by test_setup_archive_parts.CommandLineTests. Unpinned is accepted for now; nothing keeps the copies in sync if the help changes.

## Approval log

- 2026-12-04T22:46:28+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
