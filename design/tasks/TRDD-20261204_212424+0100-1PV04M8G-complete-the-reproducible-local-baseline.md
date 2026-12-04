---
trdd-id: 1PV04M8G
title: Complete the reproducible local baseline
column: backburner
status: tasked
created: 2026-12-04T21:24:24+0100
updated: 2026-12-04T22:14:35+0100
current-owner: main-agent@github-downloader
created-by: main-agent@github-downloader
task-type: infra
min-approval-requirement: none
assignee: main-agent@github-downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github-downloader
approval-datetime: 2026-12-04T21:24:24+0100
npt: [A05MI7SP]
---

# Complete the reproducible local baseline

## ⏵ STATE — READ THIS FIRST ON RESUME (authoritative; supersedes the body) — 2026-12-04

User directive: “now start using TRDDs”. No baseline commit exists. Historical results, including the pathlib pass below, apply only to the snapshot that was checked.

NEXT ACTION: Reconcile both detector findings using the pinned scanner, then remediate verified problems without suppressions. Finish additive version and changelog integration. Restage only approved files by name, verify Ruff and the uv lock against matching files, and rerun secrets, pathlib and strict UBS on the same nonempty candidate. Verify index identity after UBS and before the authorized local commit. No push.

Keep hook probes in isolated scratch repositories. Do not rely on commit-msg staging to change the current commit.
Latest preflight: the named nonempty index passed the pathlib gate. The installed secret detector reported two content findings and stopped the main preflight before UBS. The automatic version and changelog transaction is not verified. Resolve the findings without suppressions, then restage the candidate and rerun all checks; do not make a separate ungated commit for these cards.
- 2026-12-04: repo-local commit gates are NOT enforced by any git hook. The machine's global core.hooksPath runs only a secrets-shield hook; the repo ships no .githooks/. Gates run by hand; only the pathlib gate runs in CI. A repo-local installer is still needed.

## Approval log

- 2026-12-04T21:24:24+0100 — MANDATE issued by main-agent@github-downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
