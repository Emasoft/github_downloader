# GitHub Downloader — full usage guide

`github_download.py` exports selected paths from a Git repository as complete,
ordinary files and folders. It resolves symlinks, downloads nested submodules
at their recorded commits, hydrates Git LFS pointers, and creates a ZIP by
default. The script is standalone and uses only Python's standard library.

## Contents

- [Requirements](#requirements)
- [Install as a command](#install-as-a-command)
- [Platform compatibility](#platform-compatibility)
- [GitHub setup](#github-setup)
- [Command-line options](#command-line-options)
- [Download a folder](#download-a-folder)
- [ZIP choices](#zip-choices)
- [Turning the checks off](#turning-the-checks-off)
- [Additional examples](#additional-examples)
- [Use cases](#use-cases)
- [How references are handled](#how-references-are-handled)
- [When a complete export is impossible](#when-a-complete-export-is-impossible)
- [Exit codes](#exit-codes)
- [Validation](#validation)
- [Reference documentation](#reference-documentation)

## Requirements

- Python 3.13.18, the version pinned in `.python-version`. Every command below
  runs through `uv run --locked`, which fetches that interpreter when needed.
  [Install as a command](#install-as-a-command) is the one route that does not
  use `uv`.
- A Git installation able to make partial and shallow clones. Tested with Git
  2.56.1; older versions are not verified by this project.
- GitHub CLI (`gh`) for `--setup-git` or `--use-gh`. Tested with gh 2.46.0.
- Git LFS (`git-lfs`) if a selected file or a referenced target uses LFS.
  Tested with Git LFS 3.6.1. Direct LFS downloads do not require a separate
  `git lfs install` invocation.

## Install as a command

The downloader is a single standard-library module, so "installing" it means
placing one file on your `PATH`. Nothing here needs `uv` or any package. Git
stays required, and `gh` / `git-lfs` stay optional as listed above.

**macOS and Linux**

```bash
mkdir -p ~/.local/bin
curl -fsSL -o ~/.local/bin/github_download \
  https://raw.githubusercontent.com/Emasoft/github_downloader/v0.2.1/github_download.py
chmod +x ~/.local/bin/github_download
```

`~/.local/bin` is a common convention but not a universal PATH entry. Verify,
and add it only if the command is not found:

```bash
command -v github_download || echo "not on PATH yet"
```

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

Open a new terminal, then call `python github_download.py …`. Naming the
interpreter explicitly sidesteps `PATHEXT` and file-association settings that
this project does not otherwise depend on.

Both snippets fetch the `github_download.py` at the root of the `v0.2.1` tag
itself, not a release attachment.

**Verify the bytes.** `v0.2.1`'s `github_download.py` is

```
2097545c92fcafb3adecdf744965a9ff6d4b330fbdc302bada6941a7c8c0fd9f
```

```bash
shasum -a 256 ~/.local/bin/github_download    # macOS, or: sha256sum on Linux
```

This detects a damaged or transit-altered download. It is not a signature: the
digest ships in the same repository, so it cannot vouch for the upstream.

**Upgrade** by downloading a newer tag over the same path; **remove** by
deleting the file (`rm ~/.local/bin/github_download`, or
`Remove-Item "$HOME\.local\bin\github_download.py"`).

**Interpreter.** This route uses whatever `python3` the system provides. A full
export — folder, ZIP and a resolved symlink — was run under CPython 3.9, 3.10,
3.11, 3.12, 3.13 and 3.14 with exit 0 and identical output each time, but that
was a manual check: the test suite and the CI matrix cover only 3.13.18, the
version `.python-version` pins and `requires-python` allows.


## Platform compatibility

The script targets modern Windows, macOS, and Linux. The CI matrix runs the
offline suites natively on `ubuntu-latest`, `windows-latest` and
`macos-latest` for every push. The integration suites that need POSIX
symlinks and POSIX filenames run only on Linux.

The examples below are POSIX shell. On Windows, run them from PowerShell or
Command Prompt with the same `uv run --locked` prefix:

```powershell
uv run --locked python github_download.py --setup-git
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git src/my-package --output package-download
```

The setup reminder uses the currently running Python interpreter rather than
assuming a `python`, `python3` or `py` command exists.

Git, gh when requested, and Git LFS when needed must be installed and visible
on PATH. Windows symlink creation privileges are not required: the exporter
creates ordinary files and directories from the referenced Git objects.

Windows filename checks use the modern reserved-name API when available,
with a fallback for older Python. They do not use the pathlib API removed
in Python 3.15. Windows directory publication and writable ZIP flushing are
handled explicitly. Git executable modes are written directly into ZIP
metadata, including when the host filesystem cannot represent Unix modes.

Filesystem restrictions still apply. Windows cannot represent every filename
allowed on Linux. Unsupported names and collisions fail rather than silently
dropping content. Every check runs before anything is written, so a rejected
export leaves no partial directory behind.

Checked on every host, whatever the destination:

- **Component length.** A single path component over 255 bytes is refused. The
  limit is counted in bytes, which is the `ext4` rule and at least as strict as
  the 255-unit rule of APFS and HFS+, so a name that passes here passes on
  Linux, macOS and Windows. This counts bytes, not characters: 85 CJK
  characters reach the limit.
- **Control characters.** Refused, except TAB. A name with a newline, bell or
  escape produces a file that most tools cannot open again.
- **Trailing space or period.** Refused. APFS and `ext4` store `trail ` beside
  `trail` as two files; Windows strips the trailing space and the two collapse
  into one, so a POSIX export could not be copied to Windows intact. A
  *leading* space is kept, since every hosted filesystem preserves it.
- **Invisible formatting characters.** Refused: zero-width space, bidi
  overrides, the byte-order mark and similar. They render as nothing, so two
  files can look identical in a listing, and a right-to-left override can
  disguise a file extension.
- **Case and Unicode-normalization collisions.** `README.md` beside
  `readme.md`, or an NFC `café` beside its NFD twin, cannot coexist on a
  default Windows or macOS volume. Both are detected on the finished export
  plan, which is the only point where a subtree's full sibling set is known;
  the failure names both tracked paths.

Everything else is the destination's decision:

- Paths longer than the operating system's limit depend on operating-system,
  filesystem, and Git configuration. Creating a ZIP does not bypass it, because
  the export is assembled as a folder first.
- `--output` is checked as a folder name and with its `.zip` suffix, so a name
  that fits but whose archive name does not is refused up front.

**Line endings are never rewritten.** Git stores each blob's terminators
verbatim and the export writes them verbatim, because files are opened in
binary mode and no text decoding happens anywhere in the write path. A file
committed with CRLF arrives with CRLF, and a file with mixed endings arrives
mixed. `detect_line_endings` reports `lf`, `crlf`, `cr` or `mixed` for a text
payload and returns nothing for binary content, so a file that needs fixing can
be identified; the downloader itself will not change it. If you want line
endings normalized, do it after the export with a tool that states what it
changes.

### How the files are written

Every file is written under a temporary name in its own folder and renamed
into place once it is complete, so an interrupted run never leaves a
half-written file behind. The complete folder is published the same way: it
is assembled in a temporary directory next to the destination and moved in
one step, so the destination is either absent or whole. The folder is moved
into place with a single atomic replace where the platform has one; on
Windows the move is an ordinary rename, which still leaves the destination
absent rather than half-populated.

File modes come from Git, not from this machine: a file recorded as
executable stays executable, everything else stays readable. The same modes
go into the ZIP, including the ones a host filesystem cannot express, so an
archive made on Windows still extracts with the right permissions on Linux.
A ZIP of a read-only folder can be removed without a manual `chmod`. File
timestamps are set to the exported commit's time, because a shallow clone
carries no per-file history.

## GitHub setup

Run once:

```bash
uv run --locked python github_download.py --setup-git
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

## Command-line options

```
usage: github_download.py [options] URL PATH [PATH ...]
       github_download.py --setup-git
```

| Argument or option | Effect |
| --- | --- |
| `URL` | Clone URL of the repository, HTTPS or SSH. |
| `PATH ...` | One or more literal repository-relative files or folders. `.` selects the repository root. Required unless `--setup-git` is used. |
| `-o`, `--output DIR` | Destination folder, which must not exist yet; missing parent folders are created. Default `github-download`; the ZIP is `DIR.zip`. |
| `-b`, `--branch REF` | Branch or tag to read. When omitted, the repository's default branch is used. A tag exports the content recorded at that tag, not the current tip of the branch it may point to. |
| `--use-gh` | Use `gh` as the HTTPS credential helper for `github.com` in this download. Needed only for a private repository when `gh` is your credential source. Requires `gh` on `PATH` and an `https://github.com` URL without embedded credentials; any other URL is rejected. |
| `--no-zip` | Keep the folder, create no ZIP. |
| `--zip-only` | Keep only the verified ZIP. Overrides `--no-zip` in either order. |
| `--no-checks` | Skip the portable-filename checks and the destination-name limit. |
| `--setup-git` | Run GitHub login and Git credential setup. Must be used alone. |
| `--version` | Print the version and exit. |
| `-h`, `--help` | Print the help text and exit. |

If a path starts with `-`, put every option first, then `--`, then the URL and
the paths, for example
`uv run --locked python github_download.py -o out -- REPOSITORY_URL -strange-file.txt`.
Quote paths containing spaces or shell pattern characters.

## Download a folder

```bash
uv run --locked python github_download.py \
  https://github.com/OWNER/REPOSITORY.git \
  src/my-package \
  --output package-download
```

The output preserves repository-relative paths:

- Folder: `package-download/src/my-package/`
- Archive: `package-download.zip`
- Archive root directory: `package-download/`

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

The ZIP is named by appending `.zip` to the destination directory name. An
existing destination directory, file, symlink or ZIP is never overwritten: the
download fails and names the occupied path. An existing ZIP is irrelevant when
`--no-zip` is used without `--zip-only`.

ZIP verification checks its entire member list and every member's CRC. The
folder is removed only after verification and successful archive publication.
If ZIP creation or verification fails, the completed folder remains available.
The archive stores Git executable permission bits on every host and includes
hidden files and directories. Whether an extraction utility restores those
permission bits is up to that utility.

`--zip-only` reduces the final retained files. Creating a ZIP still needs
temporary disk space for the exported folder and the ZIP at the same time.
Git caches are removed before ZIP creation.

### Turning the checks off

`--no-checks` disables the portable-filename rules and the destination-name
limit. It does not disable content resolution: symlinks, submodules, LFS and
git-annex are still checked, because a failure there produces an incomplete
export rather than an awkward name.

Use it when the export is going somewhere that never sees Windows and a
tracked name the rules reject is genuinely wanted. The trade is real: a name
these rules reject may write successfully here and still fail, or silently
arrive under a different name, after a copy to a case-insensitive or Windows
destination. A name collision is not detected up front any more either, so it
fails mid-write instead of before anything is created.

## Additional examples

### Use cases

Each example names what you get back, so you can spot the one that matches
your job. `REPO` stands for the clone URL,
`https://github.com/OWNER/REPOSITORY.git`.

| You want | Command | Result |
| --- | --- | --- |
| One library folder as plain files | `github_download.py REPO src/my-package` | `github-download/src/my-package/` and `github-download.zip` |
| The same folder under your own name | `github_download.py REPO src/my-package -o pkg` | `pkg/src/my-package/` and `pkg.zip` |
| Download only, no ZIP | `github_download.py REPO src/my-package --no-zip` | `github-download/` only |
| A ZIP to move elsewhere, no folder left | `github_download.py REPO . --zip-only` | `github-download.zip` only |
| A frozen release | `github_download.py REPO . --branch v1.0.0 -o release` | tag `v1.0.0` content, folder and ZIP |
| Several paths in one pass | `github_download.py REPO src/app tests docs -o bundle` | one tree holding all three |
| A file that starts with a dash | `github_download.py --no-zip -- REPO .env.example -draft.txt` | after `--` both are literal paths |
| A private repository | `github_download.py REPO src/app --use-gh` | exported through the `gh` helper |
| First-time credential setup | `github_download.py --setup-git` | Git configured; no download |

After the first download, `command -v github_download` tells you whether the
[command-line install](#install-as-a-command) put the bare name on `PATH`; in
a checkout, prefix every line above with `uv run --locked python `.

Download one folder and keep only its ZIP:

```bash
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git \
  src/my-package --output package-download --zip-only
```

Keep the folder without a ZIP:

```bash
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git \
  src/my-package --output package-download --no-zip
```

Select several paths and a specific branch or tag:

```bash
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git \
  src/my-package shared/examples README.md \
  --branch release-1.0 --output release-download
```

Select gh's credential helper only for this run:

```bash
uv run --locked python github_download.py https://github.com/OWNER/REPOSITORY.git \
  src/my-package --output package-download --use-gh
```

After `--setup-git`, normal Git commands already use the configured helper;
`--use-gh` remains useful as an explicit per-command selection. It supports
HTTPS URLs on github.com. Git's normal configuration handles SSH or other
hosts when this option is omitted. Authentication also applies to later Git
fetches and LFS requests; other hosts or SSH submodule URLs may require their
own normal credentials.

Use `.` as the selected path to export the repository root. Use `--` before
the URL and paths when a literal requested path starts with a dash:

```bash
uv run --locked python github_download.py --output selected-files --no-zip -- \
  https://github.com/OWNER/REPOSITORY.git -strange-file.txt
```

Here `-strange-file.txt` after `--` is an ordinary repository path, not an
option. `--setup-git` must always be used alone, and it cannot appear after
`--`.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Failure: a Git command failed, referenced content could not be resolved, a filename is unsupported by the destination filesystem, the destination is occupied, or the ZIP failed verification. The diagnostic is on stderr. |
| `2` | Argument error: unknown option, `--setup-git` combined with other arguments, or a missing URL. Printed by the argument parser, not by a failed download. |
| `130` | Interrupted with Ctrl-C. |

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
- Filenames that no portable export can hold: a component over 255 bytes, a
  control character, a trailing space or period, an invisible formatting
  character, a case or Unicode-normalization collision, a Windows device name,
  a drive prefix, an alternate data stream, or a Windows-invalid path
  character. See [platform compatibility](#platform-compatibility).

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

Interruption is handled, not merely survived. Ctrl-C, `SIGTERM` and `SIGHUP`
all unwind the temporary workspace, so a cancelled export leaves no
half-written content beside the destination. `SIGKILL` cannot be caught, so
each run also sweeps workspaces whose owning process is gone before it
starts; a workspace belonging to a live run is never touched. The one
unavoidable gap is a kill between reserving the destination name and renaming
the finished folder into place, which can leave an empty destination
directory; the next run reports it as occupied rather than overwriting it.

## Validation

The included tests use temporary local repositories and synthetic credentials.
They do not require a real GitHub account or change real authentication
configuration. The live browser login flow and GitHub's network service are
not exercised by any suite.

Run all suites with:

```bash
uv run --locked python run_tests.py
```

The runner writes `TEST_RESULTS.txt`. Two groups exist:

- **Portable suites** (`test_platform_compatibility`,
  `test_setup_archive_parts`, `tests/test_secret_gate`) run offline on
  Windows, macOS and Linux and are what CI executes on all three.
- **Integration suites** (`test_github_download`,
  `resolver_checks/test_resolved_download`, `lfs_checks/test_lfs_candidate`)
  use POSIX symlinks and POSIX filenames. Run them on Linux or another
  compatible POSIX system with Git, `gh` and Git LFS installed.

Coverage includes a 36-file reference-heavy export, older nested submodule
pins, symlink traversal semantics, LFS and extension hydration, custom LFS
endpoints, binary/dotfile/permission handling, setup reminders and exclusivity,
ZIP option precedence, archive verification failures, existing output
protection, and explicit failures for unavailable content.

## Reference documentation

- Project repository: https://github.com/Emasoft/github_downloader
- Issue tracker: https://github.com/Emasoft/github_downloader/issues
- Git submodules: https://git-scm.com/docs/git-submodule
- Git object inspection: https://git-scm.com/docs/git-cat-file
- GitHub CLI setup: https://cli.github.com/manual/gh_auth_setup-git
- GitHub CLI authentication checks: https://cli.github.com/manual/gh_auth_status
- Git LFS configuration: https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-config.adoc
- Git LFS pointer format: https://github.com/git-lfs/git-lfs/blob/main/docs/spec.md
- Git LFS extensions: https://github.com/git-lfs/git-lfs/blob/main/docs/extensions.md
- git-annex pointer format: https://git-annex.branchable.com/internals/pointer_file/
- Python ZIP handling: https://docs.python.org/3/library/zipfile.html
