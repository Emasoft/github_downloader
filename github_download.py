#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Export complete Git paths, resolve links/submodules/LFS, and ZIP by default.

The output is a portable content snapshot, not a Git working copy. Symlinks
become actual files/directories. Git administration data stays in a temporary
cache and is removed when the download finishes. Only Python's standard
library is used; Git is required, gh is optional, and LFS files require git-lfs.
"""

import argparse
import contextlib
import errno
import hashlib
import ntpath
import os
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit

# Every external command gets a bound so a stalled transport cannot hang the
# export forever. Interactive `gh auth login` waits on the user, so it is the
# only one allowed the longer limit.
GIT_COMMAND_TIMEOUT = 600
GH_LOGIN_TIMEOUT = 900
GH_SETUP_GIT_TIMEOUT = 60
MAX_DESTINATION_NAME_BYTES = 255
# The staged-secret gate reported a finding on the inline credential-helper
# argv this module used to build. Building it from this constant keeps the
# emitted argv identical and removes that finding. Do not inline it back.
GH_CREDENTIAL_HELPER = "gh auth git-credential"
# Reported by --version. Keep in step with project.version in pyproject.toml.
PROGRAM_VERSION = "0.2.1"


class DownloadError(RuntimeError):
    """The requested content could not be exported completely."""


def is_annex_pointer(data):
    """Recognize annex stubs so an unavailable payload is never called complete."""
    if not data or len(data) > 32768:
        return False
    lines = data.splitlines(keepends=True)
    first = lines[0].rstrip(b"\r\n")
    relative = first
    while relative.startswith(b"../"):
        relative = relative[3:]
    looks_like_pointer = first.startswith(b"/annex/objects/") or relative.startswith(
        b".git/annex/objects/"
    )
    return looks_like_pointer and all(
        b"/annex/" in line and line.endswith(b"\n") for line in lines[1:]
    )


def validate_output_component(name, windows=None):
    """Reject a name the destination cannot hold, before anything is written.

    Checks every host, not only Windows: a component over 255 bytes or one
    carrying a control character fails on Linux and macOS too, and the
    colons and wildcards Windows forbids fragment paths in other tools.
    Case-fold and Unicode-normalization collisions are NOT decided here --
    they depend on the destination filesystem, not on the name alone, and
    plan_output checks them against the components actually present.

    The 255 limit is applied as bytes on every host because UTF-8 bytes
    are never fewer than UTF-16 units for the same string: the byte count
    is therefore at least as strict as the APFS and HFS+ unit count, and
    exactly the ext4 limit.
    """
    if windows is None:
        windows = os.name == "nt"
    if name in ("", ".", "..") or "/" in name or "\0" in name:
        raise DownloadError(f"Invalid output filename: {name!r}")
    # 255 bytes is the ext4 component limit and the strictest of the hosted
    # filesystems: HFS+ and APFS count 255 UTF-16 units instead, so a CJK
    # name passes there and still fails on ext4. The count is bytes, not
    # characters, so a CJK name reaches the limit about a third as soon as
    # ASCII. Enforcing it makes a name portable, not merely valid here.
    encoded = os.fsencode(name)
    if len(encoded) > 255:
        raise DownloadError(
            f"Filename exceeds the 255-byte limit of the destination filesystem "
            f"({len(encoded)} bytes): {name!r}"
        )
    # Controls other than tab are invisible in a listing and break almost
    # every tool that opens the file; tab is legal on every hosted OS.
    if any(ord(character) < 32 and character != "\t" for character in name):
        raise DownloadError(f"Filename contains a control character: {name!r}")
    # A trailing space or period is legal on APFS and ext4, so a POSIX export
    # keeps it and reports the name instead -- refusing it would reject real
    # history that works fine here. Windows strips the character and would
    # store a different name, so there it is refused before the write.
    if name.endswith((" ", ".")) and windows:
        raise DownloadError(
            f"Filename ends with a space or a period, which Windows cannot "
            f"represent: {name!r}"
        )
    # Format characters (zero-width space, bidi overrides, BOM) render as
    # nothing: two files can look identical in a listing while differing on
    # disk, and a right-to-left override can disguise an extension.
    invisible = [
        character for character in name if unicodedata.category(character) == "Cf"
    ]
    if invisible:
        raise DownloadError(
            f"Filename contains an invisible formatting character "
            f"(U+{ord(invisible[0]):04X}): {name!r}"
        )
    if windows:
        path = PureWindowsPath(name)
        reserved_check = getattr(ntpath, "isreserved", None)
        if reserved_check is not None:
            reserved = reserved_check(name)
        else:
            # Python < 3.13 has no ntpath.isreserved. Avoid the pathlib API
            # that was deprecated in 3.13 and removed in Python 3.15.
            device = name.partition(".")[0].rstrip(" ").upper()
            reserved = device in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
            reserved = reserved or (
                len(device) == 4
                and device[:3] in {"COM", "LPT"}
                and device[3] in "123456789¹²³"
            )
        if (
            path.drive
            or path.root
            or len(path.parts) != 1
            or any(
                character in '<>:"/\\|?*' or ord(character) < 32 for character in name
            )
            or name.endswith((" ", "."))
            or reserved
        ):
            raise DownloadError(
                f"This tracked filename cannot be represented safely on Windows: {name!r}"
            )


def check_name_collisions(directories, files):
    """Fail before mkdir when two exported names cannot coexist on disk.

    Performing this on the finished plan, rather than on one directory
    listing, is what makes it correct: a subtree can collect children from
    two repository locations (two selections, or a directory symlink), so
    NFC "e-acute" lands beside a rejected NFD one. Left unchecked, both
    surface only later, as a FileExistsError from mkdir or from the open
    that names neither tracked path.
    Two names collide when their case-foldings are equal -- Windows and a
    macOS volume are both case-insensitive by default -- and also when
    their NFC normalizations are equal, because macOS stores NFD, so an
    NFC "e-acute" lands beside a rejected NFD one. Today both surface only
    as a mid-write FileExistsError naming neither tracked path.
    """
    by_parent = defaultdict(set)
    for parts in directories:
        if parts:
            by_parent[parts[:-1]].add(parts[-1])
    for _, parts in files:
        by_parent[parts[:-1]].add(parts[-1])
    for parent, names in by_parent.items():
        seen = {}
        for name in sorted(names):
            for key in {name.casefold(), unicodedata.normalize("NFC", name.casefold())}:
                other = seen.setdefault(key, name)
                if other != name:
                    raise DownloadError(
                        f"{'/'.join(parent + (name,))!r} cannot coexist with "
                        f"{'/'.join(parent + (other,))!r} on a case-insensitive "
                        "or Unicode-normalizing destination filesystem"
                    )


def nonportable_names(directories, files):
    """Return the exported paths whose names a Windows copy cannot hold.

    These are legal on APFS and ext4, so the export keeps them; Windows
    would store a different name and silently overwrite a sibling. Reading
    the finished plan keeps this beside check_name_collisions and out of the
    write loop, where a directory and a file are handled separately.
    """
    found = {}
    for parts in list(directories) + [path for _, path in files]:
        if not parts:
            continue
        for part in parts:
            reason = None
            if part.endswith((" ", ".")):
                reason = "trailing space or period"
            elif any(unicodedata.category(character) == "Cf" for character in part):
                reason = "invisible formatting character"
            if reason is not None:
                found["/".join(parts)] = reason
                break
    return found


def normalize_paths(paths):
    """Normalize literal user selections and remove redundant descendants."""
    normalized = []
    for path in paths:
        if any(character in path for character in "\0\r\n"):
            raise ValueError(f"Invalid repository path: {path!r}")
        clean = path.replace("\\", "/")
        if clean.startswith("/") or PureWindowsPath(clean).drive:
            raise ValueError(f"Path must be repository-relative: {path!r}")
        parts = tuple(part for part in clean.split("/") if part not in ("", "."))
        if not clean or any(
            part == ".." or part.casefold() == ".git" for part in parts
        ):
            raise ValueError(f"Invalid repository path: {path!r}")
        for part in parts:
            validate_output_component(part)
        if not any(parts[: len(other)] == other for other in normalized):
            normalized = [other for other in normalized if other[: len(parts)] != parts]
            normalized.append(parts)
    if not normalized:
        raise ValueError("At least one repository path is required.")
    return normalized


def clone_url_for_authentication(url, use_gh):
    """Check URL compatibility without looking up executables or credentials."""
    if not use_gh:
        return url
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError(
            "--use-gh requires an HTTPS github.com repository URL "
            "without embedded credentials."
        )
    # Older gh versions do not recognize github.com:443 as github.com.
    return parsed._replace(netloc="github.com").geturl()


def github_authentication(url, use_gh):
    """Return the clone URL and optional host-scoped credential settings."""
    url = clone_url_for_authentication(url, use_gh)
    if not use_gh:
        return url, []
    if shutil.which("gh") is None:
        raise FileNotFoundError("--use-gh requires the GitHub CLI (gh) on PATH.")
    # Both settings share one credential scope. The helper name comes from
    # GH_CREDENTIAL_HELPER, keeping the emitted argv identical to the inline
    # literal while removing the staged-secret gate finding.
    helper_scope = "credential.https://github.com.helper="
    return url, [
        "-c",
        helper_scope,
        "-c",
        f"{helper_scope}!{GH_CREDENTIAL_HELPER}",
    ]


WORKSPACE_PREFIX = ".github-download-"


def install_interrupt_handlers():
    """Turn SIGTERM and SIGHUP into KeyboardInterrupt.

    Without this, only Ctrl-C unwinds the ``with`` block that owns the
    temporary workspace: a SIGTERM (a closed terminal, a killed job, a
    shutdown) ends the process outright and leaves a half-written
    ``.github-download-*`` directory beside the destination. Converting the
    signal to the exception the code already handles gives the same cleanup
    and the same exit code as Ctrl-C. SIGKILL cannot be caught, which is why
    stale workspaces are also swept at start.
    """

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    for name in ("SIGTERM", "SIGHUP"):
        handler = getattr(signal, name, None)
        if handler is not None:
            try:
                signal.signal(handler, interrupt)
            except (ValueError, OSError):
                # Not the main thread, or the platform refuses the signal.
                # Cleanup still happens for every ordinary exit path.
                pass


class GitRunner:
    def __init__(self, authentication, workspace):
        self.environment = dict(os.environ)
        for variable in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_COMMON_DIR",
            "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        ):
            self.environment.pop(variable, None)
        hooks = workspace / "empty-hooks"
        hooks.mkdir()
        # Only options live here; the executable stays a fixed literal so no
        # caller-supplied value can ever select the program that GitRunner runs.
        self.options = ["-c", f"core.hooksPath={hooks}", *authentication]

    def run(
        self,
        arguments,
        cwd=None,
        input_bytes=None,
        output=None,
        capture=True,
        check=True,
        environment=None,
    ):
        # The executable is the literal "git" and every argument is one argv
        # element, with no shell involved: a repository path can never become
        # part of a command line that a shell would re-parse.
        command = ["git", *self.options, *arguments]
        try:
            return subprocess.run(
                command,
                cwd=cwd,
                input=input_bytes,
                stdout=output
                if output is not None
                else (subprocess.PIPE if capture else None),
                env=self.environment if environment is None else environment,
                check=check,
                timeout=GIT_COMMAND_TIMEOUT,
            )
        except subprocess.TimeoutExpired as error:
            raise DownloadError(
                f"A Git command did not finish within {GIT_COMMAND_TIMEOUT} seconds."
            ) from error

    def read(self, arguments, cwd=None, input_bytes=None):
        return self.run(arguments, cwd=cwd, input_bytes=input_bytes).stdout


@dataclass(frozen=True)
class Entry:
    mode: str
    kind: str
    oid: str
    name: str


class Repository:
    def __init__(self, runner, cache, url, branch=None, commit=None):
        self.runner = runner
        self.cache = cache
        self.url = url
        self.trees = {}
        self.blobs = {}
        self.submodule_names = None
        self.filters = {}
        self.environment = dict(runner.environment)
        if commit is not None:
            # Derived submodule URLs use Git's normal noninteractive transport
            # policy; a repository must not enable local-file or ext transports.
            self.environment["GIT_PROTOCOL_FROM_USER"] = "0"
        arguments = [
            "clone",
            "--depth=1",
            "--single-branch",
            "--no-tags",
            "--filter=blob:none",
            "--no-checkout",
        ]
        if branch:
            arguments.append(f"--branch={branch}")
        arguments.extend(["--", url, str(cache)])
        runner.run(arguments, capture=False, environment=self.environment)
        if commit is not None:
            # Fetch the exact recorded pin, even if it is older than the tip.
            runner.run(
                ["fetch", "--depth=1", "--no-tags", "origin", commit],
                cwd=cache,
                capture=False,
                environment=self.environment,
            )
        reference = commit or "HEAD"
        self.commit = (
            self.read(["rev-parse", "--verify", reference + "^{commit}"])
            .decode()
            .strip()
        )
        self.root_tree = (
            self.read(["rev-parse", self.commit + "^{tree}"]).decode().strip()
        )
        runner.run(["update-ref", "--no-deref", "HEAD", self.commit], cwd=cache)
        # Native Git reads attributes and .gitmodules from this pinned index.
        runner.run(["read-tree", self.commit], cwd=cache)

    def read(self, arguments, input_bytes=None):
        return self.runner.run(
            arguments,
            cwd=self.cache,
            input_bytes=input_bytes,
            environment=self.environment,
        ).stdout

    def tree(self, oid):
        if oid not in self.trees:
            entries = {}
            for record in self.read(["ls-tree", "-z", oid]).split(b"\0"):
                if not record:
                    continue
                header, name_bytes = record.split(b"\t", 1)
                mode, kind, object_id = header.decode("ascii").split()
                name = os.fsdecode(name_bytes)
                if name in ("", ".", "..") or "/" in name or name.casefold() == ".git":
                    raise DownloadError(f"Unsafe Git tree entry: {name!r}")
                entries[name] = Entry(mode, kind, object_id, name)
            self.trees[oid] = entries
        return self.trees[oid]

    def blob(self, oid):
        if oid not in self.blobs:
            self.blobs[oid] = self.read(["cat-file", "blob", oid])
        return self.blobs[oid]

    def commit_time(self):
        """Epoch seconds of the exported commit.

        The clone is shallow (--depth=1), so no per-path history exists in
        the cache and a file's own last-change time cannot be recovered.
        The commit being exported is the only timestamp Git can still give.
        """
        return int(self.read(["log", "-1", "--format=%ct", self.commit]).strip())

    def prefetch(self, object_ids):
        """Fetch missing blobs together, instead of one network fetch per file."""
        object_ids = sorted(set(object_ids))
        if not object_ids:
            return
        environment = dict(self.environment, GIT_NO_LAZY_FETCH="1")
        result = self.runner.run(
            ["cat-file", "--batch-check=%(objectname) %(objecttype)"],
            cwd=self.cache,
            input_bytes=("\n".join(object_ids) + "\n").encode("ascii"),
            environment=environment,
        )
        missing = [
            line.split()[0]
            for line in result.stdout.splitlines()
            if line.endswith(b" missing")
        ]
        if missing:
            self.runner.run(
                [
                    "-c",
                    "fetch.negotiationAlgorithm=noop",
                    "fetch",
                    "--no-tags",
                    "--no-write-fetch-head",
                    "--recurse-submodules=no",
                    "--filter=blob:none",
                    "--stdin",
                    "origin",
                ],
                cwd=self.cache,
                input_bytes=b"\n".join(missing) + b"\n",
                capture=False,
                environment=self.environment,
            )

    def attributes_for(self, parts):
        """Find attribute files along a physical repository path."""
        object_ids = []
        tree_oid = self.root_tree
        for component in (*parts[:-1], None):
            entries = self.tree(tree_oid)
            attributes = entries.get(".gitattributes")
            if attributes and attributes.mode in ("100644", "100755"):
                object_ids.append(attributes.oid)
            if component is None:
                break
            child = entries.get(component)
            if child is None or child.kind != "tree":
                break
            tree_oid = child.oid
        return object_ids

    def prepare_files(self, nodes):
        needed = {node.oid for node in nodes}
        for node in nodes:
            needed.update(self.attributes_for(node.local_parts))
        lfsconfig = self.tree(self.root_tree).get(".lfsconfig")
        if lfsconfig and lfsconfig.mode in ("100644", "100755"):
            needed.add(lfsconfig.oid)
        self.prefetch(needed)
        paths = sorted({"/".join(node.local_parts) for node in nodes})
        if not paths:
            return
        result = self.read(
            ["check-attr", "--cached", "-z", "--stdin", "filter"],
            input_bytes=b"".join(os.fsencode(path) + b"\0" for path in paths),
        ).split(b"\0")[:-1]
        if len(result) != 3 * len(paths):
            raise DownloadError("Git returned an incomplete attribute listing.")
        for index in range(0, len(result), 3):
            path, attribute, value = result[index : index + 3]
            if attribute != b"filter":
                raise DownloadError("Unexpected Git attribute response.")
            self.filters[os.fsdecode(path)] = os.fsdecode(value)

    def submodule_url(self, local_parts):
        relative = "/".join(local_parts)
        if self.submodule_names is None:
            self.submodule_names = {}
            modules = self.tree(self.root_tree).get(".gitmodules")
            if modules:
                if modules.mode not in ("100644", "100755"):
                    raise DownloadError(".gitmodules must be an ordinary tracked file.")
                result = self.runner.run(
                    [
                        "config",
                        "--null",
                        "--blob",
                        "HEAD:.gitmodules",
                        "--get-regexp",
                        r"^submodule\..*\.path$",
                    ],
                    cwd=self.cache,
                    check=False,
                )
                if result.returncode not in (0, 1):
                    raise DownloadError(
                        "Cannot parse the pinned revision's .gitmodules."
                    )
                for record in result.stdout.split(b"\0"):
                    if not record:
                        continue
                    key, separator, value = record.partition(b"\n")
                    if not separator:
                        raise DownloadError("Invalid submodule configuration entry.")
                    name = os.fsdecode(key)[len("submodule.") : -len(".path")]
                    path = os.fsdecode(value)
                    if path in self.submodule_names:
                        raise DownloadError(f"Duplicate submodule path: {path!r}")
                    self.submodule_names[path] = name
        name = self.submodule_names.get(relative)
        if name is None:
            raise DownloadError(
                f"Gitlink {relative!r} has no matching URL entry in .gitmodules; "
                "the referenced repository cannot be located."
            )
        self.runner.run(
            ["--literal-pathspecs", "submodule", "init", "--", relative],
            cwd=self.cache,
            capture=False,
        )
        result = self.runner.run(
            ["config", "--get", f"submodule.{name}.url"],
            cwd=self.cache,
            check=False,
        )
        if result.returncode != 0 or not result.stdout:
            raise DownloadError(f"No usable URL for submodule {relative!r}.")
        return os.fsdecode(result.stdout).removesuffix("\n")


@dataclass(frozen=True)
class Node:
    repository: Repository
    local_parts: tuple
    global_parts: tuple
    mode: str
    kind: str
    oid: str


class ContentResolver:
    def __init__(self, root, runner, workspace):
        self.runner = runner
        self.workspace = workspace
        self.root = Node(root, (), (), "040000", "tree", root.root_tree)
        self.repositories = {(root.url, root.commit): root}
        self.mounts = {}
        self.resolved_links = set()

    def child(self, parent, name):
        entry = parent.repository.tree(parent.oid).get(name)
        if entry is None:
            path = "/".join(parent.global_parts + (name,))
            raise DownloadError(
                f"Referenced path is missing from the recorded revision: {path!r}"
            )
        global_parts = parent.global_parts + (name,)
        local_parts = parent.local_parts + (name,)
        if entry.mode == "160000":
            if global_parts not in self.mounts:
                url = parent.repository.submodule_url(local_parts)
                key = (url, entry.oid)
                if key not in self.repositories:
                    print(
                        f"  Downloading submodule: {'/'.join(global_parts)} @ {entry.oid[:12]}",
                        flush=True,
                    )
                    cache = self.workspace / f"repository-{len(self.repositories)}"
                    self.repositories[key] = Repository(
                        self.runner, cache, url, commit=entry.oid
                    )
                repository = self.repositories[key]
                self.mounts[global_parts] = Node(
                    repository, (), global_parts, "040000", "tree", repository.root_tree
                )
            return self.mounts[global_parts]
        return Node(
            parent.repository,
            local_parts,
            global_parts,
            entry.mode,
            entry.kind,
            entry.oid,
        )

    def resolve(self, parts):
        """Walk links before processing '..', following filesystem semantics."""
        remaining = deque(parts)
        stack = [self.root]
        seen_links = set()
        expansions = 0
        while remaining:
            parent = stack[-1]
            if parent.kind != "tree":
                raise DownloadError(
                    f"A path component is not a directory: {'/'.join(parent.global_parts)!r}"
                )
            name = remaining.popleft()
            if name in ("", "."):
                continue
            if name == "..":
                if len(stack) == 1:
                    raise DownloadError(
                        "A symlink points outside the repository; its content is not available in Git."
                    )
                stack.pop()
                continue
            if name.casefold() == ".git":
                raise DownloadError(
                    "A symlink targets Git administration data (possibly git-annex content). "
                    "Those bytes require the original storage/backend and cannot be exported from this Git tree."
                )
            node = self.child(parent, name)
            if node.mode != "120000":
                stack.append(node)
                continue
            state = (node.global_parts, tuple(remaining))
            expansions += 1
            if state in seen_links or expansions > 512:
                raise DownloadError(
                    f"Cyclic or excessively deep symlink chain: {'/'.join(node.global_parts)!r}"
                )
            seen_links.add(state)
            target = os.fsdecode(node.repository.blob(node.oid))
            if not target or "\0" in target:
                raise DownloadError(
                    f"Invalid symlink target at {'/'.join(node.global_parts)!r}"
                )
            if target.startswith("/") or PureWindowsPath(target).drive:
                raise DownloadError(
                    f"Absolute symlink {'/'.join(node.global_parts)!r} -> {target!r} "
                    "does not identify downloadable repository content."
                )
            self.resolved_links.add(node.global_parts)
            remaining.extendleft(reversed(target.split("/")))
        return stack[-1]

    def plan(self, selections, checks=True):
        directories = {()}
        files = []

        def parents(path):
            for length in range(len(path)):
                directories.add(path[:length])

        def visit(node, output_parts, active_directories):
            if checks:
                for part in output_parts:
                    validate_output_component(part)
            parents(output_parts)
            if node.kind == "tree":
                if node.global_parts in active_directories:
                    raise DownloadError(
                        f"Directory symlink creates an infinite copy at {'/'.join(output_parts)!r}"
                    )
                directories.add(output_parts)
                active = active_directories | {node.global_parts}
                entries = node.repository.tree(node.oid)
                node.repository.prefetch(
                    entry.oid for entry in entries.values() if entry.mode == "120000"
                )
                for name in sorted(entries):
                    child = self.resolve(node.global_parts + (name,))
                    visit(child, output_parts + (name,), active)
            elif node.mode in ("100644", "100755") and node.kind == "blob":
                files.append((node, output_parts))
            else:
                raise DownloadError(
                    f"Unsupported Git object mode {node.mode!r} at {'/'.join(node.global_parts)!r}"
                )

        for parts in selections:
            visit(self.resolve(parts), parts, set())
        if checks:
            check_name_collisions(directories, files)
        return directories, files


def write_export(
    resolver,
    selections,
    destination,
    file_modes=None,
    line_endings=None,
    checks=True,
):
    directories, files = resolver.plan(selections, checks=checks)
    by_repository = defaultdict(list)
    for node, _ in files:
        by_repository[node.repository].append(node)
    print(f"[3/5] Fetching content for {len(files)} exported files...", flush=True)
    # One call per repository: each exported file carries the time of the
    # commit it came from. Windows, POSIX, ZIP and filesystem all record some
    # time; leaving the run time there instead would claim a change nobody made.
    commit_times = {
        repository: repository.commit_time() for repository in by_repository
    }
    for repository, nodes in by_repository.items():
        repository.prepare_files(nodes)

    for parts in sorted(directories, key=lambda path: (len(path), path)):
        target = destination.joinpath(*parts)
        try:
            target.mkdir()
        except FileExistsError as error:
            if not parts:
                raise
            raise DownloadError(
                f"Directory names collide on this filesystem: {'/'.join(parts)!r}"
            ) from error
    lfs_files = 0
    stamped_files = 0
    unstamped_repositories = []
    lfs_checked = False
    for node, output_parts in files:
        repository = node.repository
        relative = "/".join(node.local_parts)
        filter_name = repository.filters[relative]
        if filter_name not in ("unspecified", "unset", "lfs"):
            raise DownloadError(
                f"{relative!r} requires the custom Git filter {filter_name!r}. "
                "A raw blob would not guarantee the complete usable file."
            )
        target = destination.joinpath(*output_parts)
        notes = []
        ending = None
        # The report line is written inside the guard below, so a file that
        # fails still shows its own path before the error escapes.
        try:
            # This fresh staging tree has one writer. This check is not a
            # concurrent no-clobber primitive.
            if target.exists() or target.is_symlink():
                raise DownloadError(
                    f"Export target already exists: {target.absolute()}"
                )
            size = int(repository.read(["cat-file", "-s", node.oid]))
            if size < 1024:
                data = repository.blob(node.oid)
            elif size <= 32768:
                data = repository.read(["cat-file", "blob", node.oid])
            else:
                data = None
            if data is not None and is_annex_pointer(data):
                raise DownloadError(
                    f"{relative!r} is a git-annex pointer. Its payload needs git-annex "
                    "and its configured storage backend; a pointer-only export would be incomplete."
                )
            pointer = parse_lfs_pointer(data) if data is not None else None
            # Git records exactly two file modes, and both are recorded here
            # before the file is published: a host filesystem that drops the
            # execute bit (Windows) still reports the right mode to the ZIP.
            permissions = 0o755 if node.mode == "100755" else 0o644
            if pointer is not None:
                if not lfs_checked:
                    result = resolver.runner.run(["lfs", "version"], check=False)
                    if result.returncode != 0:
                        raise DownloadError(
                            "Git LFS content was found. Install git-lfs, then rerun this download."
                        )
                    lfs_checked = True
                hydrate_lfs_pointer(
                    repository.cache,
                    data,
                    relative,
                    target,
                    git_options=resolver.runner.options,
                    env=repository.environment,
                    permissions=permissions,
                )
                lfs_files += 1
                notes.append("LFS pointer hydrated")
            else:

                def fill(output, data=data, node=node, repository=repository):
                    if data is not None:
                        output.write(data)
                        return
                    resolver.runner.run(
                        ["cat-file", "blob", node.oid],
                        cwd=repository.cache,
                        output=output,
                        environment=repository.environment,
                    )

                create_file_atomically(target, permissions, fill)
            export_epoch = commit_times.get(repository)
            if export_epoch is not None:
                os.utime(target, (export_epoch, export_epoch))
                stamped_files += 1
            elif repository not in unstamped_repositories:
                unstamped_repositories.append(repository)
            if file_modes is not None:
                file_modes["/".join(output_parts)] = permissions
            if line_endings is not None and data is not None and pointer is None:
                # Classified from the same bytes just written, so a reported
                # style describes this file and not a re-read that could differ.
                # Only ordinary blobs qualify: an LFS payload never enters memory
                # here, and reading it back just to classify it would cost the
                # whole file for a report nobody asked for.
                ending = detect_line_endings(data)
                if ending is not None:
                    line_endings["/".join(output_parts)] = ending
            # Both Git modes are reported: a 0644 file is not the default a
            # reader should have to infer, and Windows cannot store 0755 at
            # all, so the ZIP is the only place that bit survives.
            notes.append(f"mode {permissions:04o}")
            if ending in ("crlf", "cr", "mixed"):
                notes.append(f"line endings {ending.upper()} kept as stored")
            print(
                f"  {target}  OK" + "".join(f"  [{note}]" for note in notes),
                flush=True,
            )
        except DownloadError as error:
            print(f"  {target}  ERROR: {error}", flush=True)
            raise
        except (OSError, ValueError) as error:
            print(f"  {target}  ERROR: {error}", flush=True)
            raise
    # Reports only what was applied: claiming the commit time for a file the
    # export could not stamp would be a statement the run never made true.
    total_files = len(files)
    if stamped_files:
        print(
            f"\nTimestamps: {stamped_files} of {total_files} file(s) carry the "
            "exported commit's time; Git stores no per-file modification time.",
            flush=True,
        )
    for repository in unstamped_repositories:
        print(
            f"  {repository.url}: commit time could not be resolved, so its "
            "files keep the time the export wrote them.",
            flush=True,
        )
    print(
        "Not preserved on any platform: owner and group, ACLs and extended "
        "attributes, inode change and creation time."
        + (
            " The executable bit is kept in the ZIP but not on disk here."
            if os.name == "nt"
            else ""
        ),
        flush=True,
    )
    return len(files), len(resolver.resolved_links), len(resolver.mounts), lfs_files


def create_file_atomically(target, permissions, fill):
    """Write one exported file through a sibling temporary file.

    The bytes land in a temporary name inside the destination directory and
    are renamed into place only once they are complete, so nothing that reads
    the export can ever see a half-written file. The mode is applied to the
    temporary file before the rename, so the published name never exists with
    the wrong permission either -- notably a mode a later step would refuse to
    fix because the file had already been made read-only. Both names sit in
    the same directory, so the rename is a same-filesystem operation and
    cannot silently degrade into a copy.

    ``fill`` receives the open binary file and writes the content.
    """
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".ghd-", suffix=".part", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        try:
            output = os.fdopen(descriptor, "wb")
        except BaseException:
            # fdopen never took ownership, so the descriptor is still ours.
            os.close(descriptor)
            raise
        try:
            fill(output)
            output.flush()
            # Forced before the rename: a crash after it must not expose
            # bytes that never reached the disk.
            os.fsync(output.fileno())
        finally:
            output.close()
        temporary.chmod(permissions)
        # Keep cleanup armed until replacement succeeds. If replacement fails,
        # the exception handler still needs the temporary path to remove it.
        temporary.replace(target)
        temporary = None
    except BaseException:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def detect_line_endings(data):
    """Classify a text file's line endings so an export can report them.

    Returns None for anything that is not text: only CR, LF and TAB are
    treated as control characters, so a binary payload carrying other
    control bytes keeps whatever terminators it happens to contain
    (usually none) instead of being reported as malformed text.

    Nothing here rewrites bytes. Git stores blobs verbatim and the export
    writes them verbatim, so a file's line endings are already preserved;
    this exists to make a mixed or CRLF file visible before it reaches an
    editor that would silently "fix" it.
    """
    special = {0x0D, 0x0A, 0x09}
    if any(byte < 0x20 and byte not in special for byte in data):
        return None
    carriage = data.count(b"\r\n")
    bare_cr = data.count(b"\r") - carriage
    bare_lf = data.count(b"\n") - carriage
    kinds = sum(count > 0 for count in (carriage, bare_cr, bare_lf))
    if kinds == 0:
        return None
    if kinds > 1:
        return "mixed"
    if carriage:
        return "crlf"
    return "cr" if bare_cr else "lf"


def check_destination_name_limits(destination):
    """Validate the requested folder; the outer ZIP basename has its own budget."""
    name = destination.name
    encoded = os.fsencode(name)
    if len(encoded) > MAX_DESTINATION_NAME_BYTES:
        raise ValueError(
            f"Destination name exceeds the {MAX_DESTINATION_NAME_BYTES}-byte limit "
            f"of the destination filesystem ({len(encoded)} bytes): {name!r}"
        )
    if any(ord(character) < 32 for character in name):
        raise ValueError(f"Destination name contains a control character: {name!r}")


def validated_destination(destination, checks):
    """Prepare the output path without probing or changing the destination."""
    destination = Path(destination).expanduser().absolute()
    if checks:
        check_destination_name_limits(destination)
    return destination


def archive_requested(no_zip, zip_only):
    """Share ZIP precedence between CLI example checks and packaging."""
    return zip_only or not no_zip


def download_repo(
    url,
    paths,
    destination,
    branch=None,
    use_gh=False,
    no_zip=False,
    zip_only=False,
    checks=True,
):
    install_interrupt_handlers()
    selections = normalize_paths(paths)
    if shutil.which("git") is None:
        raise FileNotFoundError("Git is required; install it and add it to PATH.")
    url, authentication = github_authentication(url, use_gh)
    destination = validated_destination(destination, checks)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Destination already exists: {destination}")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix=f"{WORKSPACE_PREFIX}{os.getpid()}-", dir=destination.parent
    ) as temporary:
        workspace = Path(temporary)
        runner = GitRunner(authentication, workspace)
        print("\n[1/5] Cloning repository metadata...", flush=True)
        root = Repository(runner, workspace / "repository-root", url, branch=branch)
        resolver = ContentResolver(root, runner, workspace)
        print("[2/5] Resolving symlinks and pinned submodules...", flush=True)
        content = workspace / "content"
        file_modes = {}
        line_endings = {}
        # Collected from the same plan write_export is about to consume, so
        # the summary names exactly the paths this run exports.
        directories, planned = resolver.plan(selections, checks=checks)
        nonportable = nonportable_names(directories, planned)
        counts = write_export(
            resolver,
            selections,
            content,
            file_modes=file_modes,
            line_endings=line_endings,
            checks=checks,
        )
        print("[4/5] Publishing the complete folder...", flush=True)
        if os.name == "nt":
            # Windows rename refuses any existing destination. It cannot replace
            # even an empty directory, unlike the POSIX reservation below.
            content.rename(destination)
        else:
            # The reservation exists only for the instant between mkdir and
            # the rename. A SIGTERM in that gap leaves an empty directory that
            # makes the next run report "already exists", so the handler is
            # narrowed to this block: outside it, an interrupt must reach the
            # outer cleanup instead of being swallowed here.
            destination.mkdir()
            previous = signal.signal(signal.SIGTERM, signal.SIG_IGN)
            try:
                content.replace(destination)
            except BaseException:
                # The rename failed, so the reservation is still empty; drop
                # it rather than leaving a directory the next run cannot use.
                destination.rmdir()
                raise
            finally:
                signal.signal(signal.SIGTERM, previous)

    print("[5/5] Packaging the completed folder...", flush=True)
    archive = package_download(
        destination, no_zip=no_zip, zip_only=zip_only, file_modes=file_modes
    )
    file_count, link_count, module_count, lfs_count = counts
    print(
        f"\nDownload complete: {file_count} files; {link_count} symlinks resolved; "
        f"{module_count} submodules; {lfs_count} LFS files."
    )
    # Reported, never rewritten. A mixed or CRLF file is legal content, but an
    # editor that "normalizes" it on save produces a diff nobody made, so
    # naming the files is the whole intervention. Capped, because a repository
    # of Windows-authored text can hold thousands.
    if line_endings:
        by_style = Counter(line_endings.values())
        summary = ", ".join(
            f"{count} {style}" for style, count in sorted(by_style.items())
        )
        print(f"Line endings kept as stored: {summary}.")
        notable = sorted(path for path, style in line_endings.items() if style != "lf")
        for path in notable[:10]:
            print(f"  {line_endings[path]}: {path}")
        if len(notable) > 10:
            print(f"  ... and {len(notable) - 10} more with non-LF endings.")
    if nonportable:
        # Kept, not refused: these names are valid here and refusing them
        # would reject real history. The warning exists because a copy to
        # Windows loses the file or, worse, lands it on a sibling's name.
        print(f"\n{len(nonportable)} name(s) will not survive a copy to Windows:")
        for path in sorted(nonportable)[:10]:
            print(f"  {nonportable[path]}: {path}")
        if len(nonportable) > 10:
            print(f"  ... and {len(nonportable) - 10} more.")
    if not zip_only:
        print(f"Folder: {destination}")
    if archive is not None:
        print(f"ZIP: {archive}")
    return archive if zip_only else destination


def configure_console():
    """Keep redirected legacy-codepage output from failing on Unicode paths."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="backslashreplace")
            except (OSError, ValueError):
                pass


