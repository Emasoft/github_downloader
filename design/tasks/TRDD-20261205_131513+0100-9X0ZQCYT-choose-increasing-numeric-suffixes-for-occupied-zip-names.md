---
trdd-id: 9X0ZQCYT
title: Choose increasing numeric suffixes for occupied ZIP names
column: todo
status: tasked
created: 2026-12-05T13:15:13+0100
updated: 2026-12-06T13:06:39+0100
current-owner: main-agent@github_downloader
created-by: main-agent@github_downloader
task-type: feature
min-approval-requirement: none
assignee: main-agent@github_downloader
mandate: true
mandated-by: none
approved: true
approval-judge: main-agent@github_downloader
approval-datetime: 2026-12-05T13:15:13+0100
---

# Choose increasing numeric suffixes for occupied ZIP names

User directive: if the zip file already exists, just add a numeric increasing suffix to the name. Try DIR.zip, DIR-1.zip, DIR-2.zip in order. Never overwrite an occupied ZIP path. Keep requested folder recovery unchanged. Cover publication-time conflicts, name limits, and CLI documentation.

## Approval log

- 2026-12-05T13:15:13+0100 — MANDATE issued by main-agent@github_downloader (min-approval-requirement: none). Pre-approved: issuer authority >= required approver. No approval request was sent.

## User decisions

Accept safe failure
if it can making a damn zip file it should just print the reason and exits with error. but truncating the zip file name is not an issue. the thing that should not be truncated are the names of the folders and of the files inside the zip (unless they are trimmed due to the file system limitations).
Safe failure applies only when neither hard links nor atomic no-replace rename works on the destination filesystem.

## Evidence

2026-12-06 progress, card stays open: 66038a1 implements DIR.zip, DIR-1.zip, DIR-2.zip publication without overwrite; README.md:248 and README_github_download.md:247 document it. Not yet verified by reading tests: unchanged requested-folder recovery, publication-time conflict and name-limit coverage, and nonzero exit on safe failure.
