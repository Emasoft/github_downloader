"""Preview without live Git writes; verify trusted final artifacts, not in a sandbox."""

import argparse
import ast
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

GIT_EXECUTABLE = "/Library/Developer/CommandLineTools/usr/bin/git"
CLIFF_FILENAME = "git-cliff"
CLIFF_ARCHIVE_SIZE = 6_783_346
CLIFF_SHA256 = "a0be97e237d440d34c5e508ec21d070b2c85cbb8be48a46a56f9a4e8bd247f05"
CLIFF_MEMBER = "git-cliff-2.14.2/git-cliff"
CLIFF_MEMBER_SIZE = 11_569_632
PIN = b"git-cliff 2.14.2"
HEADER = b"# Changelog\n\n"
SEMVER = r"(?:0|[1-9][0-9]{0,19})(?:\.(?:0|[1-9][0-9]{0,19})){2}"
CLI, PROJECT, LOCK, LOG = (
    "github_download.py",
    "pyproject.toml",
    "uv.lock",
    "CHANGELOG.md",
)
VERSION_LINE = (
    rb"(?m)^[ \t]*%s[ \t]*=[ \t]*([\x22\x27])([0-9.]+)\1[ \t]*(?:\#[^\r\n]*)?\r?$"
)


class ReleaseError(ValueError):
    """Invalid release input or unavailable release tool."""


