---
trdd-id: Y5QTAHMI
title: Unverified export paths in the portability test suite
column: complete
status: archived
created: 2026-12-05T00:00:36+0100
updated: 2026-12-05T00:02:01+0100
current-owner: user
created-by: user
task-type: bugfix
min-approval-requirement: none
assignee: user
mandate: true
mandated-by: none
approved: true
approval-judge: user
approval-datetime: 2026-12-05T00:00:36+0100
---

# Unverified export paths in the portability test suite

Three behaviours in the export were added without a test that can fail. Each is currently asserted only by reading the code.

1. The per-file mode ANNOTATION is untested. write_export appends notes.append(f"mode {permissions:04o}") so the user-visible line reads [mode 0644] or [mode 0755]. The existing test test_the_mode_is_set_before_the_bytes_are_published checks the on-disk file mode, which is a different subject; nothing asserts the annotation text. A regression that dropped the note would pass every test.

2. test_the_mode_is_set_before_the_bytes_are_published claims an ordering in its name (mode set before bytes published) that it does not observe: it only checks the final mode after the call returns. test_the_mode_is_applied_before_the_rename does observe ordering by mocking os.replace. The first name overstates what it checks.

3. The ERROR reporting path in write_export is exercised by test_a_failing_file_names_its_path_and_the_error, but only for OSError raised by repository.read. The DownloadError branch (the filter/annex rejections) has no test, so a regression narrowing the except tuple would surface only in production.

Acceptance criteria:
- a test asserts the printed line contains the mode annotation for both Git modes
- the ordering test either observes the order or does not claim it
- a test raises DownloadError from the per-file body and asserts the ERROR line still prints

## Approval log

- 2026-12-05T00:00:36+0100 — MANDATE issued by user (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.
- 2026-12-05T00:02:01+0100 — COMPLETE by user. closed by 8d1493a.

## Acceptance criteria

- [x] the mode annotation is asserted for both Git modes
- [x] the summary is asserted both when stamped and when resolution fails
