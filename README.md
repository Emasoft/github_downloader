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

This project is **not published to PyPI**, and nothing installs a
`github-download` command (with the dash) on your PATH — that spelling belongs
to an unrelated tool. The section below shows how to put this project's own
`github_download` (with the underscore) on PATH if you would rather run it as a
command than from a checkout.

PyPI does serve near-identical names, and none of them is this project.
`pip install github-downloader` (and `github_downloader`; PyPI normalization
makes them one distribution) gets an unrelated package, upstream
`pippidis/github_downloader` version 0.1.0. `github-download` is a separate
unrelated tool, version 0.0.1. Do not install either expecting this tool.

Version here: `0.2.1`, with changes recorded in [CHANGELOG.md](CHANGELOG.md).

### Install as a command

The downloader is one standard-library Python file, so installing it is copying
that file somewhere on your PATH. No packages, and no `uv` for this route. You
still need **Git**; `gh` and `git-lfs` stay optional exactly as under
[Requirements](#requirements).

**macOS and Linux**

```bash
mkdir -p ~/.local/bin
curl -fsSL -o ~/.local/bin/github_download \
  https://raw.githubusercontent.com/Emasoft/github_downloader/v0.2.1/github_download.py
chmod +x ~/.local/bin/github_download
```

`~/.local/bin` is not on every PATH by default. Check it:

```bash
command -v github_download || echo "not on PATH yet"
```

If that prints `not on PATH yet`, add the directory in your shell's startup
file — `~/.zshrc` for zsh, `~/.bashrc` for bash — then reload it:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc   # or ~/.bashrc
. ~/.zshrc                                                # or: . ~/.bashrc
```

**Windows (PowerShell)**

```powershell
$Bin = "$HOME\.local\bin"
New-Item -ItemType Directory -Force $Bin | Out-Null
Invoke-WebRequest -UseBasicParsing -OutFile "$Bin\github_download.py" `
  -Uri https://raw.githubusercontent.com/Emasoft/github_downloader/v0.2.1/github_download.py
[Environment]::SetEnvironmentVariable(
  "Path", "$([Environment]::GetEnvironmentVariable('Path','User'));$Bin", "User")
```

Open a new terminal afterwards, then run `python github_download.py …`. Using
the interpreter explicitly works whatever your `PATHEXT` and file associations
are set to; if you prefer a bare command name, rename the file to drop `.py` and
place a small launcher of your own — this README does not assume Windows
resolves an extensionless file.

Both snippets download the `github_download.py` file that sits at the root of
the `v0.2.1` tag, not a built artifact or a release attachment.

**The URL is pinned to a release.** Change `v0.2.1` in the URL to a newer tag
to upgrade; the [releases page](https://github.com/Emasoft/github_downloader/releases)
lists them. Do not use `main`, which changes without notice.

**Check the download** (optional) — the published `v0.2.1` file has this
SHA-256:

```
2097545c92fcafb3adecdf744965a9ff6d4b330fbdc302bada6941a7c8c0fd9f
```

```bash
shasum -a 256 ~/.local/bin/github_download    # macOS, or: sha256sum on Linux
```

This is not a signature: it comes from the same repository as the file, so it
catches a truncated or transit-altered download, not a compromised upstream.
`curl -fsSL` already fails loudly on an HTTP error rather than writing an error
page into the file.

**Uninstall** — delete the file: `rm ~/.local/bin/github_download` on macOS or
Linux, `Remove-Item "$HOME\.local\bin\github_download.py"` in PowerShell.

The interpreter is whatever `python3` your system resolves — this route installs
no interpreter and no packages. I ran a full export (folder + ZIP + a resolved
symlink) under CPython 3.9, 3.10, 3.11, 3.12, 3.13 and 3.14, and each exited 0
with identical output. That is a manual check, not CI: only 3.13.18, the
interpreter `.python-version` pins and `requires-python` allows, is covered by
the test suite and the CI matrix, so treat 3.9–3.12 and 3.14 as working but
untested by the project.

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
  (`.python-version`). `uv` installs the interpreter on demand. Both are needed
  only for the checkout workflow — the
  [command-line install](#install-as-a-command) runs on the Python your system
  already has.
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
