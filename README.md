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

From the checkout, export its own scripts folder (no remote repository needed):

<!-- BEGIN GENERATED QUICK START -->
```bash
uv run --locked python github_download.py . scripts
```
<!-- END GENERATED QUICK START -->

This creates `github-download/` and `github-download.zip` in the current
folder. Use a fresh `--output` if either name already exists.

For the other examples in [Usage](#usage), use the same `uv run --locked python`
prefix. If you [installed the standalone command](#install-as-a-command),
replace `github_download.py` with `github_download` on macOS and Linux, or use
the PowerShell invocation shown in the install section.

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

## Usage

<!-- BEGIN GENERATED CLI HELP -->
```text
usage: github_download.py [options] URL PATH [PATH ...]
       github_download.py --setup-git

Copy the files and folders you name out of a Git repository into an
ordinary directory and a ZIP by default. Symlinks become real files
or folders, submodules are fetched at their recorded commits, and
Git LFS pointers become their contents.

The result is a content snapshot, not a clone: it has no .git
directory, no history, no branches and no remote.

options:
  -h, --help        show this help message and exit
  --version         show program's version number and exit

download arguments:
  Export content from a repository.

  URL               Git repository source, e.g. an HTTPS or SSH URL or a local path
  PATH              Literal repository-relative files/folders; '.' selects the repository root
  -o, --output DIR  New folder (default: github-download). Missing parents are created. The ZIP
                    starts at DIR.zip and adds a numeric suffix on collisions.
  -b, --branch REF  Branch or tag to read; the repository default branch when omitted. A tag
                    exports the content recorded at that tag, not the current tip of the branch it
                    may point to
  --use-gh          Use gh as the HTTPS credential helper for github.com in this download.
                    Requires gh on PATH and an https://github.com URL with no embedded credentials
                    and either no port or port 443

archive options:
  Choose what is left on disk.

  --no-zip          Keep the folder without creating a ZIP
  --zip-only        Keep only the ZIP after verified publication and staging cleanup. On Windows,
                    keeps both the ZIP and folder and exits 1; use default mode to keep both.
                    Overrides --no-zip in either order
  --no-checks       Skip export-plan filename checks and the destination-name limit. Explicitly
                    selected paths still undergo filename validation. A destination that cannot
                    hold the exported names may fail during writing

GitHub setup:
  Configure Git credentials once; not a download.

  --setup-git       Run GitHub login and Git credential setup; must be used alone

examples:
  POSIX shell commands; replace OWNER/REPOSITORY with your repository.

  One folder, keeping the folder and its ZIP:
    github_download.py https://github.com/OWNER/REPOSITORY.git scripts

  One folder, with a custom output name:
    github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package --output my-package

  The whole repository at a tag, with a named output:
    github_download.py https://github.com/OWNER/REPOSITORY.git . --branch v1.0.0 --output release-1.0

  Several paths at once, keeping only the ZIP:
    github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package shared/examples README.md --zip-only

  Several paths at once, with a named bundle:
    github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package shared/examples README.md --output project-bundle

  A private repository through the gh credential helper:
    github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package --use-gh

  A selected path containing a space:
    github_download.py https://github.com/OWNER/REPOSITORY.git 'docs/Release notes.md'

  A selected path that starts with a dash:
    github_download.py --output out --no-zip -- https://github.com/OWNER/REPOSITORY.git -notes.txt

  One-time GitHub credential setup:
    github_download.py --setup-git

paths and option values:
  Paths are relative to the repository root; '.' selects the whole root.
  Both slash and backslash separate path components. The downloader
  does not expand globs or strip quotes that survive shell parsing.
  Quote spaces and shell characters according to your shell's rules.

  Options that take values accept attached or separate values:
  --output=DIR, --output DIR, -o DIR and -oDIR are equivalent. To
  avoid ambiguity with an option, attach dash-prefixed values (e.g.
  --output=-out). For a dash-prefixed path, put all options first,
  then --, then the URL and paths. Long options are never abbreviated;
  repeating a single-value option keeps only the last value.

destination:
  The destination folder must not exist. Missing parents are created.
  ZIP publication tries DIR.zip, DIR-1.zip, DIR-2.zip, and so on,
  without overwriting existing entries. Only the outer ZIP basename
  is shortened as needed to fit the 255-byte limit; folder and member
  names are unchanged. The actual ZIP path is reported on success.
  POSIX uses a hard link or, if unsupported, an atomic no-replace rename.
  Windows uses a handle-based no-replace rename; --zip-only keeps both
  the ZIP and folder and exits 1. Use default mode to keep both.
  If ZIP creation, publication or staging cleanup fails, use the
  retained folder or retry with a fresh --output.
  --no-zip alone skips ZIP publication; --zip-only takes precedence.

portable filenames:
  With checks enabled, the export rejects components over 255 bytes,
  invisible formatting characters, disallowed control characters and
  case-folding or Unicode-normalization filename collisions. On Windows,
  a trailing space or period is also rejected; a successful POSIX export
  preserves and reports names with those endings. Line endings are kept
  as stored in Git, including CRLF and mixed endings.

requirements:
  Git on PATH and access to the repository (network access for remote
  repositories). gh is required for --use-gh and --setup-git. git-lfs
  is required only when the selected content uses Git LFS.

  Each download first checks GitHub CLI login and Git's credential-helper
  configuration. A missing or unverifiable setup prints an advisory
  reminder to run --setup-git and then continues anyway.

exit codes:
  0    success.
  1    failure: Git error, unresolvable content, unsupported filename,
       missing git-lfs, occupied destination folder, or a ZIP error.
       The diagnostic is on stderr.
  2    invalid command line.
  130  interrupted with Ctrl-C.
```
<!-- END GENERATED CLI HELP -->

## Documentation

- [Full usage guide](README_github_download.md) — platform notes, authentication
  examples, how symlinks, submodules and LFS are resolved, and the limits.
- [Contributing](CONTRIBUTING.md) — development checks and the commit gates.
- [Issues](https://github.com/Emasoft/github_downloader/issues) — bug reports and
  feature requests.
- [MIT License](LICENSE).
