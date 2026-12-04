# Contributing

Keep changes focused. Explain why the change is needed, and update the [usage guide](README_github_download.md) if the command-line behavior changes. Use [Conventional Commits](https://www.conventionalcommits.org/), for example `fix: preserve the exported folder when ZIP creation fails`.

## Development checks

From the project directory, run `uv sync --locked`. Use Ruff to check files you change, for example `uv run --locked ruff check github_download.py`.

Run the relevant test file individually, for example `uv run --locked python test_platform_compatibility.py`. The portable suites, which CI runs on Windows, macOS and Linux, are:

- `test_platform_compatibility.py`
- `test_setup_archive_parts.py`
- `tests/test_secret_gate.py`

The integration suites use POSIX symlinks and POSIX filenames, so run them on Linux or another compatible POSIX system:

- `test_github_download.py`
- `resolver_checks/test_resolved_download.py`
- `lfs_checks/test_lfs_candidate.py`

Use temporary local repositories and synthetic credentials for test fixtures. The tests do not require a GitHub account; some need Git, Git LFS, or a POSIX-compatible filesystem. Run the full suite before pushing, as described in the usage guide.

Never commit credentials, tokens, private URLs, or local secret files such as `.env`. Keep local secrets ignored and remove sensitive information from examples, logs, and reports before sharing them.

## Commit gates and hooks

The repository has four commit gates:

- `uv run --locked python scripts/secret_gate.py check` - the secrets gate
- `uv run --locked python scripts/pathlib_gate.py check` - the pathlib usage gate
- `ubs --staged --fail-on-warning` - the Ultimate Bug Scanner on the staged change
- `uv run --locked python scripts/version_gate.py` - the version and changelog gate

None of these gates is installed by a repository-local hook. The repository ships no `.githooks/` directory and no installer script. What git actually runs on a machine is the path configured in that machine's `core.hooksPath` (check it with `git config --get core.hooksPath`); when it is set, that path may point at unrelated tooling, and a fresh clone with no `core.hooksPath` runs only `.git/hooks` samples, none of which are active.

Until a repository-local installer exists, run the gates by hand before committing. CI runs the pathlib gate at HEAD, Ruff, and the offline unit tests; the secret scan, UBS and version gate are not run in CI.