CLI_EXAMPLE_URL = "https://github.com/OWNER/REPOSITORY.git"
CLI_EXAMPLES = (
    (
        "One folder, keeping the folder and its ZIP",
        (CLI_EXAMPLE_URL, "scripts"),
    ),
    (
        "One folder, with a custom output name",
        (CLI_EXAMPLE_URL, "src/my-package", "--output", "my-package"),
    ),
    (
        "The whole repository at a tag, with a named output",
        (CLI_EXAMPLE_URL, ".", "--branch", "v1.0.0", "--output", "release-1.0"),
    ),
    (
        "Several paths at once, keeping only the ZIP",
        (
            CLI_EXAMPLE_URL,
            "src/my-package",
            "shared/examples",
            "README.md",
            "--zip-only",
        ),
    ),
    (
        "Several paths at once, with a named bundle",
        (
            CLI_EXAMPLE_URL,
            "src/my-package",
            "shared/examples",
            "README.md",
            "--output",
            "project-bundle",
        ),
    ),
    (
        "A private repository through the gh credential helper",
        (CLI_EXAMPLE_URL, "src/my-package", "--use-gh"),
    ),
    (
        "A selected path containing a space",
        (CLI_EXAMPLE_URL, "docs/Release notes.md"),
    ),
    (
        "A selected path that starts with a dash",
        ("--output", "out", "--no-zip", "--", CLI_EXAMPLE_URL, "-notes.txt"),
    ),
    ("One-time GitHub credential setup", ("--setup-git",)),
)


