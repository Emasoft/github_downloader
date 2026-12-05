---
name: exporting-github-files
description: Use when exporting selected files or folders from a Git repository with github_download.py, including ZIP output, branches, tags, or GitHub credential setup.
---

# Exporting GitHub files

From the repository checkout, prefix the examples below with
`uv run --locked python` followed by a space.

## CLI help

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
