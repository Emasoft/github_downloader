# Contributing

Keep changes focused. Explain why the change is needed, and update the [usage guide](README_github_download.md) if the command-line behavior changes. Use [Conventional Commits](https://www.conventionalcommits.org/), for example `fix: preserve the exported folder when ZIP creation fails`.

## Development checks

From the project directory, run `uv sync --locked`. Use Ruff to check files you change, for example `uv run --locked ruff check github_download.py`.

Run the relevant test file individually, for example `uv run --locked python test_platform_compatibility.py`. The offline test files are:

- `test_github_download.py`
- `test_setup_archive_parts.py`
- `test_platform_compatibility.py`
- `resolver_checks/test_resolved_download.py`
- `lfs_checks/test_lfs_candidate.py`

Use temporary local repositories and synthetic credentials for test fixtures. The tests do not require a GitHub account; some need Git, Git LFS, or a POSIX-compatible filesystem. Run the full suite before pushing, as described in the usage guide. Hook setup will be documented once hooks are implemented.

Never commit credentials, tokens, private URLs, or local secret files such as `.env`. Keep local secrets ignored and remove sensitive information from examples, logs, and reports before sharing them.
