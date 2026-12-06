# Changelog

## v1.0.1
- pin installation to verified v1.0.0 bytes
- record release gate verification lessons
- correct four task cards after review (TRDD-XYU4I9JU, TRDD-VSNPQNK8, TRDD-K9UFC2SM, TRDD-8IIROU4I)
- cover LFS staging cleanup when publication fails (TRDD-0TGU9F6R)
- close four verified task cards; record progress on three (TRDD-0TGU9F6R, TRDD-NJA0YV2T, TRDD-6SFS1E4H, TRDD-Y5A8LZZR, TRDD-0H11IBSQ, TRDD-9X0ZQCYT, TRDD-8XYBXJAC)

## v1.0.0
- complete and restructure the --help page
- document argv quoting rules and every option spelling
- reject unportable names before the export writes anything
- reject invisible and Windows-lossy names, check the destination
- state the portability checks in help and in the guide
- survive interruption, report non-portable names, add --no-checks
- describe interruption handling and --no-checks
- atomic writes, preserved modes and timestamps, per-entry progress
- per-repository commit time and a publish-cleanup regression
- report only the timestamps actually applied (TRDD-DG5G9C06)
- close DG5G9C06 and Y5QTAHMI with acceptance checklists
- record missing CI test coverage (TRDD-VXL0BANL)
- run offline regression suites (TRDD-VXL0BANL)
- record misleading CLI example (TRDD-SQAR99Y3)
- add downloader skill and fix dash example (TRDD-SQAR99Y3)
- record committed pathlib gate failure (TRDD-0H11IBSQ)
- satisfy pathlib policy for atomic exports (TRDD-0H11IBSQ)
- record LFS cleanup and CLI documentation defects
- track git-cliff release verification (TRDD-XYU4I9JU)
- record release checks (TRDD-8XYBXJAC, TRDD-NJA0YV2T)
- track ZIP destination cleanup (TRDD-6SFS1E4H)
- record ZIP review authorization (TRDD-6SFS1E4H)
- synchronize CLI docs and preserve failed ZIP exports
- record initial release host (TRDD-XYU4I9JU)
- queue release speed work (TRDD-AOLSX81C)
- verify releases from pinned git-cliff inputs (TRDD-XYU4I9JU)
- distinguish help declarations from prose (TRDD-VSNPQNK8)
- use pathlib for ZIP identity check (TRDD-K9UFC2SM)
- record four Greptile export defects
- clean only the owned workspace (TRDD-TTP30PHO, TRDD-2VK7H7J3)
- preserve long names and reject staged file aliases (TRDD-1924MF4O, TRDD-BRBKBY7T)
- track ZIP cleanup regressions (TRDD-05PL379O, TRDD-YT8JLFW8)
- track ZIP staging basename limit (TRDD-669GA1CD)
- bound ZIP staging basename (TRDD-669GA1CD)
- preserve requested ZIP recovery location (TRDD-05PL379O)
- track numeric ZIP name collision handling (TRDD-9X0ZQCYT)
- checkpoint ZIP naming decisions (TRDD-9X0ZQCYT)
- track ZIP staging identity regression
- track Windows cleanup and Linux ZIP fallback defects
- track ZIP verification baseline (TRDD-0QCVULXZ)
- track Windows ZIP cleanup confinement (TRDD-LYN4YPLS, TRDD-KGCMTT4O)
- track ZIP mode and help regressions (TRDD-0IADJMQC, TRDD-N5YKAJ90)
- track Windows ZIP handle ownership (TRDD-DOSJ8O8Z, TRDD-ZZZBWJE8)
- publish verified ZIPs without overwriting existing names (TRDD-9X0ZQCYT, TRDD-LYN4YPLS, TRDD-KGCMTT4O, TRDD-EANKJ2IP, TRDD-304JNBFQ)
- check ZIP compatibility at the filesystem boundary (TRDD-X8RGFDYP, TRDD-7SE0UQJH)
- publish ZIPs on Windows and detach read-only exports on Linux (TRDD-ZRUUEI3I, TRDD-D1LGFOYT)
- report a retained export root mode change (TRDD-KCWTBOU4)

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