def check_apple_git(env):
    binary = Path(GIT_EXECUTABLE)
    for node in (*reversed(binary.parents), binary):
        info = node.lstat()
        expected = stat.S_ISREG if node == binary else stat.S_ISDIR
        if not expected(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ReleaseError(f"Expected a root-owned, protected Git path: {node}")
    nodes = (*reversed(binary.parents), binary)
    acl = subprocess.run(
        ["/bin/ls", "-ldne", *(str(node) for node in nodes)],
        cwd="/",
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )
    # The fixed paths have no newlines. ls -e emits extra rows for ACL entries.
    if len(output_of(acl, "Git path ACL check").splitlines()) != len(nodes):
        raise ReleaseError("Unexpected ACL on the Apple Command Line Tools Git path.")
    signature = subprocess.run(
        [
            "/usr/bin/codesign",
            "--verify",
            "--strict",
            "-R=anchor apple",
            GIT_EXECUTABLE,
        ],
        cwd="/",
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )
    output_of(signature, "Apple Git signature verification")


def stage_git_cliff(archive, root):
    # The stream owns its descriptor. Reject final-component symlinks and avoid
    # blocking on a FIFO before the regular-file check.
    with open(
        archive,
        "rb",
        opener=lambda filename, flags: os.open(
            filename, flags | os.O_NONBLOCK | os.O_NOFOLLOW
        ),
    ) as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ReleaseError("The git-cliff archive must be a regular file.")
        data = source.read(CLIFF_ARCHIVE_SIZE + 1)
    # Hash the exact bytes that are parsed, not a path that would be reopened.
    if (
        len(data) != CLIFF_ARCHIVE_SIZE
        or hashlib.sha256(data).hexdigest() != CLIFF_SHA256
    ):
        raise ReleaseError(
            "The git-cliff archive does not match the pinned size and SHA-256."
        )
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as packaged:
        members = [
            member for member in packaged.getmembers() if member.name == CLIFF_MEMBER
        ]
        if (
            len(members) != 1
            or not members[0].isfile()
            or members[0].size != CLIFF_MEMBER_SIZE
        ):
            raise ReleaseError(
                "Expected one regular git-cliff executable in the pinned archive."
            )
        executable = packaged.extractfile(members[0])
        if executable is None:
            raise ReleaseError("Cannot read the pinned git-cliff executable.")
        with executable:
            payload = executable.read(CLIFF_MEMBER_SIZE + 1)
    if len(payload) != CLIFF_MEMBER_SIZE:
        raise ReleaseError("Unexpected size for the pinned git-cliff executable.")
    target = root / CLIFF_FILENAME
    with target.open("xb") as staged:
        staged.write(payload)
    target.chmod(0o700)


def output_of(result, label):
    if result.returncode:
        raise ReleaseError(f"{label} failed (exit {result.returncode}).")
    return result.stdout


def git(root, env, *args):
    result = subprocess.run(
        [GIT_EXECUTABLE, *args],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return output_of(result, f"git {args[0]}")


def git_cliff(root, env, *args):
    result = subprocess.run(
        [str(root / CLIFF_FILENAME), *args],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return output_of(result, f"git-cliff {args[0]}")


def probe_version(root, env, artifact):
    if not Path(sys.executable).is_absolute():
        raise ReleaseError(
            "Expected an absolute path for the running Python interpreter."
        )
    result = subprocess.run(
        [sys.executable, "-I", str(artifact), "--version"],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return output_of(result, "final downloader --version")


def parts(version):
    if not isinstance(version, str) or not re.fullmatch(SEMVER, version):
        raise ReleaseError("Expected a canonical MAJOR.MINOR.PATCH version.")
    values = tuple(map(int, version.split(".")))
    if max(values) >= 2**64:
        raise ReleaseError("Version component is outside the git-cliff range.")
    return values


def commit_id(root, env, value):
    if (
        not re.fullmatch(r"[0-9a-f]{40}", value)
        or git(root, env, "cat-file", "-t", value) != b"commit\n"
    ):
        raise ReleaseError("Expected a full SHA-1 commit ID, not a ref or tag object.")
    return value


def tracked(root, env, commit, file):
    entry = git(root, env, "ls-tree", commit, "--", file)
    if not entry.startswith((b"100644 blob ", b"100755 blob ")):
        raise ReleaseError(f"{file} must be a regular tracked file at {commit}.")
    return entry.split(b" ", 1)[0], git(
        root, env, "cat-file", "blob", f"{commit}:{file}"
    )


def init_scratch(source, env, scratch):
    # Borrow objects only, not the source shallow file, grafts, or replace refs.
    objects = os.fsdecode(
        git(
            source, env, "rev-parse", "--path-format=absolute", "--git-path", "objects"
        ).removesuffix(b"\n")
    )
    if not Path(objects).is_absolute() or "\n" in objects or "\r" in objects:
        raise ReleaseError("Unsupported Git object directory path.")
    home = str(scratch)
    scoped = dict(env, HOME=home, USERPROFILE=home, XDG_CONFIG_HOME=home)
    git(scratch, scoped, "init", "--quiet", "--template=", "--object-format=sha1")
    (scratch / ".git/objects/info/alternates").write_bytes(os.fsencode(objects) + b"\n")
    return scoped


def render(root, env, tag, base, candidate):
    if git_cliff(root, env, "--version").strip() != PIN:
        raise ReleaseError(f"Expected {PIN.decode()} from the verified archive.")
    # Cliff sees exactly the explicitly selected previous tag and candidate HEAD.
    git(root, env, "update-ref", f"refs/tags/{tag}", base)
    git(root, env, "update-ref", "HEAD", candidate)
    config = root / "cliff.toml"
    config.write_bytes(tracked(root, env, candidate, "cliff.toml")[1])

    def cliff(*args):
        return git_cliff(
            root,
            env,
            "--offline",
            "--no-exec",
            "--config",
            str(config),
            *args,
            f"{base}..{candidate}",
        )

    def bumped(*args):
        value = cliff("--bumped-version", *args).strip().decode("ascii")
        if not value.startswith("v"):
            raise ReleaseError("git-cliff returned a version without a v prefix.")
        parts(value[1:])
        return value

    next_tag = bumped()
    if next_tag == tag:
        next_tag = bumped("--bump", "patch")
    if parts(next_tag[1:]) <= parts(tag[1:]):
        raise ReleaseError("git-cliff did not increase the previous version.")
    body = cliff("--tag", next_tag, "--strip", "all").rstrip(b"\n")
    heading, *entries = body.split(b"\n")
    if heading != f"## {next_tag}".encode() or any(
        not line.startswith(b"- ") or not line[2:].strip() for line in entries
    ):
        raise ReleaseError("git-cliff did not render exactly one release section.")
    return next_tag, body + b"\n\n"


def version_at(file, data):
    if file == CLI:
        # Never execute source from the candidate or final commit.
        values = [
            node.value
            for node in ast.parse(data).body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "PROGRAM_VERSION"
                for target in node.targets
            )
        ]
        if len(values) != 1 or not isinstance(values[0], ast.Constant):
            raise ReleaseError(f"Expected one literal PROGRAM_VERSION in {CLI}.")
        version = values[0].value
    else:
        doc = tomllib.loads(data.decode("utf-8"))
        if file == PROJECT:
            package = doc["project"]
            if package["name"] != "github-downloader":
                raise ReleaseError(f"Unexpected project name in {PROJECT}.")
        else:
            packages = [
                item
                for item in doc["package"]
                if item.get("name") == "github-downloader"
            ]
            if len(packages) != 1 or packages[0].get("source") != {"virtual": "."}:
                raise ReleaseError(
                    f"Expected one github-downloader root package in {LOCK}."
                )
            package = packages[0]
        version = package["version"]
    parts(version)
    return version


def verify(root, env, candidate, final, bookkeeping, version, changelog):
    final = commit_id(root, env, final)
    bookkeeping = commit_id(root, env, bookkeeping)
    parents = (
        git(root, env, "rev-list", "--parents", "-n", "1", bookkeeping)
        .decode()
        .split()[1:]
    )
    if parents != [candidate]:
        raise ReleaseError(
            "Bookkeeping must be a direct, sole-parent child of the candidate."
        )
    if final != bookkeeping:
        parents = (
            git(root, env, "rev-list", "--parents", "-n", "1", final)
            .decode()
            .split()[1:]
        )
        if len(parents) != 2 or bookkeeping not in parents:
            raise ReleaseError(
                "Final SHA must be bookkeeping or a two-parent merge of it."
            )
        other = parents[parents.index(bookkeeping) ^ 1]
        # The other parent cannot bring any unplanned history, even if its tree
        # happens to match. The merge itself must leave the bookkeeping tree intact.
        if git(root, env, "merge-base", other, candidate).strip() != other.encode():
            raise ReleaseError("Final merge introduced history outside the candidate.")
        trees = [
            git(root, env, "rev-parse", f"{commit}^{{tree}}")
            for commit in (bookkeeping, final)
        ]
        if trees[0] != trees[1]:
            raise ReleaseError("Final merge changed the bookkeeping tree.")
    files = (CLI, PROJECT, LOCK, LOG)
    changed = git(
        root,
        env,
        "diff-tree",
        "--no-commit-id",
        "--name-only",
        "--no-renames",
        "--ignore-submodules=none",
        "-r",
        "-z",
        candidate,
        final,
    )
    if set(changed.split(b"\0")) - {b"", *(file.encode() for file in files)}:
        raise ReleaseError("Bookkeeping changed files outside the release metadata.")
    for file in files:
        old_mode, before = tracked(root, env, candidate, file)
        mode, after = tracked(root, env, final, file)
        if mode != old_mode:
            raise ReleaseError(f"Bookkeeping changed the file mode of {file}.")
        if file == LOG:
            if after != changelog:
                raise ReleaseError(
                    "Final CHANGELOG.md does not match the preview exactly."
                )
            continue
        old = version_at(file, before)
        if version_at(file, after) != version:
            raise ReleaseError(f"Final {file} version does not match {version}.")
        if old == version and before == after:
            continue
        # Compare whole blobs: a metadata path is not a license to hide edits.
        key = b"PROGRAM_VERSION" if file == CLI else b"version"
        if not any(
            match[2] == old.encode()
            and before[: match.start(2)] + version.encode() + before[match.end(2) :]
            == after
            for match in re.finditer(VERSION_LINE % key, before)
        ):
            raise ReleaseError(f"Bookkeeping changed more than the version in {file}.")
    # Constant parity does not establish the public --version behavior. Run
    # the exact final blob only after all tree and metadata checks pass.
    with TemporaryDirectory(prefix="release-version-") as temporary:
        scratch = Path(temporary)
        artifact = scratch / CLI
        artifact.write_bytes(tracked(root, env, final, CLI)[1])
        scoped = dict(
            env, HOME=temporary, USERPROFILE=temporary, XDG_CONFIG_HOME=temporary
        )
        output = probe_version(scratch, scoped, artifact)
        expected = f"{CLI} {version}".encode("ascii")
        if output not in (expected + b"\n", expected + b"\r\n"):
            raise ReleaseError(f"Final {CLI} --version did not print {CLI} {version}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument(
        "--git-cliff-archive",
        type=Path,
        required=True,
        help="Pinned git-cliff 2.14.2 aarch64-apple-darwin release archive",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("preview", "verify"):
        action = commands.add_parser(command)
        action.add_argument(
            "--previous-tag", required=True, help="Reachable vMAJOR.MINOR.PATCH tag"
        )
        action.add_argument(
            "--candidate",
            required=True,
            help="Full content commit SHA before release bookkeeping",
        )
        if command == "verify":
            action.add_argument(
                "--final", required=True, help="Full SHA of the committed release tree"
            )
            action.add_argument(
                "--bookkeeping",
                required=True,
                help="Explicit release-only commit SHA, excluded from the content range",
            )
            action.add_argument(
                "--trusted-local-artifact",
                action="store_true",
                required=True,
                help="Trusted local commits only: runs the final downloader with your permissions; scratch is not a sandbox",
            )
    args = parser.parse_args(argv)
    env = {
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_GRAFT_FILE": os.devnull,
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        if sys.platform != "darwin" or os.uname().machine != "arm64":
            raise ReleaseError("The release planner requires macOS arm64.")
        check_apple_git(env)
        source = args.repo.resolve()
        if git(source, env, "rev-parse", "--is-shallow-repository") != b"false\n":
            raise ReleaseError("Release history must not be shallow.")
        tag = args.previous_tag
        if not tag.startswith("v"):
            raise ReleaseError("Previous tag must be vMAJOR.MINOR.PATCH.")
        parts(tag[1:])
        try:
            base = (
                git(source, env, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
                .strip()
                .decode("ascii")
            )
        except ReleaseError:
            raise ReleaseError(
                f"Previous tag {tag} is missing or does not point to a commit."
            ) from None
        # Do not let an inherited TMPDIR choose where the verified tool runs.
        with TemporaryDirectory(
            prefix="release-plan-", dir="/private/tmp"
        ) as temporary:
            root = Path(temporary)
            stage_git_cliff(args.git_cliff_archive, root)
            result = plan(root, init_scratch(source, env, root), args, tag, base)
        print(json.dumps(result, indent=2))
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        SyntaxError,
        OSError,
        EOFError,
        tarfile.TarError,
        subprocess.TimeoutExpired,
    ) as error:
        print(f"release-plan: {error}", file=sys.stderr)
        return 1
    return 0


def plan(root, env, args, tag, base):
    candidate = commit_id(root, env, args.candidate)
    if base == candidate:
        raise ReleaseError("Release range is empty.")
    if git(root, env, "merge-base", base, candidate).strip() != base.encode():
        raise ReleaseError("Previous tag is not an ancestor of the candidate.")
    next_tag, section = render(root, env, tag, base, candidate)
    version = next_tag[1:]
    baseline = tracked(root, env, candidate, LOG)[1]
    if not baseline.startswith(HEADER) or re.search(
        rb"(?m)^## " + re.escape(next_tag.encode()) + rb"(?:\s|$)", baseline
    ):
        raise ReleaseError(
            "Candidate changelog is missing its stable header or already has the release section."
        )
    changelog = HEADER + section + baseline[len(HEADER) :]
    result = {
        "previous_tag": tag,
        "previous_commit": base,
        "candidate": candidate,
        "tag": next_tag,
        "version": version,
        "release_section": section.decode("utf-8"),
        "changelog": changelog.decode("utf-8"),
    }
    if args.command == "verify":
        verify(root, env, candidate, args.final, args.bookkeeping, version, changelog)
        result["final"] = args.final
    return result


if __name__ == "__main__":
    sys.exit(main())
