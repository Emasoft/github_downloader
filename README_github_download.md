# Complete Git folder downloader

`github_download.py` exports selected paths from a Git repository as complete,
ordinary files and folders. It resolves symlinks, downloads nested submodules
at their recorded commits, hydrates Git LFS pointers, and creates a ZIP by
default. The script is standalone and uses only Python's standard library.

## Requirements

- Python 3.9 or later. This copy was run with Python 3.12.16 and 3.13.5.
- A modern Git installation supporting partial and shallow clones. This copy
  was run with Git 2.56.1.
- GitHub CLI (`gh`) for `--setup-git` or `--use-gh`. Tested with gh 2.46.0.
- Git LFS (`git-lfs`) if a selected file or a referenced target uses LFS.
  Tested with Git LFS 3.6.1. Direct LFS downloads do not require a separate
  `git lfs install` invocation.

## Platform compatibility

The standalone script targets modern Windows, macOS, and Linux. It was tested
natively on Linux with Python 3.12.16 and 3.13.5. Native Windows and macOS
execution remains unverified; platform-specific behavior has been reviewed
and exercised through focused regression tests where possible.

On Windows, run the script from PowerShell or Command Prompt with the Python
launcher, for example:

```powershell
py -3 github_download.py --setup-git
py -3 github_download.py https://github.com/OWNER/REPOSITORY.git skills/my-skill --output skill-download
```

If your Python installation exposes only `python`, use that command instead.
On macOS and Linux, the `python3` examples below apply. The setup reminder uses
the currently running Python interpreter rather than assuming a `python3`
command exists.

Git, gh when requested, and Git LFS when needed must be installed and visible
on PATH. Windows symlink creation privileges are not required: the exporter
creates ordinary files and directories from the referenced Git objects.

Windows filename checks use the modern reserved-name API when available,
with a fallback for older Python. They do not use the pathlib API removed
in Python 3.15. Windows directory publication and writable ZIP flushing are
handled explicitly. Git executable modes are written directly into ZIP
metadata, including when the host filesystem cannot represent Unix modes.

Filesystem restrictions still apply. Windows cannot represent every filename
allowed on Linux. On case-insensitive Windows or macOS volumes, names such as
`README` and `readme` may collide. Unsupported names and collisions fail rather
than silently dropping content. Very long paths depend on operating-system,
filesystem, and Git configuration. Creating a ZIP does not bypass those
restrictions, because the export is assembled as a folder first.

## GitHub setup

Run once:

```bash
python3 github_download.py --setup-git
```

This executes, in order, with interactive terminal input enabled:

```bash
gh auth login --hostname github.com --git-protocol https
gh auth setup-git --hostname github.com
```

`--setup-git` accepts no other options or positional arguments. If login fails,
the credential-setup command is not run. Normal downloads never automatically
start interactive account setup.

Before a normal command, the script checks GitHub CLI authentication and Git's
GitHub credential-helper configuration. If either is missing or cannot be
verified, it prints a reminder to run `--setup-git` and continues the requested
download. The check is advisory: missing gh, timeouts, an unavailable API, or
an equivalent custom authentication helper do not themselves block the
download. This checks current state, not the historical execution of commands.

## Download a skill folder

```bash
python3 github_download.py \
  https://github.com/OWNER/REPOSITORY.git \
  skills/my-skill \
  --output my-skill-download
```

The output preserves repository-relative paths:

- Folder: `my-skill-download/skills/my-skill/`
- Archive: `my-skill-download.zip`
- Archive root directory: `my-skill-download/`

The archive and directory contain actual referenced content. They do not
contain Git working-copy administration directories. `.gitignore`,
`.gitattributes`, `.gitmodules`, and other tracked dotfiles remain ordinary
source files and are included when they lie inside the selected content.

## ZIP choices

| Options | Result |
| --- | --- |
| No ZIP option | Keep the downloaded folder and create its sibling ZIP. |
| `--no-zip` | Keep only the downloaded folder; create no ZIP. |
| `--zip-only` | Create and verify the ZIP, then remove the downloaded folder. |
| `--no-zip --zip-only` | Same as `--zip-only`. |
| `--zip-only --no-zip` | Same as `--zip-only`. |

The ZIP is named by appending `.zip` to the destination directory name. Existing
destination directories, files, symlinks, or ZIP files are never deliberately
overwritten. An existing ZIP is irrelevant when `--no-zip` is used without
`--zip-only`.

ZIP verification checks its entire member list and every member's CRC. The
folder is removed only after verification and successful archive publication.
If ZIP creation or verification fails, the completed folder remains available.
The archive stores Git executable permission bits on every host and includes hidden files and
directories. Whether an extraction utility restores those permission bits is
up to that utility.

`--zip-only` reduces the final retained files. Creating a ZIP still needs
temporary disk space for the exported folder and the ZIP at the same time.
Git caches are removed before ZIP creation.

## Additional examples

Download one folder and keep only its ZIP:

```bash
python3 github_download.py https://github.com/OWNER/REPOSITORY.git \
  skills/my-skill --output my-skill-download --zip-only
```

Keep the folder without a ZIP:

```bash
python3 github_download.py https://github.com/OWNER/REPOSITORY.git \
  skills/my-skill --output my-skill-download --no-zip
```

Select several paths and a specific branch or tag:

```bash
python3 github_download.py https://github.com/OWNER/REPOSITORY.git \
  skills/my-skill shared/examples README.md \
  --branch release-1.0 --output release-download
```

Select gh's credential helper only for this run:

