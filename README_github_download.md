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

- Python 3.13.18, the version pinned in `.python-version`. For the checkout
  workflow, `uv run --locked` fetches that interpreter when needed.
  [Install as a command](#install-as-a-command) does not use `uv`.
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
  https://raw.githubusercontent.com/Emasoft/github_downloader/v1.0.0/github_download.py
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
  -Uri https://raw.githubusercontent.com/Emasoft/github_downloader/v1.0.0/github_download.py
[Environment]::SetEnvironmentVariable(
  "Path", "$([Environment]::GetEnvironmentVariable('Path','User'));$Bin", "User")
```

Open a new terminal, then call `python github_download.py …`. Naming the
interpreter explicitly sidesteps `PATHEXT` and file-association settings that
this project does not otherwise depend on.

Both snippets fetch the `github_download.py` at the root of the `v1.0.0` tag
itself, not a release attachment.

**Verify the bytes.** `v1.0.0`'s `github_download.py` is

```
c5ac9e8d382e0dfd82a5193ed1e73bf1187f5c0047cf5422a60cfd3ed52422a3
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

For CLI examples, see the [generated CLI help](README.md#usage). From a
checkout on Windows, use the same `uv run --locked python` prefix in PowerShell
or Command Prompt. Use one line rather than POSIX backslash continuations and
follow your shell’s quoting rules. In Command Prompt, use double quotes for
paths with spaces (for example, `"docs/Release notes.md"`), not single quotes.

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

When filename checks are enabled:

- **Component length.** A single path component over 255 bytes is refused. The
  limit is counted in bytes, which is the `ext4` rule and at least as strict as
  the 255-unit rule of APFS and HFS+, so a name that passes here passes on
  Linux, macOS and Windows. This counts bytes, not characters: 85 CJK
  characters reach the limit.
- **Control characters.** Refused, except TAB. A name with a newline, bell or
  escape produces a file that most tools cannot open again.
- **Trailing space or period.** With checks enabled, Windows rejects these
  endings. POSIX retains them and reports them when the export succeeds.
  A Windows copy may not preserve the names: APFS and `ext4` can store `trail `
  and `trail` separately, but Windows can strip the trailing space, causing a
  collision. A *leading* space is kept.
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
- `--output` is checked as a folder name. If the outer ZIP filename needs to
  be shortened to fit, the output folder name and ZIP member names are preserved.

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

For the one-time setup invocation, see the [generated CLI help](README.md#usage).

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

See the [generated CLI help](README.md#usage) for syntax, options, quoting
rules, and examples.

## Download a folder

See the folder download example in the [generated CLI help](README.md#usage).
With `package-download` as the destination and `src/my-package` selected, the
output preserves repository-relative paths:

- Folder: `package-download/src/my-package/`
- Archive: `package-download.zip`
- Archive root directory: `package-download/`

The archive and directory contain actual referenced content. They do not
contain Git working-copy administration directories. `.gitignore`,
`.gitattributes`, `.gitmodules`, and other tracked dotfiles remain ordinary
source files and are included when they lie inside the selected content.

## ZIP choices

See the [generated CLI help](README.md#usage) for ZIP options and precedence.

The requested output folder must not exist. When a ZIP is requested, the
command tries `DIR.zip` first. On definite name conflicts, it tries
`DIR-1.zip`, `DIR-2.zip`, and so on. If the name is too long, it shortens only the
outer ZIP stem to fit; the output folder and ZIP member paths are unchanged. The command
reports the actual name of the published archive. POSIX publishes the ZIP with a
hard link or an atomic exclusive rename; Windows uses a native exclusive rename.
Neither reserves the ZIP name and then replaces the reservation. On Windows,
use a stable output path you control and protect from untrusted changes; the
command does not verify its access permissions. An existing ZIP is irrelevant
when `--no-zip` is used without `--zip-only`.

ZIP verification checks the member list and CRCs for every entry. If ZIP
creation, verification, or publication fails, the command keeps the completed
requested folder and prints an error. If ZIP publication is not confirmed or ZIP
staging cleanup fails, use the retained folder and independently verify any ZIP
before relying on it. On POSIX, `--zip-only` starts removing the folder only
after the verified ZIP is published and staging cleanup succeeds. If POSIX
folder removal fails after confirmed ZIP publication, the folder at the
reported path may contain only part of the export.

On Windows, safe folder removal is unavailable. After successful ZIP
publication and staging cleanup, `--zip-only` retains the verified ZIP and the
folder, reports both paths, and exits with status 1. Use the default mode to
keep both or `--no-zip` to keep only the folder.

The archive stores Git executable permission bits on every host and includes
hidden files and directories. Whether an extraction utility restores those
permission bits is up to that utility.

Creating a ZIP still needs temporary disk space for the exported folder and
the ZIP at the same time.
Git caches are removed before ZIP creation.

### Turning the checks off

`--no-checks` skips portable-filename checks on the export plan and the
output-name length limit. Explicitly selected paths still undergo filename
validation. Content resolution still applies: symlinks, submodules, LFS, and
Git-annex are checked because failure there would leave the export incomplete.

Use it only if you know the destination can represent the names the export
plan would otherwise reject. A name may write successfully here but fail or
change on a case-insensitive or Windows destination. A collision that the
export plan would catch up front may instead fail during the write.

## Additional examples

See the [generated CLI help](README.md#usage) for commands and options. In a
checkout, prefix the examples with `uv run --locked python` followed by a
space. After a [command-line install](#install-as-a-command),
`command -v github_download` checks whether the macOS or Linux command is on
`PATH`.

### Use cases

- **Choose a destination.** With `src/my-package` selected and `pkg` as the
  destination, the folder is `pkg/src/my-package/` and its sibling archive is
  `pkg.zip` by default.
- **Bundle several paths.** Selecting `src/app`, `tests`, and `docs` in one
  download preserves all three paths under one destination.
- **Export a frozen release.** Select the release tag to export its recorded
  content, not the current tip of its branch.

After `--setup-git`, normal Git commands already use the configured helper;
`--use-gh` remains useful as an explicit per-command selection. It supports
HTTPS URLs on github.com. Git's normal configuration handles SSH or other
hosts when this option is omitted. Authentication also applies to later Git
fetches and LFS requests; other hosts or SSH submodule URLs may require their
own normal credentials.

For examples of exporting the whole repository or selecting a path that starts
with a dash, see the [generated CLI help](README.md#usage).

## Exit codes

See the [generated CLI help](README.md#usage) for exit codes.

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
- Filenames rejected by the enabled checks, including overlong components,
  unsupported control or invisible formatting characters, case or Unicode
  normalization collisions, and Windows-specific invalid names (such as device
  names, drive prefixes, alternate data streams, or invalid characters). With
  checks enabled, Windows rejects trailing spaces or periods. POSIX retains
  them and reports them when the export succeeds. See
  [platform compatibility](#platform-compatibility).

Git never receives files that were never committed, ignored local build
outputs, local-only data, or empty directories that have no recorded tree
entry. No downloader can reconstruct those from the repository alone.
URLs in README files and dependency manifests are ordinary text; they are
not treated as submodule declarations or instructions to run project code.

For supported content, the export is assembled in a temporary directory and
published only after resolution and hydration succeed. Errors during that
phase leave neither a completed destination nor a ZIP. If ZIP creation,
verification, or publication fails, the command reports the error and retains
the completed requested folder. If ZIP publication is not confirmed or ZIP
staging cleanup fails, use the retained folder and independently verify any ZIP
before relying on it. If POSIX folder removal fails after confirmed ZIP
publication, the folder at the reported path may contain only part of the export.
See [exit codes](#exit-codes).

Before ZIP packaging, Ctrl-C, `SIGTERM` and `SIGHUP` all unwind the temporary
workspace, so interruption during the export stage leaves no half-written
content beside the destination. For ZIP-stage failures, see the guidance above.
A hard kill (`SIGKILL`) can leave an abandoned workspace. Later runs do not
sweep it. A kill between reserving the destination name and renaming the
finished folder into place can also leave an empty destination directory;
the next run reports it as occupied rather than overwriting it.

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
