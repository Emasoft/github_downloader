---
trdd-id: Y5A8LZZR
title: Fix CLI documentation drift against runtime behavior
column: complete
status: archived
created: 2026-12-05T07:04:55+0100
updated: 2026-12-06T11:49:05+0100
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
implementation-commits: [ba965c4]
---

# Fix CLI documentation drift against runtime behavior

## Problem
CLI documentation omits options, and current help describes names with trailing spaces or periods as universally rejected. The runtime name check rejects them only on Windows; on POSIX, successful exports retain and report those names. This is broader than the dash-prefixed path example in TRDD-SQAR99Y3 and does not decide the separate documentation gate question in TRDD-CNDUS8MU.

## Acceptance criteria
- [x] Inventory every option, alias, and default from the live runtime parser, not from existing documentation, and reconcile each with the actual rendered `--help` and the generated help in `README.md` and `SKILL.md`. Record any intentionally hidden options. Verify that platform and path-context claims match runtime handling of trailing spaces and periods.
- [x] Generate CLI help and examples from the shared parser and example templates, and embed the generated help in `README.md` and `SKILL.md`. The full guide (`README_github_download.md`) may link to the generated help instead of duplicating it.
- [x] Audit the actual rendered `--help` output and the generated help in `README.md` and `SKILL.md` against the runtime option inventory and behavior. Check for omissions, obsolete platform claims, and misleading examples; preserve a genuine dash-prefixed path example.
- [x] Generator QA: preserve each target’s existing LF or CRLF line endings; stage both writes before replacing either target; replace each target atomically and report any partial update, naming which target was updated and which failed.

## Approval log

- 2026-12-05T07:04:55+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-06T11:49:05+0100 — COMPLETE by main-agent@github_downloader. Acceptance verified; audit basis recorded.

## Evidence

The parser has no hidden (SUPPRESS) options. scripts/sync_cli_docs.py renders --help from build_parser and the nine shared CLI_EXAMPLES into README.md and SKILL.md; docs_drift and cli_examples passed in exact-commit QA on 080981e and 74601b0. README.md and SKILL.md say trailing spaces or periods are rejected only under Windows-portable checks and kept and reported on POSIX. A genuine dash-prefixed example (-notes.txt after --) is kept. The generator preserves LF or CRLF marker endings, stages both files before replacing either, replaces each atomically, and reports '<file>: replace failed' and 'Already replaced: <file>' on a partial update. Criteria 1 and 3 (inventory and audit of the rendered text) rely on the audit done on 2026-12-05; the drift checks prove the docs match the parser, not that the prose is complete.