```bash
python3 github_download.py https://github.com/OWNER/REPOSITORY.git \
  skills/my-skill --output my-skill-download --use-gh
```

After `--setup-git`, normal Git commands already use the configured helper;
`--use-gh` remains useful as an explicit per-command selection. It supports
HTTPS URLs on github.com. Git's normal configuration handles SSH or other
hosts when this option is omitted. Authentication also applies to later Git
fetches and LFS requests; other hosts or SSH submodule URLs may require their
own normal credentials.

Use `.` as the selected path to export the repository root. Use `--` before
the URL and paths if a literal requested filename starts with a dash:

```bash
python3 github_download.py --output selected-files --no-zip -- \
  https://github.com/OWNER/REPOSITORY.git --setup-git
```

In that last example, `--setup-git` after `--` is an ordinary repository
filename, not the setup command.

## How references are handled

### Symlinks

File links become real files. Directory links become real directories with
their full resolved contents. The exporter follows link chains and directory
links within requested paths, and it can fetch targets outside the selected
folder but inside the same repository/submodule hierarchy.

Relative links are resolved component by component. A `..` following a linked
directory is interpreted relative to the resolved directory, matching normal
filesystem semantics. Links can cross from a submodule into the superproject
or from the superproject into a submodule.

No operating-system symlink creation is required. Git's `core.symlinks=false`
setting therefore cannot leave link-target text files in the result.

### Submodules

Gitlink entries are replaced by the content of their exact recorded commits.
Nested submodules and relative `.gitmodules` URLs are supported. Git resolves
relative URLs using the pinned parent revision's index and remote URL.

Only referenced submodules are downloaded. Submodule `update=none` does not
skip requested content. A shallow clone of a submodule's current default
branch is followed by a fetch of its recorded commit; the latest branch tip
is never substituted for an unavailable pin.

### Git LFS

Recognized LFS pointers are replaced with their actual data through `git lfs
smudge`. Relevant `.gitattributes` and `.lfsconfig` files are read from the
recorded revision even when they are outside the selected folder.

LFS skip flags and include/exclude settings cannot silently leave pointers in
the export. Ordinary payloads are checked against the pointer's SHA-256 and
size. Configured LFS extensions are handled by Git LFS and the restored bytes
are checked against the extension's original-content hash. A missing required
extension causes failure.

### Other tracked files

Tracked dotfiles, binary files, executable files, and literal names containing
spaces or Git pattern characters are included. Tracked files remain included
even when `.gitignore` or `export-ignore` would affect a different operation.
The source is read from Git objects, so sparse-checkout settings and platform
symlink limitations do not remove content.

## When a complete export is impossible

The command fails instead of producing a success ZIP for unresolved references:

- Broken, absolute, or out-of-repository symlinks.
- Cyclic links or directory links that would produce an infinite copy.
- Unavailable/private submodule repositories, inaccessible recorded commits,
  or gitlinks with no corresponding `.gitmodules` URL.
- Missing LFS payloads or required LFS extension programs.
- Git-annex symlinks or recognized pointer files. Their payloads require
  git-annex and its storage backend; this downloader does not hydrate them.
- Unsupported custom Git smudge filters, such as a filter requiring a key or
  an application-specific decoder.
- Filenames that the destination filesystem cannot represent, including
  collisions on case-insensitive filesystems. Windows device names, drive
  prefixes, alternate data streams, and invalid path characters are rejected.

Git never receives files that were never committed, ignored local build
outputs, local-only data, or empty directories that have no recorded tree
entry. No downloader can reconstruct those from the repository alone.
URLs in README files and dependency manifests are ordinary text; they are
not treated as submodule declarations or instructions to run project code.

For supported content, the export is assembled in a temporary directory and
published only after resolution and hydration succeed. Errors during that
phase leave neither a completed destination nor a ZIP. A later packaging
failure preserves the completed destination. Interrupted operations return
exit code 130; ordinary errors return 1; argument errors return 2.

## Validation

The included tests use temporary local repositories and synthetic credentials.
They do not require a real GitHub account or change real authentication
configuration. The live browser login flow and GitHub's network service were
not exercised. Tests were executed on Linux; Windows-specific validation was
tested with explicit inputs, but no native Windows run was available.

Run the five suites with:

```bash
python3 run_tests.py
```

The runner writes `TEST_RESULTS.txt`. The supplied test fixtures exercise
POSIX symlinks and filenames, so run the complete integration suite on Linux
or another compatible POSIX system with Git, gh, and Git LFS installed.

Coverage includes a 36-file reference-heavy export, older nested submodule
pins, symlink traversal semantics, LFS and extension hydration, custom LFS
endpoints, binary/dotfile/permission handling, setup reminders and exclusivity,
ZIP option precedence, archive verification failures, existing output
protection, and explicit failures for unavailable content.

## Reference documentation

- Git submodules: https://git-scm.com/docs/git-submodule
- Git object inspection: https://git-scm.com/docs/git-cat-file
- GitHub CLI setup: https://cli.github.com/manual/gh_auth_setup-git
- GitHub CLI authentication checks: https://cli.github.com/manual/gh_auth_status
- Git LFS configuration: https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-config.adoc
- Git LFS pointer format: https://github.com/git-lfs/git-lfs/blob/main/docs/spec.md
- Git LFS extensions: https://github.com/git-lfs/git-lfs/blob/main/docs/extensions.md
- git-annex pointer format: https://git-annex.branchable.com/internals/pointer_file/
- Python ZIP handling: https://docs.python.org/3/library/zipfile.html
