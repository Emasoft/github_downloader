# GitHub Downloader

[![CI](https://github.com/Emasoft/github_downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/Emasoft/github_downloader/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Export selected files and folders from a Git repository as an ordinary folder
of real files, with a ZIP of the same content by default. Symlinks become real
files or directories, referenced submodules are fetched at their recorded
commits, and Git LFS pointers are replaced with their contents. If required
content cannot be resolved, the downloader fails rather than shipping a partial
export — see [when a complete export is impossible](README_github_download.md#when-a-complete-export-is-impossible).

**It is not `git clone`.** There is no `.git` directory, no history, no
branches and no remote in the output. It is a content snapshot of the paths you
name, ready to read.

## Get it

```bash
git clone https://github.com/Emasoft/github_downloader.git
cd github_downloader
uv sync --locked
```

This project is **not published to PyPI** and installs no `github-download`
command on your PATH. You run the script from a checkout, as shown above.

PyPI does serve near-identical names, and none of them is this project.
`pip install github-downloader` (and `github_downloader`; PyPI normalization
makes them one distribution) gets an unrelated package, upstream
`pippidis/github_downloader` version 0.1.0. `github-download` is a separate
unrelated tool, version 0.0.1. Do not install either expecting this tool.

Version here: `0.2.0`, with changes recorded in [CHANGELOG.md](CHANGELOG.md).

## Quick start

With [uv](https://docs.astral.sh/uv/) installed, from the checkout:

```bash
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package --output my-package-download
```

Replace `OWNER/REPOSITORY` and `src/my-package` with your repository and path.
This creates `my-package-download/src/my-package/` and `my-package-download.zip`.
`uv sync --locked` and `uv run --locked` resolve and use the pinned Python
3.13.18 interpreter, so you do not need to install or activate it yourself.

## Requirements

- **[uv](https://docs.astral.sh/uv/)** and the pinned **Python 3.13.18**
  (`.python-version`). `uv` installs the interpreter on demand.
- **Git** on `PATH`, able to make partial and shallow clones. The project is
  tested with Git 2.56.1; older versions are not verified.
- **Git LFS** on `PATH` only when a selected file or referenced target uses
  LFS.
- **GitHub CLI (`gh`)** only for `--setup-git`, `--use-gh`, or a Git credential
  helper already configured to call `gh`. Otherwise normal Git credentials are
  used; the setup reminder is advisory.

To configure GitHub CLI credentials for Git, run
`uv run --locked python github_download.py --setup-git` by itself. To select the
`gh` helper only for one HTTPS download from `github.com`, add `--use-gh` to
that download command.

## Usage

Pass a clone URL followed by one or more literal, repository-relative paths.
Use `.` for the repository root. Quote paths containing spaces or shell pattern
characters, for example `"docs/Release notes.md"` or `"examples/[draft].txt"`.
If a path starts with `-`, put all options first, then `--`, then the URL and
paths. Use `--branch` to select a branch or tag.

| Option | Effect |
| --- | --- |
| `-o`, `--output DIR` | Destination folder. Default `github-download`. The ZIP is `<DIR>.zip`. |
| `-b`, `--branch REF` | Branch or tag to read; when omitted, the repository's default branch is used. |
| `--no-zip` | Keep the folder, create no ZIP. |
| `--zip-only` | Create and verify the ZIP, then remove the folder. Wins over `--no-zip` in either order. |
| `--use-gh` | Use `gh` as the credential helper for this download only. |
| `--setup-git` | Run GitHub login and Git credential setup. Must be used alone. |

An existing destination folder, file, symlink, or ZIP is never overwritten: the
download fails and names the occupied path. Choose a fresh `--output`, or
delete the previous result, before repeating a download.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Failure: Git error, unresolvable content, unsupported filename, occupied destination, or a ZIP that failed verification. The diagnostic is on stderr. |
| `130` | Interrupted with Ctrl-C. |

## Documentation

- [Full usage guide](README_github_download.md) — platform notes, authentication
  examples, how symlinks, submodules and LFS are resolved, and the limits.
- [Contributing](CONTRIBUTING.md) — development checks and the commit gates.
- [Issues](https://github.com/Emasoft/github_downloader/issues) — bug reports and
  feature requests.
- [MIT License](LICENSE).
