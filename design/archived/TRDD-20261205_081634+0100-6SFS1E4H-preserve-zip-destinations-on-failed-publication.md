---
trdd-id: 6SFS1E4H
title: Preserve ZIP destinations on failed publication
column: complete
status: archived
created: 2026-12-05T08:16:34+0100
updated: 2026-12-06T11:55:38+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: bugfix
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T08:16:34+0100
implementation-commits: [ba965c4, 66038a1]
---

# Preserve ZIP destinations on failed publication

The ZIP fallback currently reserves the destination, attempts replacement, then unconditionally unlinks the destination on replacement failure. Do not remove a destination whose ownership cannot be established. Preserve successful publication, no-overwrite behavior, and folder retention on ZIP failure. Validate with focused failure-path checks using mocks and synthetic files.

## Approval log

- 2026-12-05T08:16:34+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-05 — User selected “Authorize review (Recommended)” in AskUserQuestion, authorizing one more ZIP review round. ZIP drafts remain unstaged until review passes. UBS and release QA still apply.
- 2026-12-06T11:55:38+0100 — COMPLETE by main-agent@github_downloader. Acceptance verified against main; evidence recorded.

## Acceptance criteria

- [x] Do not remove a destination whose ownership cannot be established.
- [x] Preserve successful publication, no-overwrite behavior, and folder retention on ZIP failure.
- [x] Validate with focused failure-path checks using mocks and synthetic files.

## Evidence

66038a1 removed reserve-then-replace: publication is a hard link or an exclusive no-replace rename, and an existing destination is never removed. Unowned destinations: test_zip_publication_identity_mismatch_does_not_retry_or_replace_target, test_link_conflict_retries_next_suffix_and_preserves_competing_archive. Successful publication: test_zip_fallback_publishes_verified_archive_and_keeps_export. No overwrite: test_existing_zip_is_preserved_and_new_archive_gets_suffix. Folder kept when publication fails: test_zip_primary_error_survives_staging_unlink_error (exit 1, no public ZIP, export folder still present). These tests use mocks and synthetic files.
