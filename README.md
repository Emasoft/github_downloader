# GitHub Downloader

Export selected files and folders from a Git repository without keeping a Git checkout. The downloader materializes supported symlinks as ordinary files or directories, fetches referenced submodules at their recorded commits, and replaces Git LFS pointers with their contents. It fails if it cannot resolve required content; see [when a complete export is impossible](README_github_download.md#when-a-complete-export-is-impossible). By default, it keeps both the exported folder and a ZIP.

## Quick start

From this project directory, with [uv](https://docs.astral.sh/uv/) installed:

```bash
uv sync --locked
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git skills/my-skill --output my-skill-download
```

Replace `OWNER/REPOSITORY` and `skills/my-skill` with your repository and path. This example creates `my-skill-download/skills/my-skill/` and `my-skill-download.zip`.

## Requirements

- **Python 3.13** for the locked uv environment, and **Git** on `PATH` with partial and shallow clone support.
- **Git LFS** on `PATH` only if a selected file or referenced target uses LFS.
- **GitHub CLI (`gh`)** for `--setup-git`, `--use-gh`, or a Git credential helper already configured to call `gh`. Otherwise, normal Git credentials are used; a GitHub setup reminder is advisory.

To configure GitHub CLI credentials for Git, run `uv run --locked python github_download.py --setup-git` by itself. To select the `gh` helper only for one download over HTTPS from `github.com`, add `--use-gh` to that download command.

## Usage

Pass a clone URL followed by one or more literal, repository-relative paths. Use `.` for the repository root. Quote paths containing spaces or shell pattern characters, for example `"docs/Release notes.md"` or `"examples/[draft].txt"`. If a path starts with `-`, put all options first, then `--`, then the URL and paths. Use `--branch` to select a branch or tag.

- By default, the destination folder is `github-download` (override with `--output`) and the sibling archive is `<destination>.zip`.
- `--no-zip` keeps only the folder.
- `--zip-only` keeps only the ZIP, removing the folder after the archive is verified and published. It takes precedence over `--no-zip` in either order.

See the [full usage guide](README_github_download.md) for platform notes, authentication examples, and limits. See [Contributing](CONTRIBUTING.md) for development checks. Released under the [MIT License](LICENSE).
