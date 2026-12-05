---
trdd-id: Y5A8LZZR
title: Fix CLI documentation drift against runtime behavior
column: todo
status: tasked
created: 2026-12-05T07:04:55+0100
updated: 2026-12-05T07:10:40+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T07:04:55+0100
---

# Fix CLI documentation drift against runtime behavior

## Problem
CLI documentation omits options, and current help describes names with trailing spaces or periods as universally rejected. The runtime name check rejects them only on Windows; on POSIX, successful exports retain and report those names. This is broader than the dash-prefixed path example in TRDD-SQAR99Y3 and does not decide the separate documentation gate question in TRDD-CNDUS8MU.

## Acceptance criteria
- [ ] Inventory every option, alias, and default from the live runtime parser, not from existing documentation, and reconcile each with the actual rendered `--help` and the generated help in `README.md` and `SKILL.md`. Record any intentionally hidden options. Verify that platform and path-context claims match runtime handling of trailing spaces and periods.
- [ ] Generate CLI help and examples from the shared parser and example templates, and embed the generated help in `README.md` and `SKILL.md`. The full guide (`README_github_download.md`) may link to the generated help instead of duplicating it.
- [ ] Audit the actual rendered `--help` output and the generated help in `README.md` and `SKILL.md` against the runtime option inventory and behavior. Check for omissions, obsolete platform claims, and misleading examples; preserve a genuine dash-prefixed path example.
- [ ] Generator QA: preserve each target’s existing LF or CRLF line endings; stage both writes before replacing either target; replace each target atomically and report any partial update, naming which target was updated and which failed.

## Approval log

- 2026-12-05T07:04:55+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
