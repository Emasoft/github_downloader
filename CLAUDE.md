# Contributor workflow

1. From the repository root, regenerate the CLI docs with `uv run --locked --offline python -B -m scripts.sync_cli_docs --write` when CLI behavior changes. Stage the source changes and generated outputs together.
2. Before committing, follow the repository’s documented staged secret, pathlib, and UBS gates.
3. Before pushing, run `uv run --locked --offline python -B -m scripts.sync_cli_docs --check` from the repository root and run all required test suites.
4. Before release bookkeeping, regenerate the CLI docs with `uv run --locked --offline python -B -m scripts.sync_cli_docs --write` and run `uv run --locked --offline python -B -m scripts.sync_cli_docs --check`. Include any generated changes in the candidate commit.
5. The initial maintainer host is macOS arm64 with Apple Command Line Tools Git. Download the official [git-cliff-2.14.2-aarch64-apple-darwin.tar.gz](https://github.com/orhun/git-cliff/releases/download/v2.14.2/git-cliff-2.14.2-aarch64-apple-darwin.tar.gz) from `orhun/git-cliff` v2.14.2, verify SHA-256 `a0be97e237d440d34c5e508ec21d070b2c85cbb8be48a46a56f9a4e8bd247f05`, and set `ARCHIVE` to its absolute path. From the release remote, confirm `TAG` is the latest applicable published version tag reachable from the candidate SHA and that your local tag matches it. Run `uv run --locked --offline python -B scripts/release_plan.py --git-cliff-archive "$ARCHIVE" preview --previous-tag TAG --candidate SHA` before release bookkeeping. Confirm the proposed tag is absent both locally and on the release remote. Commit the planned changelog and version updates as release bookkeeping.
6. For trusted local commits only, run `uv run --locked --offline python -B scripts/release_plan.py --git-cliff-archive "$ARCHIVE" verify --previous-tag TAG --candidate SHA --final SHA --bookkeeping SHA --trusted-local-artifact`, substituting the full content candidate, final merged, and release-only bookkeeping commit SHAs respectively. Require green CI for the exact final merged SHA; if it changes, retest and rerun verification for the new SHA. Do not tag or publish unless both checks pass. Before creating the proposed tag, confirm it is absent locally and on the release remote. Create the proposed tag explicitly at the verified final SHA, not at the current checkout. Before publishing, confirm the release remote’s tag resolves to the verified final SHA. Use the committed changelog section for that tag as the release notes.

## Release gate lessons

- Run `ubs --staged --fail-on-warning` from the main checkout. Record each gate’s exit status and confirm the staged tree did not change.
- After committing, verify that `HEAD` advanced and its tree matches the gated tree. A wrapper’s exit status alone is not proof.
- Test the exact committed SHA before pushing. Verify that both the remote branch and the PR head point to it afterward.
- With FastEdit, pass `--snippet-is-literal` for snippets starting with `@`, including Python decorators.
