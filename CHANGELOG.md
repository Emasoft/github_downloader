# Changelog

## v0.2.1 — 2026-12-04

### Fixes

- `uv.lock` records `0.2.0`; `uv lock --check` in CI failed on v0.2.0 because
  `pyproject.toml` had been bumped without regenerating the lock. All three CI
  jobs stopped at that step.

### Documentation

- New `Install as a command` section in both READMEs: download the script from
  a release tag, make it executable and put it on `PATH`, with the SHA-256, a
  PowerShell variant, and upgrade and uninstall lines.

## v0.2.0 — 2026-12-04

First release. `0.1.0` existed only as an unreleased baseline commit.

### Features

- `--help` now states what the tool produces, that it is not a clone, the
  destination-occupancy rule, exit codes 0/1/2/130, a usage example and the
  path/`--` rules, with options grouped into download, archive and GitHub
  setup sections and the `-o` and `-b` defaults written into their help text.
- `--version` reports the program version.

### Fixes

- The usage line names the file actually running instead of a pinned name.
- The ZIP packaging fixture is byte-identical on Windows.

### Documentation

- README rewritten for a public visitor, naming the PyPI packages whose
  near-identical names are *not* this project.
- Option list added to `README_github_download.md`, kept in step with `--help`.

### Chores

- uv-managed repository baseline pinned to CPython 3.13, with a CI matrix on
  Linux, macOS and Windows, secret and pathlib gates, and the TRDD cards the
  open questions live in.
