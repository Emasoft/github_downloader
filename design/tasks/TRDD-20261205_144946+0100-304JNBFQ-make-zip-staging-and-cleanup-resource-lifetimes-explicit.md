---
trdd-id: 304JNBFQ
title: Make ZIP staging and cleanup resource lifetimes explicit
column: backburner
status: tasked
created: 2026-12-05T14:49:46+0100
updated: 2026-12-05T14:49:46+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T14:49:46+0100
---

# Make ZIP staging and cleanup resource lifetimes explicit

## Findings

- UBS 5.5.26 warning, former github_download.py:2029: `open_private` returns the `os.open` descriptor to the POSIX staging stream opener.
- UBS 5.5.26 critical, former github_download.py:2081: exclusive `with open(temporary_path, "x+b", opener=open_private)` for POSIX ZIP staging.
- UBS 5.5.26 warning, former github_download.py:2223: cleanup opener returns the `os.open` descriptor to the stream constructor.
- UBS 5.5.26 critical, former github_download.py:2225: `_open_zip_cleanup_file` returns a bare stream, whose callers enter it with `with`.
- UBS 5.5.26 warning, former github_download.py:2231: `_zip_cleanup_directory` opens the directory descriptor and closes it in `finally`.

These are scanner findings, not evidence of an actual resource leak. Keep the staging basename, exclusive creation, mode 0600, bound file identity checks, fsync, and verification snapshots; keep descriptor-relative cleanup and no-follow/nonblocking flags. Do not suppress scanner rules or change Windows ZIP logic or CLI help.

## Approval log

- 2026-12-05T14:49:46+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
