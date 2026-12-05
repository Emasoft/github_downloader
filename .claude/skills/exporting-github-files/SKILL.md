---
name: exporting-github-files
description: Use when exporting selected files or folders from a Git repository with github_download.py, including ZIP output, branches, tags, or GitHub credential setup.
---

# Exporting GitHub files

Run this command from the repository checkout to use the checkout’s script with locked dependencies:

```text
uv run --locked python github_download.py REPO src/my-package
```

## Quick usage notes

- `--zip-only` wins over `--no-zip` in either order: only the ZIP survives.
- A path that starts with a dash must follow `--`, which ends option parsing. The URL may
  come before or after `--`, but the selected paths come last. Put every option and its value
  before `--`, so only the URL and the selected paths remain after it:
  `uv run --locked python github_download.py --output out -- REPO -notes.txt`.
- The help block below is the verbatim output from the checkout’s script, captured as a snapshot
  with `COLUMNS=100`. Help text can drift between versions: for live guidance run
  `uv run --locked python github_download.py --help` and trust its output over this block.

## Verbatim help output (COLUMNS=100)

```text
usage: github_download.py [options] URL PATH [PATH ...]
       github_download.py --setup-git

Copy the files and folders you name out of a Git repository into an
ordinary directory, plus a ZIP of the same content unless you turn it
off. Symlinks become real files, submodules are fetched at their
recorded commits, and Git LFS pointers become their contents.

The result is a content snapshot, not a clone: it has no .git
directory, no history, no branches and no remote.

options:
  -h, --help        show this help message and exit
  --version         show program's version number and exit

download arguments:
  Export content from a repository.

  URL               Clone URL of the repository: HTTPS or SSH
  PATH              Literal repository-relative files/folders; '.' selects the repository root
  -o, --output DIR  Destination folder, which must not exist yet; its parent folders are created,
                    and the ZIP is DIR.zip (default: github-download)
  -b, --branch REF  Branch or tag to read; the repository default branch when omitted. A tag
                    exports the content recorded at that tag, not the current tip of the branch it
                    may point to
  --use-gh          Use gh as the HTTPS credential helper for github.com in this download; needed
                    only for private repositories when gh is your credential source. Requires gh
                    on PATH and an https://github.com URL without embedded credentials; any other
                    URL is rejected

archive options:
  Choose what is left on disk.

  --no-zip          Keep the folder without creating a ZIP
  --zip-only        Keep only the ZIP; the folder is removed only after the ZIP verifies.
                    Overrides --no-zip in either order
  --no-checks       Skip the portable-filename checks and the destination-name limit. Use only
                    when you know where the content is going: a name this rejects may write here
                    and still fail to copy to Windows, and a collision then fails mid-write
                    instead of up front

GitHub setup:
  Configure Git credentials once; not a download.

  --setup-git       Run GitHub login and Git credential setup; must be used alone

examples:
  REPO below stands for a clone URL such as
  https://github.com/OWNER/REPOSITORY.git

  One folder, keeping the folder and its ZIP:
    github_download.py REPO src/my-package

  The whole repository at a tag, with a named output:
    github_download.py REPO . --branch v1.0.0 --output release-1.0

  Several paths at once, keeping only the ZIP:
    github_download.py REPO src/my-package shared/examples README.md --zip-only

  A private repository through the gh credential helper:
    github_download.py REPO src/my-package --use-gh

  A selected path that starts with a dash:
    github_download.py --output out --no-zip -- REPO -notes.txt

  One-time GitHub credential setup:
    github_download.py --setup-git

paths and option values:
  Paths are literal and relative to the repository root; '.' selects the
  whole root. No quoting or escaping is interpreted here: the shell
  splits the command line first, so quote spaces and shell characters
  with your shell's own rules -- "docs/Release notes.md" in bash, zsh
  or PowerShell, 'docs/Release notes.md' in every shell. A quote that
  survives into a value is a literal character, not a delimiter.

  Every option takes its value attached or separate, so
  "--output=DIR", "--output DIR", "-o DIR" and "-oDIR" all mean
  the same thing. A value that starts with '-' must be attached; as a
  separate word it is read as another option and refused. A path
  that starts with '-' goes after '--', which ends option parsing for
  the rest of the line. Long options are never abbreviated, and
  repeating a single-value option keeps only the last value.

destination:
  An existing destination folder, file or symlink is never overwritten,
  and neither is an existing ZIP when one will be written. The download
  fails and names the occupied path, so pass a fresh --output or remove
  the previous result first. Missing parent folders of --output are
  created. With --no-zip no ZIP is written, so an existing DIR.zip is
  ignored. The name itself is checked against the 255-byte component
  limit as a folder and with its .zip suffix.

portable filenames:
  The export is refused, before anything is written, for a name that
  no portable copy could hold: a component over 255 bytes, a control
  character, a trailing space or period, an invisible formatting
  character, or two names that collide when case-folded or Unicode-
  normalized. Line endings are never rewritten: each file keeps the
  terminators stored in Git, CRLF and mixed included.

requirements:
  Git on PATH, and network access to the repository. gh is needed only
  for --use-gh and --setup-git. git-lfs is needed only when the selected
  content uses LFS; without it that download fails.

  Each download first checks GitHub CLI login and Git's credential-helper
  configuration. A missing or unverifiable setup prints an advisory
  reminder to run --setup-git and then continues anyway.

exit codes:
  0    success.
  1    failure: Git error, unresolvable content, unsupported filename,
       missing git-lfs, occupied destination, or a ZIP that failed
       verification. The diagnostic is on stderr.
  2    invalid command line.
  130  interrupted with Ctrl-C.
```