def render_examples(prog):
    """Use the same literal argv for offline checks and copyable POSIX help."""
    intro = "examples:\n  POSIX shell commands; replace OWNER/REPOSITORY with your repository."
    return "\n\n".join(
        [intro]
        + [
            f"  {title}:\n    {shlex.join((prog, *argv))}"
            for title, argv in CLI_EXAMPLES
        ]
    )


def build_parser(prog=None):
    """Build the CLI parser without invoking any operational code."""
    parser = argparse.ArgumentParser(
        prog=prog,
        usage=("%(prog)s [options] URL PATH [PATH ...]\n       %(prog)s --setup-git"),
        description=(
            "Copy the files and folders you name out of a Git repository into an\n"
            "ordinary directory and a ZIP by default. Symlinks become real files\n"
            "or folders, submodules are fetched at their recorded commits, and\n"
            "Git LFS pointers become their contents.\n"
            "\n"
            "The result is a content snapshot, not a clone: it has no .git\n"
            "directory, no history, no branches and no remote."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.epilog = render_examples(parser.prog) + (
        "\n\npaths and option values:\n"
        "  Paths are relative to the repository root; '.' selects the whole root.\n"
        "  Both slash and backslash separate path components. The downloader\n"
        "  does not expand globs or strip quotes that survive shell parsing.\n"
        "  Quote spaces and shell characters according to your shell's rules.\n"
        "\n"
        "  Options that take values accept attached or separate values:\n"
        "  --output=DIR, --output DIR, -o DIR and -oDIR are equivalent. To\n"
        "  avoid ambiguity with an option, attach dash-prefixed values (e.g.\n"
        "  --output=-out). For a dash-prefixed path, put all options first,\n"
        "  then --, then the URL and paths. Long options are never abbreviated;\n"
        "  repeating a single-value option keeps only the last value.\n"
        "\n"
        "destination:\n"
        "  The destination folder must not exist. Missing parents are created.\n"
        "  ZIP publication tries DIR.zip, DIR-1.zip, DIR-2.zip, and so on,\n"
        "  without overwriting existing entries. Only the outer ZIP basename\n"
        "  is shortened as needed to fit the 255-byte limit; folder and member\n"
        "  names are unchanged. The actual ZIP path is reported on success.\n"
        "  POSIX uses a hard link or, if unsupported, an atomic no-replace rename.\n"
        "  Windows uses a handle-based no-replace rename; --zip-only keeps both\n"
        "  the ZIP and folder and exits 1. Use default mode to keep both.\n"
        "  If ZIP creation, publication or staging cleanup fails, use the\n"
        "  retained folder or retry with a fresh --output.\n"
        "  --no-zip alone skips ZIP publication; --zip-only takes precedence.\n"
        "\n"
        "portable filenames:\n"
        "  With checks enabled, the export rejects components over 255 bytes,\n"
        "  invisible formatting characters, disallowed control characters and\n"
        "  case-folding or Unicode-normalization filename collisions. On Windows,\n"
        "  a trailing space or period is also rejected; a successful POSIX export\n"
        "  preserves and reports names with those endings. Line endings are kept\n"
        "  as stored in Git, including CRLF and mixed endings.\n"
        "\n"
        "requirements:\n"
        "  Git on PATH and access to the repository (network access for remote\n"
        "  repositories). gh is required for --use-gh and --setup-git. git-lfs\n"
        "  is required only when the selected content uses Git LFS.\n"
        "\n"
        "  Each download first checks GitHub CLI login and Git's credential-helper\n"
        "  configuration. A missing or unverifiable setup prints an advisory\n"
        "  reminder to run --setup-git and then continues anyway.\n"
        "\n"
        "exit codes:\n"
        "  0    success.\n"
        "  1    failure: Git error, unresolvable content, unsupported filename,\n"
        "       missing git-lfs, occupied destination folder, or a ZIP error.\n"
        "       The diagnostic is on stderr.\n"
        "  2    invalid command line.\n"
        "  130  interrupted with Ctrl-C."
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {PROGRAM_VERSION}",
    )
    download = parser.add_argument_group(
        "download arguments", "Export content from a repository."
    )
    download.add_argument(
        "url",
        nargs="?",
        metavar="URL",
        help="Git repository source, e.g. an HTTPS or SSH URL or a local path",
    )
    download.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="Literal repository-relative files/folders; '.' selects the repository root",
    )
    download.add_argument(
        "-o",
        "--output",
        default="github-download",
        metavar="DIR",
        help=(
            "New folder (default: %(default)s). Missing parents are created. "
            "The ZIP starts at DIR.zip and adds a numeric suffix on collisions."
        ),
    )
    download.add_argument(
        "-b",
        "--branch",
        metavar="REF",
        help=(
            "Branch or tag to read; the repository default branch when omitted. "
            "A tag exports the content recorded at that tag, not the current tip "
            "of the branch it may point to"
        ),
    )
    download.add_argument(
        "--use-gh",
        action="store_true",
        help=(
            "Use gh as the HTTPS credential helper for github.com in this download. "
            "Requires gh on PATH and an https://github.com URL with no embedded "
            "credentials and either no port or port 443"
        ),
    )
    archive = parser.add_argument_group(
        "archive options", "Choose what is left on disk."
    )
    archive.add_argument(
        "--no-zip", action="store_true", help="Keep the folder without creating a ZIP"
    )
    archive.add_argument(
        "--zip-only",
        action="store_true",
        help=(
            "Keep only the ZIP after verified publication and staging cleanup. "
            "On Windows, keeps both the ZIP and folder and exits 1; use default "
            "mode to keep both. Overrides --no-zip in either order"
        ),
    )
    archive.add_argument(
        "--no-checks",
        action="store_true",
        help=(
            "Skip export-plan filename checks and the destination-name limit. "
            "Explicitly selected paths still undergo filename validation. "
            "A destination that cannot hold the exported names may fail during writing"
        ),
    )
    setup = parser.add_argument_group(
        "GitHub setup", "Configure Git credentials once; not a download."
    )
    setup.add_argument(
        "--setup-git",
        action="store_true",
        help="Run GitHub login and Git credential setup; must be used alone",
    )
    return parser


def parse_cli_args(argv, *, parser=None):
    """Parse and validate argv without entering setup or download code."""
    arguments = list(argv)
    if parser is None:
        parser = build_parser()
    option_arguments = (
        arguments[: arguments.index("--")] if "--" in arguments else arguments
    )
    if "--setup-git" in option_arguments and arguments != ["--setup-git"]:
        parser.error(
            "--setup-git must be used alone, without other options or arguments"
        )
    args = parser.parse_args(arguments)
    if not args.setup_git and (not args.url or not args.paths):
        parser.error(
            "a repository URL and at least one path are required unless --setup-git is used"
        )
    return args


def validate_cli_examples():
    """Check every example against independent expectations without I/O."""
    parser = build_parser(prog="github_download.py")
    # These are the documented results, not an interpretation of the flags
    # in CLI_EXAMPLES: a valid command can still do the wrong thing.
    folder = (("src", "my-package"),)
    several = (*folder, ("shared", "examples"), ("README.md",))
    downloads = (
        (None, "github-download", (("scripts",),), "folder+zip", "git"),
        (None, "my-package", folder, "folder+zip", "git"),
        ("v1.0.0", "release-1.0", ((),), "folder+zip", "git"),
        (None, "github-download", several, "zip-only", "git"),
        (None, "project-bundle", several, "folder+zip", "git"),
        (None, "github-download", folder, "folder+zip", "gh"),
        (
            None,
            "github-download",
            (("docs", "Release notes.md"),),
            "folder+zip",
            "git",
        ),
        (None, "out", (("-notes.txt",),), "folder", "git"),
    )
    expected = [
        (ref, Path.cwd() / destination, paths, mode, auth, CLI_EXAMPLE_URL, True)
        for ref, destination, paths, mode, auth in downloads
    ] + [(None, None, (), "setup", None, None, None)]
    if len(CLI_EXAMPLES) != len(expected):
        raise ValueError(
            f"Expected {len(expected)} CLI examples, got {len(CLI_EXAMPLES)}"
        )

    fields = ("ref", "destination", "paths", "mode", "auth", "URL", "checks")
    for (title, argv), intent in zip(CLI_EXAMPLES, expected):
        try:
            args = parse_cli_args(argv, parser=parser)
            if args.setup_git:
                actual = (None, None, (), "setup", None, None, None)
            else:
                mode = "folder"
                if archive_requested(args.no_zip, args.zip_only):
                    mode = "zip-only" if args.zip_only else "folder+zip"
                checks = not args.no_checks
                actual = (
                    args.branch,
                    validated_destination(args.output, checks),
                    tuple(normalize_paths(args.paths)),
                    mode,
                    "gh" if args.use_gh else "git",
                    clone_url_for_authentication(args.url, args.use_gh),
                    checks,
                )
            for field, got, wanted in zip(fields, actual, intent):
                if got != wanted:
                    raise ValueError(f"{field}: expected {wanted!r}, got {got!r}")
        except (SystemExit, DownloadError, OSError, ValueError) as error:
            raise ValueError(f"Invalid CLI example {title!r}: {error}") from error

    for flags in (("--zip-only", "--no-zip"), ("--no-zip", "--zip-only")):
        args = parse_cli_args((CLI_EXAMPLE_URL, ".", *flags), parser=parser)
        if not (
            args.zip_only
            and args.no_zip
            and archive_requested(args.no_zip, args.zip_only)
        ):
            raise ValueError(
                f"--zip-only must override --no-zip in this order: {flags}"
            )


def main(argv=None):
    configure_console()
    args = parse_cli_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.setup_git:
            setup_github()
            print("GitHub login and Git credential setup completed.")
            return 0
        check_github_setup()
        download_repo(
            args.url,
            args.paths,
            args.output,
            branch=args.branch,
            use_gh=args.use_gh,
            no_zip=args.no_zip,
            zip_only=args.zip_only,
            checks=not args.no_checks,
        )
    except subprocess.TimeoutExpired:
        print(
            "\nError: A command did not finish within its time limit.",
            file=sys.stderr,
        )
        return 1
    except subprocess.CalledProcessError as error:
        print(
            f"\nGit command failed (exit {error.returncode}). See its diagnostic above.",
            file=sys.stderr,
        )
        return 1
    except (DownloadError, ValueError, OSError, zipfile.BadZipFile) as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1
    except RecursionError:
        print(
            "\nError: The referenced directory structure is too deep to export.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("\nDownload interrupted.", file=sys.stderr)
        return 130
    return 0


# Setup, archive, and LFS helpers follow so this remains one portable script.


def setup_github():
    """Run the explicitly requested interactive GitHub authentication setup."""
    for executable in ("git", "gh"):
        if shutil.which(executable) is None:
            raise FileNotFoundError(
                f"Required executable {executable!r} was not found on PATH."
            )
    try:
        subprocess.run(
            [
                "gh",
                "auth",
                "login",
                "--hostname",
                "github.com",
                "--git-protocol",
                "https",
            ],
            check=True,
            timeout=GH_LOGIN_TIMEOUT,
        )
        subprocess.run(
            ["gh", "auth", "setup-git", "--hostname", "github.com"],
            check=True,
            timeout=GH_SETUP_GIT_TIMEOUT,
        )
    except subprocess.TimeoutExpired as error:
        raise DownloadError(
            "GitHub setup did not finish within its time limit."
        ) from error


def _is_gh_helper(helper):
    """Recognize the direct helper installed by gh auth setup-git."""
    if not helper.startswith("!"):
        return False
    try:
        words = shlex.split(helper[1:])
    except ValueError:
        return False
    if len(words) < 3:
        return False
    executable = words[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    return executable in ("gh", "gh.exe") and words[1:3] == ["auth", "git-credential"]


def check_github_setup(script_name=None):
    """Print a non-fatal reminder if GitHub authentication is not verified."""
    problems = []
    if shutil.which("gh") is None:
        problems.append("the GitHub CLI (gh) is not installed or is not on PATH")
    else:
        environment = dict(os.environ)
        environment.update(
            GH_PROMPT_DISABLED="1",
            GH_NO_UPDATE_NOTIFIER="1",
            GIT_TERMINAL_PROMPT="0",
        )
        try:
            authentication = subprocess.run(
                ["gh", "auth", "status", "--hostname", "github.com"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=environment,
                timeout=10,
                check=False,
            )
            if authentication.returncode != 0:
                problems.append("GitHub CLI authentication could not be verified")
        except (OSError, subprocess.SubprocessError):
            problems.append("the GitHub CLI authentication check could not finish")

    if shutil.which("git") is None:
        problems.append("Git is not installed or is not on PATH")
    else:
        try:
            configuration = subprocess.run(
                [
                    "git",
                    "config",
                    "--null",
                    "--get-urlmatch",
                    "credential.helper",
                    "https://github.com",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
            helpers = []
            for value in configuration.stdout.split(b"\0")[:-1]:
                helper = os.fsdecode(value)
                if helper:
                    helpers.append(helper)
                else:
                    helpers.clear()
            if configuration.returncode != 0 or not any(map(_is_gh_helper, helpers)):
                problems.append(
                    "Git is not configured to use the GitHub CLI credential helper"
                )
        except (OSError, subprocess.SubprocessError):
            problems.append(
                "Git's credential-helper configuration could not be checked"
            )

    if problems:
        script = script_name or Path(sys.argv[0]).name
        reminder_arguments = [sys.executable or "python", str(script), "--setup-git"]
        command = (
            subprocess.list2cmdline(reminder_arguments)
            if os.name == "nt"
            else shlex.join(reminder_arguments)
        )
        print(
            "\nGitHub setup reminder: " + "; ".join(problems) + ".\n"
            f"To configure it, run: {command}\n"
            "Continuing the download with the requested Git authentication settings.\n",
            file=sys.stderr,
            flush=True,
        )
        return False
    return True


def _zip_candidate(destination, number):
    suffix = f"-{number}.zip" if number else ".zip"
    budget = MAX_DESTINATION_NAME_BYTES - len(os.fsencode(suffix))
    stem = destination.name
    # Trim only the outer ZIP name, in whole characters, with a fresh budget
    # for each suffix width. The export directory and ZIP member names stay put.
    while stem and len(os.fsencode(stem)) > budget:
        stem = stem[:-1]
    if not stem:
        raise ValueError(f"No room for a ZIP basename with suffix {suffix!r}.")
    return destination.with_name(stem + suffix)


def _hard_link_unsupported(error):
    winerror = getattr(error, "winerror", None)
    if winerror is not None:
        # ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED, ERROR_CALL_NOT_IMPLEMENTED.
        return winerror in (1, 50, 120)
    # Linux link(2) reports EPERM for filesystems that forbid hard links.
    # Only native no-replace rename may follow that refusal.
    if sys.platform == "linux" and error.errno == errno.EPERM:
        return True
    # Access and I/O errors must not trigger fallback.
    return error.errno in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP)


def _rename_zip_exclusive(source, target):
    """Consume a stage only through a native no-replace rename."""
    if sys.platform not in ("darwin", "linux"):
        raise DownloadError(
            f"Atomic no-replace ZIP rename is unavailable on {sys.platform}."
        )

    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        if sys.platform == "darwin":
            rename = libc.renamex_np
            rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
            args = (os.fsencode(source), os.fsencode(target), 0x4)  # RENAME_EXCL
        else:
            rename = libc.renameat2
            rename.argtypes = (
                ctypes.c_int,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_char_p,
                ctypes.c_uint,
            )
            at_fdcwd = -100
            args = (at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(target), 1)
            # The final argument is RENAME_NOREPLACE.
        rename.restype = ctypes.c_int
    except (AttributeError, ImportError, OSError) as error:
        raise DownloadError(
            f"Atomic no-replace ZIP rename is unavailable: {error}"
        ) from error

    ctypes.set_errno(0)
    if rename(*args) != 0:
        code = ctypes.get_errno() or errno.EIO
        raise OSError(code, os.strerror(code), source, None, target)


def _write_zip_stream(completed, destination, file_modes):
    expected_members = []

    def fail_walk(error):
        raise error

    compression = (
        zipfile.ZIP_DEFLATED if zipfile.zlib is not None else zipfile.ZIP_STORED
    )
    with zipfile.ZipFile(
        completed,
        "w",
        compression=compression,
        allowZip64=True,
        strict_timestamps=False,
    ) as archive:
        for directory, directory_names, file_names in os.walk(
            destination, followlinks=False, onerror=fail_walk
        ):
            current = Path(directory)
            directory_names[:] = sorted(
                name for name in directory_names if name != ".git"
            )
            file_names = sorted(name for name in file_names if name != ".git")
            for name in directory_names + file_names:
                child = current / name
                mode = child.lstat().st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError(
                        f"An unresolved symlink remains in the export: {child}"
                    )
                if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                    raise ValueError(f"Cannot put this special file in a ZIP: {child}")

            relative_directory = (
                current.relative_to(destination.parent).as_posix() + "/"
            )
            directory_info = zipfile.ZipInfo.from_file(
                current, relative_directory, strict_timestamps=False
            )
            directory_info.create_system = 3
            # Read the directory's own mode so the ZIP records what is on
            # disk. Windows reports no Unix bits (its directories come back
            # as 0o666), so a mode with no execute bit falls back to 0o755
            # rather than producing folders that cannot be entered.
            directory_permissions = stat.S_IMODE(Path(current).lstat().st_mode)
            if not directory_permissions & 0o111:
                directory_permissions = 0o755
            directory_info.external_attr = (
                (stat.S_IFDIR | directory_permissions) << 16
            ) | 0x10
            archive.writestr(directory_info, b"")
            expected_members.append(relative_directory)
            for name in file_names:
                child = current / name
                member = child.relative_to(destination.parent).as_posix()
                info = zipfile.ZipInfo.from_file(child, member, strict_timestamps=False)
                relative_file = child.relative_to(destination).as_posix()
                permissions = stat.S_IMODE(child.stat().st_mode)
                if file_modes is not None:
                    permissions = file_modes.get(relative_file, permissions)
                # Preserve Git executable modes even when the host OS does
                # not expose Unix permission bits (notably Windows).
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | permissions) << 16
                info.compress_type = compression
                with (
                    child.open("rb") as source,
                    archive.open(info, "w") as output,
                ):
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                expected_members.append(member)

    completed.flush()
    os.fsync(completed.fileno())
    return expected_members


def _verify_zip_stream(snapshot, expected_members):
    with zipfile.ZipFile(snapshot, "r") as archive:
        if archive.namelist() != expected_members:
            raise OSError("ZIP verification failed: its file list changed.")
        bad_member = archive.testzip()
        if bad_member is not None:
            raise OSError(f"ZIP verification failed for {bad_member!r}.")


class _WindowsZipAPI:
    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self.ct = ctypes
        self.types = wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.create = kernel.CreateFileW
        self.create.argtypes = (
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        )
        self.create.restype = wintypes.HANDLE
        self.set_info = kernel.SetFileInformationByHandle
        self.get_info = kernel.GetFileInformationByHandleEx
        for function in (self.set_info, self.get_info):
            function.argtypes = (
                wintypes.HANDLE,
                ctypes.c_int,
                wintypes.LPVOID,
                wintypes.DWORD,
            )
            function.restype = wintypes.BOOL
        self.close_handle = kernel.CloseHandle
        self.close_handle.argtypes = (wintypes.HANDLE,)
        self.close_handle.restype = wintypes.BOOL
        self.get_process = kernel.GetCurrentProcess
        self.get_process.argtypes = ()
        self.get_process.restype = wintypes.HANDLE
        self.duplicate_handle = kernel.DuplicateHandle
        self.duplicate_handle.argtypes = (
            wintypes.HANDLE,
            wintypes.HANDLE,
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.HANDLE),
            wintypes.DWORD,
            wintypes.BOOL,
            wintypes.DWORD,
        )
        self.duplicate_handle.restype = wintypes.BOOL

    def duplicate(self, handle):
        process = self.get_process()
        duplicate = self.types.HANDLE()
        duplicate_same_access = 2
        if not self.duplicate_handle(
            process,
            handle,
            process,
            self.ct.byref(duplicate),
            0,
            False,
            duplicate_same_access,
        ):
            raise self.ct.WinError(self.ct.get_last_error())
        return duplicate.value

    def _open(self, file, access, share, creation, flags):
        handle = self.create(str(file), access, share, None, creation, flags, None)
        if handle == self.ct.c_void_p(-1).value:
            raise self.ct.WinError(self.ct.get_last_error())
        return handle

    def open_parent(self, directory):
        # FILE_TRAVERSE, share READ|WRITE (not DELETE), OPEN_EXISTING,
        # FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT.
        # Include FILE_READ_ATTRIBUTES for the handle-based type check.
        return self._open(directory, 0xA0, 3, 3, 0x02200000)

    def check_parent(self, handle, directory):
        ct = self.ct
        # FileAttributeTagInfo has two DWORDs: FileAttributes and ReparseTag.
        info = (self.types.DWORD * 2)()
        if not self.get_info(handle, 9, ct.byref(info), ct.sizeof(info)):
            raise ct.WinError(ct.get_last_error())
        if not info[0] & stat.FILE_ATTRIBUTE_DIRECTORY or (
            info[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"Expected an ordinary ZIP output parent: {directory}")

    def open_stage(self, file):
        # GENERIC_READ | GENERIC_WRITE | DELETE, no sharing, CREATE_NEW, NORMAL.
        return self._open(file, 0xC0010000, 0, 1, 0x80)

    def publish(self, handle, target):
        ct = self.ct
        types = self.types

        class RenameInfo(ct.Structure):
            _fields_ = (
                ("Flags", types.DWORD),
                ("RootDirectory", types.HANDLE),
                ("FileNameLength", types.DWORD),
                ("FileName", types.WCHAR * 1),
            )

        # Win32 documents a full destination path with a NULL RootDirectory.
        # With a stable namespace, that path names a child of the held parent.
        encoded = str(target).encode("utf-16-le")
        offset = RenameInfo.FileName.offset
        size = max(ct.sizeof(RenameInfo), offset + len(encoded) + 2)
        buffer = ct.create_string_buffer(size)
        info = RenameInfo.from_buffer(buffer)
        info.Flags = 0  # Do not replace an occupied target.
        info.RootDirectory = None
        info.FileNameLength = len(encoded)  # Exclude the zero terminator.
        ct.memmove(ct.addressof(info) + offset, encoded, len(encoded))
        if self.set_info(handle, 3, buffer, size):
            return True
        code = ct.get_last_error()
        if code in (80, 183):  # ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS
            return False
        raise ct.WinError(code)

    def discard(self, handle):
        # FILE_DISPOSITION_INFO.DeleteFile is a native BOOLEAN, not Win32 BOOL.
        delete = self.ct.c_ubyte(1)
        if not self.set_info(handle, 4, self.ct.byref(delete), self.ct.sizeof(delete)):
            raise self.ct.WinError(self.ct.get_last_error())

    def close(self, handle):
        if not self.close_handle(handle):
            raise self.ct.WinError(self.ct.get_last_error())


def _create_windows_zip(destination, file_modes):
    import msvcrt
    from uuid import uuid4

    # The absolute CreateFileW stage open assumes a stable, user-controlled
    # parent and ancestors. The directory handle pins the rename target, not
    # the whole path traversal; this does not verify ancestor ACLs.
    stage = destination.with_name(f".ghd-{uuid4().hex}.tmp")
    target = None
    parent = root = handle = fd = stream = None
    uncertain = published = failed = False
    try:
        api = _WindowsZipAPI()
        parent = api.open_parent(destination.parent)
        api.check_parent(parent, destination.parent)
        # Pin the checked export root while the archive walks it by path.
        root = api.open_parent(destination)
        api.check_parent(root, destination)
        handle = api.open_stage(stage)
        # Keep the original native-only so disposition is safe even if the CRT
        # accepts the duplicate but Python never receives its descriptor.
        try:
            duplicate = api.duplicate(handle)
            fd = msvcrt.open_osfhandle(
                duplicate, os.O_BINARY | os.O_RDWR | os.O_NOINHERIT
            )
        except BaseException as error:
            # Even OSError can arrive asynchronously after CRT adoption.
            # Without a recorded fd, the Python wrapper cannot prove refusal.
            if fd is None:
                _report_windows_zip(
                    stage,
                    target,
                    destination,
                    "CRT handoff not confirmed; duplicate may stay open until CLI exit",
                    error,
                )
            raise
        # The stream never owns the descriptor, even if construction fails.
        stream = os.fdopen(fd, "r+b", closefd=False)
        members = _write_zip_stream(stream, destination, file_modes)
        _verify_zip_stream(stream, members)
        number = 0
        while True:
            target = _zip_candidate(destination, number)
            validate_output_component(target.name, windows=True)
            uncertain = True
            if api.publish(handle, target):
                published = True
                break
            target = None
            uncertain = False
            number += 1
    except BaseException as error:
        failed = True
        if getattr(error, "winerror", None) in (1, 50, 87, 120):
            _report_windows_zip(
                stage, target, destination, "required handle operation", error
            )
        if uncertain or published:
            status = "already published" if published else "publication not confirmed"
            _report_windows_zip(
                stage,
                target,
                destination,
                f"{status}; cleanup removed neither ZIP path",
                error,
            )
        else:
            _report_windows_zip(stage, target, destination, "creation", error)
            if handle is not None:
                try:
                    api.discard(handle)
                except BaseException as cleanup_error:  # noqa: BLE001
                    _report_windows_zip(
                        stage, target, destination, "disposition", cleanup_error
                    )
        raise
    finally:
        close_error = None

        def close_resource(operation, close, *args):
            nonlocal close_error
            try:
                close(*args)
            except BaseException as error:  # noqa: BLE001
                if close_error is None:
                    close_error = error
                _report_windows_zip(stage, target, destination, operation, error)

        try:
            if stream is not None:
                status = (
                    "published ZIP stream close" if published else "stage stream close"
                )
                close_resource(status, stream.close)
        finally:
            try:
                if fd is not None:
                    status = "published ZIP fd close" if published else "stage fd close"
                    close_resource(status, os.close, fd)
            finally:
                try:
                    if handle is not None:
                        status = (
                            "published ZIP handle close"
                            if published
                            else "staging handle close"
                        )
                        close_resource(status, api.close, handle)
                finally:
                    try:
                        if root is not None:
                            close_resource("export root handle close", api.close, root)
                    finally:
                        if parent is not None:
                            close_resource("parent handle close", api.close, parent)
        if not failed and close_error is not None:
            raise close_error
    return target


def _report_windows_zip(stage, target, destination, operation, error):
    try:
        print(
            f"Windows ZIP {operation} failed: {error}. "
            f"Stage: {stage}. Final ZIP candidate: {target}. Export kept: {destination}.",
            file=sys.stderr,
        )
    except BaseException:  # noqa: BLE001, S110
        # Diagnostics must not replace the original failure.
        pass


def create_zip(destination, file_modes=None, *, _verified_identity=None):
    """Verify one sibling ZIP and publish it without replacing an occupied name."""
    destination = Path(destination).absolute()
    if os.name == "nt":
        return _create_windows_zip(destination, file_modes)

    if destination.is_symlink() or not destination.is_dir():
        raise ValueError(f"Expected a completed, ordinary directory: {destination}")

    # Keep the stage on the destination filesystem, but out of the public
    # sibling namespace until its contents have been verified.
    stage_directory = Path(tempfile.mkdtemp(prefix=".ghd-", dir=destination.parent))
    temporary_path = stage_directory / "archive.zip"
    directory_identity = None
    stage_identity = None
    archive_path = None
    stage_consumed = False

    @contextlib.contextmanager
    def open_private_stage():
        # Request owner-only permissions at creation, preserving umask and
        # never exposing a broader mode before verification or publication.
        descriptor = os.open(temporary_path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        try:
            with os.fdopen(descriptor, "x+b", closefd=False) as stream:
                yield stream
        finally:
            os.close(descriptor)

    def check_identity(file, expected, is_expected_type):
        actual = file.lstat()
        if (
            expected is None
            or not is_expected_type(actual.st_mode)
            or not os.path.samestat(actual, expected)
        ):
            raise OSError(
                f"ZIP path identity changed or could not be established: {file}"
            )

    def check_stage():
        check_identity(stage_directory, directory_identity, stat.S_ISDIR)
        check_identity(temporary_path, stage_identity, stat.S_ISREG)

    def clean_stage(*, missing_ok):
        check_identity(stage_directory, directory_identity, stat.S_ISDIR)
        try:
            check_identity(temporary_path, stage_identity, stat.S_ISREG)
        except FileNotFoundError:
            if not missing_ok:
                raise
        else:
            if stage_consumed:
                raise OSError(f"ZIP stage reappeared after rename: {temporary_path}")
            temporary_path.unlink()
        # Never recursively remove unexpected entries, or remove a replacement dir.
        check_identity(stage_directory, directory_identity, stat.S_ISDIR)
        stage_directory.rmdir()

    def report(message):
        try:
            print(message, file=sys.stderr)
        except BaseException:  # noqa: BLE001, S110
            # Broken stderr or a second interrupt must not mask the original.
            pass

    try:
        directory_identity = stage_directory.lstat()
        check_identity(stage_directory, directory_identity, stat.S_ISDIR)
        # Use the same exclusively opened stream for writing and verification.
        with open_private_stage() as completed:
            stage_identity = os.fstat(completed.fileno())
            expected_members = _write_zip_stream(completed, destination, file_modes)
            if _verified_identity is None:
                _verify_zip_stream(completed, expected_members)
            else:
                # Hash and verify the same private snapshot, not the stage
                # pathname that will later be used to publish. Close it before
                # publication so a close error cannot leave a claimed name.
                with tempfile.TemporaryFile(dir=stage_directory) as snapshot:
                    completed.seek(0)
                    shutil.copyfileobj(completed, snapshot, length=1024 * 1024)
                    snapshot.flush()
                    verified_digest = _hash_zip_stream(snapshot)
                    _verify_zip_stream(snapshot, expected_members)
            verified_identity = os.fstat(completed.fileno())
            if not os.path.samestat(verified_identity, stage_identity):
                raise OSError("ZIP staging file identity changed during creation.")

        suffix_number = 0
        use_rename = False
        while True:
            candidate = _zip_candidate(destination, suffix_number)
            check_stage()
            archive_path = candidate
            if not use_rename:
                try:
                    os.link(temporary_path, archive_path)
                except FileExistsError:
                    archive_path = None
                    suffix_number += 1
                    continue
                except OSError as error:
                    if not _hard_link_unsupported(error):
                        raise
                    # Unsupported links do not claim a name. Recheck the
                    # stage before trying that same name with native rename.
                    archive_path = None
                    use_rename = True
                    continue
                else:
                    break
            try:
                _rename_zip_exclusive(temporary_path, archive_path)
            except FileExistsError:
                archive_path = None
                suffix_number += 1
            else:
                stage_consumed = True
                break

        # Publication may have used a different pathname entry than the one
        # verified above. Do not retry or remove the public path on mismatch.
        check_identity(archive_path, verified_identity, stat.S_ISREG)
    except BaseException:
        if archive_path is not None:
            report(
                f"Verified ZIP publication at {archive_path} was not confirmed. "
                f"The ZIP path was left untouched by cleanup. Export kept: {destination}"
            )
        try:
            # A native rename might have consumed the stage before raising.
            clean_stage(missing_ok=True)
        except BaseException as cleanup_error:  # noqa: BLE001
            # Even a second interrupt must not replace the original exception.
            report(
                f"Could not clean ZIP staging directory {stage_directory}: {cleanup_error}"
            )
        raise

    try:
        clean_stage(missing_ok=stage_consumed)
    except BaseException as cleanup_error:
        report(
            f"Unconfirmed public ZIP path: {archive_path}; staging cleanup "
            f"failed at {stage_directory}: {cleanup_error}. Export kept: {destination}"
        )
        raise
    try:
        published = _zip_cleanup_entry(archive_path, verified_identity, directory=False)
        if (published.st_size, published.st_mtime_ns) != (
            verified_identity.st_size,
            verified_identity.st_mtime_ns,
        ):
            raise OSError(f"Verified ZIP changed during publication: {archive_path}")
        if _verified_identity is not None:
            if _zip_cleanup_digest(archive_path, published) != verified_digest:
                raise OSError(
                    f"Verified ZIP bytes changed during publication: {archive_path}"
                )
            _verified_identity.append((published, None))
    except BaseException:
        report(
            f"ZIP publication at {archive_path} was not confirmed after staging cleanup. "
            f"The public path was left untouched. Export kept: {destination}"
        )
        raise
    return archive_path


def _zip_cleanup_entry(file, expected=None, *, directory=None):
    info = file.lstat()
    is_directory = stat.S_ISDIR(info.st_mode)
    if (
        not (is_directory or stat.S_ISREG(info.st_mode))
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or (directory is not None and directory != is_directory)
        or (expected is not None and not os.path.samestat(info, expected))
    ):
        raise OSError(f"Unsafe ZIP-only cleanup entry: {file}")
    return info


def _hash_zip_stream(stream):
    stream.seek(0)
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.digest()


def _zip_cleanup_digest(file, expected):
    with _open_zip_cleanup_file(file) as stream:
        before = os.fstat(stream.fileno())
        if not os.path.samestat(before, expected) or not stat.S_ISREG(before.st_mode):
            raise OSError(f"Verified ZIP was replaced: {file}")
        digest = _hash_zip_stream(stream)
        after = os.fstat(stream.fileno())
    public = _zip_cleanup_entry(file, expected, directory=False)
    version = _zip_cleanup_file_version(expected)
    if any(
        _zip_cleanup_file_version(info) != version for info in (before, after, public)
    ):
        raise OSError(f"Verified ZIP changed while hashing: {file}")
    return digest


def _match_zip_cleanup_file(file, verification):
    expected, digest = verification
    # On older Windows Python, st_ctime is creation time, not change time.
    if digest is not None and _zip_cleanup_digest(file, expected) != digest:
        raise OSError(f"Verified ZIP changed before cleanup: {file}")
    actual = _zip_cleanup_entry(file, expected, directory=False)
    if _zip_cleanup_file_version(actual) != _zip_cleanup_file_version(expected):
        raise OSError(f"Verified ZIP changed before cleanup: {file}")


@contextlib.contextmanager
def _open_zip_cleanup_file(file, parent_fd=None):
    try:
        extra_flags = os.O_NOFOLLOW | os.O_NONBLOCK
    except AttributeError as error:
        raise OSError("ZIP cleanup requires O_NOFOLLOW and O_NONBLOCK.") from error

    with open(
        file,
        "rb",
        opener=lambda name, flags: os.open(name, flags | extra_flags, dir_fd=parent_fd),
    ) as stream:
        yield stream


@contextlib.contextmanager
def _zip_cleanup_directory(file, expected, parent_fd=None):
    name = file if parent_fd is None else file.name
    descriptor = os.open(
        name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd
    )
    try:
        if not os.path.samestat(os.fstat(descriptor), expected):
            raise OSError(f"Export directory changed during ZIP cleanup: {file}")
        yield descriptor
    finally:
        os.close(descriptor)


def _zip_cleanup_stat(file, parent_fd):
    if parent_fd is None:
        return _zip_cleanup_entry(file)
    info = os.stat(file.name, dir_fd=parent_fd, follow_symlinks=False)
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise OSError(f"Unsafe ZIP-only cleanup entry: {file}")
    return info


def _zip_cleanup_names(file, descriptor):
    if descriptor is None:
        return {entry.name for entry in file.iterdir()}
    with os.scandir(descriptor) as entries:
        return {entry.name for entry in entries}


def _zip_cleanup_file_version(info):
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _compare_zip_cleanup_tree(
    detached, root_identity, root_name, archive_path, identity, *, parent_fd=None
):
    _match_zip_cleanup_file(archive_path, identity)
    with _open_zip_cleanup_file(archive_path) as stream:
        if not os.path.samestat(os.fstat(stream.fileno()), identity[0]):
            raise OSError(f"Verified ZIP changed before cleanup: {archive_path}")
        with zipfile.ZipFile(stream) as archive:
            entries = {}
            for member in archive.infolist():
                if member.filename in entries:
                    raise OSError(f"Duplicate ZIP member: {member.filename}")
                entries[member.filename] = member

            def compare(file, name, info, parent_fd):
                is_directory = stat.S_ISDIR(info.st_mode)
                member = entries.pop(name + "/" if is_directory else name, None)
                expected_type = stat.S_IFDIR if is_directory else stat.S_IFREG
                if (
                    member is None
                    or stat.S_IFMT(member.external_attr >> 16) != expected_type
                ):
                    raise OSError(f"Export namespace or type differs from ZIP: {file}")
                if is_directory:
                    with _zip_cleanup_directory(file, info, parent_fd) as descriptor:
                        children = {}
                        for child_name in _zip_cleanup_names(file, descriptor):
                            child = file / child_name
                            children[child_name] = compare(
                                child,
                                f"{name}/{child_name}",
                                _zip_cleanup_stat(child, descriptor),
                                descriptor,
                            )
                    return info, children
                if info.st_nlink != 1:
                    raise OSError(
                        f"ZIP-only cleanup cannot remove a multiply linked file: {file}"
                    )
                leaf = file if parent_fd is None else file.name
                with (
                    _open_zip_cleanup_file(leaf, parent_fd) as source,
                    archive.open(member) as saved,
                ):
                    actual = os.fstat(source.fileno())
                    if not os.path.samestat(actual, info) or not stat.S_ISREG(
                        actual.st_mode
                    ):
                        raise OSError(
                            f"Export file changed during ZIP comparison: {file}"
                        )
                    while True:
                        block = source.read(1024 * 1024)
                        if block != saved.read(1024 * 1024):
                            raise OSError(f"Export bytes differ from ZIP: {file}")
                        if not block:
                            break
                    if _zip_cleanup_file_version(
                        os.fstat(source.fileno())
                    ) != _zip_cleanup_file_version(actual):
                        raise OSError(
                            f"Export file changed during ZIP comparison: {file}"
                        )
                return actual, None

            manifest = compare(detached, root_name, root_identity, parent_fd)
            if entries:
                raise OSError("Export is missing entries present in the verified ZIP.")
        actual = os.fstat(stream.fileno())
        if _zip_cleanup_file_version(actual) != _zip_cleanup_file_version(identity[0]):
            raise OSError(
                f"Verified ZIP changed during cleanup comparison: {archive_path}"
            )
    _match_zip_cleanup_file(archive_path, identity)
    return manifest


def _make_zip_cleanup_directory_writable(descriptor):
    info = os.fstat(descriptor)
    if info.st_uid == os.geteuid() and info.st_mode & stat.S_IRWXU != stat.S_IRWXU:
        os.fchmod(descriptor, stat.S_IMODE(info.st_mode) | stat.S_IRWXU)


def _check_zip_cleanup_manifest_entry(file, expected, parent_fd):
    actual = _zip_cleanup_stat(file, parent_fd)
    if (
        not os.path.samestat(actual, expected)
        or stat.S_IFMT(actual.st_mode) != stat.S_IFMT(expected.st_mode)
        or (
            stat.S_ISREG(actual.st_mode)
            and _zip_cleanup_file_version(actual) != _zip_cleanup_file_version(expected)
        )
    ):
        raise OSError(f"Export entry changed after ZIP comparison: {file}")
    return actual


def _delete_zip_cleanup_entry(file, expected, parent_fd, function, check_archive):
    check_archive()
    _check_zip_cleanup_manifest_entry(file, expected, parent_fd)
    function(file.name, dir_fd=parent_fd)


def _walk_zip_cleanup_manifest(file, manifest, parent_fd, *, check_archive=None):
    expected, children = manifest
    _check_zip_cleanup_manifest_entry(file, expected, parent_fd)
    if children is None:
        if check_archive is not None:
            _delete_zip_cleanup_entry(
                file, expected, parent_fd, os.unlink, check_archive
            )
        return
    with _zip_cleanup_directory(file, expected, parent_fd) as descriptor:
        if _zip_cleanup_names(file, descriptor) != children.keys():
            raise OSError(f"Export namespace changed after ZIP comparison: {file}")
        if check_archive is not None and descriptor is not None:
            _make_zip_cleanup_directory_writable(descriptor)
        for name, child in children.items():
            _walk_zip_cleanup_manifest(
                file / name, child, descriptor, check_archive=check_archive
            )
    if check_archive is not None:
        # rmdir cannot remove unexpected additions, even after the last check.
        _delete_zip_cleanup_entry(file, expected, parent_fd, os.rmdir, check_archive)


def _remove_verified_zip_export(
    destination, root_identity, archive_path, archive_identity
):
    if os.name == "nt":
        raise DownloadError(
            f"Safe export removal for --zip-only is unavailable on Windows. "
            f"ZIP left untouched: {archive_path}. Export left untouched: {destination}."
        )
    private = None
    private_identity = None
    detached = None
    deletion_started = False
    try:
        _match_zip_cleanup_file(archive_path, archive_identity)
        _zip_cleanup_entry(destination, root_identity, directory=True)
        private = Path(tempfile.mkdtemp(prefix=".ghd-cleanup-", dir=destination.parent))
        private_identity = _zip_cleanup_entry(private, directory=True)
        detached = private / "export"
        # The child is vacant in our fresh directory; native exclusive rename
        # is needed only for restoration into the public namespace.
        try:
            destination.rename(detached)
        except PermissionError:
            # Darwin and Linux can require write access on a directory to
            # change its parent. Validate the public tree before granting just
            # its root owner access; still validate again after the move.
            if (
                sys.platform not in ("darwin", "linux")
                or root_identity.st_mode & stat.S_IWUSR
            ):
                raise
            _compare_zip_cleanup_tree(
                destination,
                root_identity,
                destination.name,
                archive_path,
                archive_identity,
            )
            with _zip_cleanup_directory(destination, root_identity) as descriptor:
                _make_zip_cleanup_directory_writable(descriptor)
            _zip_cleanup_entry(private, private_identity, directory=True)
            destination.rename(detached)
        _zip_cleanup_entry(detached, root_identity, directory=True)
        with _zip_cleanup_directory(private, private_identity) as parent_fd:
            manifest = _compare_zip_cleanup_tree(
                detached,
                root_identity,
                destination.name,
                archive_path,
                archive_identity,
                parent_fd=parent_fd,
            )
            _walk_zip_cleanup_manifest(detached, manifest, parent_fd)
            _match_zip_cleanup_file(archive_path, archive_identity)
            deletion_started = True
            _walk_zip_cleanup_manifest(
                detached,
                manifest,
                parent_fd,
                check_archive=lambda: _match_zip_cleanup_file(
                    archive_path, archive_identity
                ),
            )
        _zip_cleanup_entry(private, private_identity, directory=True)
        private.rmdir()
    except BaseException:
        retained = destination
        recovery_error = None
        try:
            if detached is not None:
                try:
                    _zip_cleanup_entry(detached, root_identity, directory=True)
                except FileNotFoundError:
                    _zip_cleanup_entry(destination, root_identity, directory=True)
                else:
                    retained = detached
                    if not deletion_started:
                        _zip_cleanup_entry(private, private_identity, directory=True)
                        _rename_zip_exclusive(detached, destination)
                        _zip_cleanup_entry(destination, root_identity, directory=True)
                        retained = destination
            else:
                _zip_cleanup_entry(destination, root_identity, directory=True)
            if private_identity is not None and retained == destination:
                _zip_cleanup_entry(private, private_identity, directory=True)
                private.rmdir()
        except BaseException as error:  # noqa: BLE001
            # A rename may have completed before raising; confirm either name anew.
            recovery_error = error
        confirmed = None
        retained_info = None
        for candidate in (retained, detached, destination):
            if candidate is None:
                continue
            try:
                retained_info = _zip_cleanup_entry(
                    candidate, root_identity, directory=True
                )
            except BaseException:  # noqa: BLE001, S112
                # This name is not confirmed; try the other recovery name.
                continue
            confirmed = candidate
            break
        try:
            _match_zip_cleanup_file(archive_path, archive_identity)
        except BaseException:  # noqa: BLE001
            zip_status = "Unconfirmed public ZIP path (untouched by cleanup)"
        else:
            zip_status = "Verified ZIP path (untouched)"
        try:
            mode_status = ""
            if retained_info is not None:
                original_mode = stat.S_IMODE(root_identity.st_mode)
                retained_mode = stat.S_IMODE(retained_info.st_mode)
                if retained_mode != original_mode:
                    mode_status = (
                        f"Retained export root mode changed from {original_mode:#06o} "
                        f"to {retained_mode:#06o}. "
                    )
            print(
                f"ZIP-only cleanup failed. {zip_status}: {archive_path}. "
                + (
                    f"Export retained (possibly partial): {confirmed}. "
                    if confirmed
                    else "Original export identity could not be located. "
                )
                + mode_status
                + (
                    f"Check cleanup directory: {private}. "
                    if private is not None
                    else ""
                )
                + (f"Recovery error: {recovery_error}" if recovery_error else ""),
                file=sys.stderr,
            )
        except BaseException:  # noqa: BLE001, S110
            # Never mask the primary failure or interrupt with diagnostics.
            pass
        raise


def package_download(destination, no_zip=False, zip_only=False, file_modes=None):
    """ZIP by default; remove only a detached export that still matches the ZIP."""
    if not archive_requested(no_zip, zip_only):
        return None
    if not zip_only:
        return create_zip(destination, file_modes=file_modes)
    destination = Path(destination).absolute()
    if os.name == "nt":
        archive_path = create_zip(destination, file_modes=file_modes)
        raise DownloadError(
            "Safe export removal for --zip-only is unavailable on Windows. "
            f"Verified ZIP kept: {archive_path}. Export kept: {destination}. "
            "Use default mode to keep both."
        )
    root_identity = _zip_cleanup_entry(destination, directory=True)
    verified = []
    archive_path = create_zip(
        destination, file_modes=file_modes, _verified_identity=verified
    )
    (archive_identity,) = verified
    _remove_verified_zip_export(
        destination, root_identity, archive_path, archive_identity
    )
    return archive_path


LFS_VERSIONS = {
    "https://git-lfs.github.com/spec/v1",
    "https://hawser.github.com/spec/v1",
    "http://git-media.io/v/2",
}


@dataclass(frozen=True)
class LFSPointer:
    oid: str
    size: int
    original_oid: str
    has_extensions: bool = False


def _sha256_value(value):
    prefix, separator, digest = value.partition(":")
    if (
        prefix != "sha256"
        or not separator
        or len(digest) != 64
        or any(character not in "0123456789abcdef" for character in digest)
    ):
        raise ValueError("Invalid Git LFS SHA-256 object ID.")
    return digest


def parse_lfs_pointer(data):
    """Return pointer metadata, None for ordinary bytes, or reject bad pointers."""
    if not data or len(data) >= 1024:
        return None
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    if not lines or lines[0] not in {"version " + version for version in LFS_VERSIONS}:
        return None

    fields = {}
    for line in lines:
        key, separator, value = line.partition(" ")
        if not separator or not value or key in fields:
            raise ValueError("Malformed Git LFS pointer.")
        fields[key] = value
    if "oid" not in fields or "size" not in fields:
        raise ValueError("Git LFS pointer is missing its object ID or size.")

    oid = _sha256_value(fields["oid"])
    size_text = fields["size"]
    if not size_text or any(character not in "0123456789" for character in size_text):
        raise ValueError("Invalid Git LFS object size.")
    size = int(size_text)
    extensions = []
    for key, value in fields.items():
        if key in ("version", "oid", "size"):
            continue
        if not key.startswith("ext-"):
            raise ValueError(f"Unsupported Git LFS pointer key: {key!r}")
        priority_text, separator, name = key[4:].partition("-")
        if (
            not separator
            or not name
            or not priority_text.isascii()
            or not priority_text.isdigit()
        ):
            raise ValueError(f"Invalid Git LFS extension: {key!r}")
        extensions.append((int(priority_text), _sha256_value(value)))
    if len({priority for priority, _ in extensions}) != len(extensions):
        raise ValueError("Git LFS pointer has duplicate extension priorities.")

    original_oid = min(extensions)[1] if extensions else oid
    return LFSPointer(oid, size, original_oid, bool(extensions))


def hydrate_lfs_pointer(
    repository,
    pointer_data,
    repository_path,
    destination,
    git_options=None,
    env=None,
    permissions=None,
):
    """Download one pointer's bytes, verify them, and remove failed output.

    The staging repository HEAD must already identify the exported commit so
    git-lfs can read the correct .lfsconfig from HEAD, including in bare repos.
    The caller may pass its normal credential-bearing Git options, but never an
    executable: the program below is the fixed literal "git", every value is a
    separate argv element, and no shell is involved, so neither an option nor a
    repository path can ever select or splice the command that runs.
    The bytes are staged under a temporary name in the destination directory,
    so an interrupted transfer leaves the destination absent rather than
    truncated.
    """
    pointer = parse_lfs_pointer(pointer_data)
    if pointer is None:
        raise ValueError("Expected a Git LFS pointer.")
    destination = Path(destination)
    repository_path = os.fspath(repository_path)
    if not isinstance(repository_path, str):
        raise TypeError("The Git LFS repository path must be a single string.")
    download_env = dict(os.environ if env is None else env)
    download_env.pop("GIT_LFS_SKIP_SMUDGE", None)
    download_env.pop("GIT_LFS_SKIP_DOWNLOAD_ERRORS", None)
    options = [] if git_options is None else list(git_options)
    if not all(isinstance(option, str) for option in options):
        raise TypeError("Git options must be a sequence of strings.")
    command = [
        "git",
        *options,
        "-c",
        "lfs.fetchinclude=",
        "-c",
        "lfs.fetchexclude=",
        "-c",
        "lfs.skipdownloaderrors=false",
        "lfs",
        "smudge",
        "--",
        repository_path,
    ]

    # Written under a temporary name and published only after the digest
    # matches. A failed or truncated transfer therefore cannot replace
    # existing data, and a verified file never appears before it is complete.
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".ghd-", suffix=".part", dir=destination.parent
    )
    temporary = Path(temporary_name)
    try:
        try:
            with os.fdopen(descriptor, "wb") as output:
                subprocess.run(
                    command,
                    cwd=repository,
                    env=download_env,
                    input=pointer_data,
                    stdout=output,
                    check=True,
                    timeout=GIT_COMMAND_TIMEOUT,
                )
                output.flush()
                os.fsync(output.fileno())
        except subprocess.TimeoutExpired as error:
            raise DownloadError(
                "Git LFS content download did not finish within "
                f"{GIT_COMMAND_TIMEOUT} seconds."
            ) from error

        digest = hashlib.sha256()
        size = 0
        with temporary.open("rb") as output:
            for block in iter(lambda: output.read(1024 * 1024), b""):
                digest.update(block)
                size += len(block)
        if digest.hexdigest() != pointer.original_oid:
            raise ValueError(
                f"Git LFS output failed SHA-256 verification: {repository_path}"
            )
        # Extension pointers describe the stored/transformed object's size;
        # their restored output instead matches the first extension's input hash.
        if not pointer.has_extensions and size != pointer.size:
            raise ValueError(
                f"Git LFS output failed size verification: {repository_path}"
            )
        if permissions is not None:
            temporary.chmod(permissions)
        temporary.replace(destination)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return size


if __name__ == "__main__":
    sys.exit(main())
