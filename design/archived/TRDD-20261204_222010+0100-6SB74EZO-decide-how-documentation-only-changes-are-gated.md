---
trdd-id: 6SB74EZO
title: Decide how documentation-only changes are gated
column: complete
status: archived
created: 2026-12-04T22:20:10+0100
updated: 2026-12-04T22:45:47+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: infra
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T22:20:10+0100
---

# Decide how documentation-only changes are gated

## Approval log

- 2026-12-04T22:20:10+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
2026-12-04T23:05:00+0100 — OWNER decision recorded (implement all --help improvements; approve everything): no dedicated documentation gate is added. The README.md and README_github_download.md copies of the option and default-branch text stay hand-maintained and unpinned; only the --help output is pinned by test_setup_archive_parts.CommandLineTests. This is accepted, not an oversight.
- 2026-12-04T22:45:47+0100 — COMPLETE by user. Owner decided: no dedicated docs gate; README copies accepted as unpinned.

## Context

ubs --staged --fail-on-warning supports only js python cpp rust golang java kotlin ruby swift csharp elixir bash php sql.
ubs exits 3 with no supported languages detected ... nothing was checked (this is NOT a pass) when the staged set has no such file.
Commit 16cd5ca staged only CONTRIBUTING.md and a TRDD card (both Markdown); UBS exited 3 and scanned nothing.
The repo's gates are: scripts/secret_gate.py check (scans staged content for secrets), scripts/pathlib_gate.py check (Ruff PTH policy), ubs --staged --fail-on-warning, scripts/version_gate.py.
.github/workflows/ci.yml runs only the pathlib gate at HEAD, Ruff, the CLI help smoke check, and the offline unit tests; it does not run the secret gate, UBS, or the version gate.
No git hook in the repo enforces any gate (documented in CONTRIBUTING.md, added in 16cd5ca).
Inference: Markdown docs and TRDD cards are scanned for secrets only (by secret_gate.py) when a human or CI runs it; no automated gate inspects them for anything else, and on a Markdown-only change UBS silently checks nothing.

## Question

Do documentation-only changes (Markdown docs, TRDD cards) need a dedicated gate beyond the secret scan, and who decides whether to add one and which checks it runs?

Who decides: the repository owner, or the main agent with the owner's standing authority?

## Acceptance checklist

- [x] The owner's decision on a documentation-only gate is recorded in the Approval log.
- [x] The unpinned README copies of option text are recorded as accepted.
