"""Check or update the downloader CLI sections embedded in its documentation."""

import argparse
import os
import runpy
import shlex
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = "README.md"
TARGETS = (README, ".claude/skills/exporting-github-files/SKILL.md")
BEGIN = b"<!-- BEGIN GENERATED CLI HELP -->"
END = b"<!-- END GENERATED CLI HELP -->"
QUICK_BEGIN = b"<!-- BEGIN GENERATED QUICK START -->"
QUICK_END = b"<!-- END GENERATED QUICK START -->"


def canonical_help(root):
    env = os.environ.copy()
    env.pop("FORCE_COLOR", None)  # Can override NO_COLOR in Python 3.13.
    env.update(
        COLUMNS="100",
        LC_ALL="C",
        LANG="C",
        LANGUAGE="C",
        NO_COLOR="1",
        PYTHON_COLORS="0",
        PYTHONIOENCODING="utf-8",
        TERM="dumb",
    )
    result = subprocess.run(
        [sys.executable, "-B", str(root / "github_download.py"), "--help"],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        encoding="utf-8",  # Text mode translates subprocess newlines only.
    )
    return result.stdout.encode("utf-8")


def quick_start(root):
    downloader = runpy.run_path(str(root / "github_download.py"))
    downloader["validate_cli_examples"]()
    _, (url, *args) = downloader["CLI_EXAMPLES"][0]
    if url != downloader["CLI_EXAMPLE_URL"]:
        raise ValueError("first CLI example must start with the example URL")
    # Use the checkout itself as the source, so no remote or placeholder is needed.
    command = shlex.join(
        ("uv", "run", "--locked", "python", "github_download.py", ".", *args)
    )
    return f"```bash\n{command}\n```\n".encode()


def replacement(document, block, *, begin=BEGIN, end=END):
    """Replace only the bytes between the two whole-line markers."""
    begins = []
    ends = []
    offset = 0
    for line in document.splitlines(keepends=True):
        marker = line.rstrip(b"\r\n")
        ending = line[len(marker) :]
        if marker == begin:
            begins.append((offset + len(line), ending))
        elif marker == end:
            ends.append((offset, ending))
        offset += len(line)

    if len(begins) != 1 or len(ends) != 1 or begins[0][0] > ends[0][0]:
        raise ValueError(
            f"expected exactly one ordered {begin.decode()} / {end.decode()} pair"
            " on separate lines"
        )
    start, begin_ending = begins[0]
    stop, end_ending = ends[0]
    if begin_ending not in (b"\n", b"\r\n") or end_ending not in (
        b"",
        b"\n",
        b"\r\n",
    ):
        raise ValueError("expected LF or CRLF marker line endings")
    return document[:start] + block.replace(b"\n", begin_ending) + document[stop:]


def write_changes(changes):
    staged = {}
    replaced = []
    phase = "stage"
    relative = "documents"
    status = 0
    try:
        # Stage every change before touching either document. Each replacement
        # is atomic on its own, but the pair is not a filesystem transaction.
        for relative, target, updated, mode in changes:
            with tempfile.NamedTemporaryFile(
                dir=target.parent, prefix=f".{target.name}.", delete=False
            ) as stream:
                temporary = Path(stream.name)
                descriptor = stream.fileno()
                try:
                    identity = os.fstat(descriptor)
                except (OSError, KeyboardInterrupt):
                    print(
                        f"{relative}: cannot verify temporary ownership; "
                        f"left in place: {temporary}",
                        file=sys.stderr,
                    )
                    raise
                staged[relative] = (target, temporary, identity)
                stream.write(updated)
            temporary.chmod(mode)
        phase = "replace"
        for relative, (target, temporary, _) in tuple(staged.items()):
            temporary.replace(target)
            replaced.append(relative)
            del staged[relative]
    except (OSError, KeyboardInterrupt) as exc:
        detail = "interrupted" if isinstance(exc, KeyboardInterrupt) else str(exc)
        print(f"{relative}: {phase} failed: {detail}", file=sys.stderr)
        if phase == "replace" and relative in staged and relative not in replaced:
            # The rename can finish before Python records the replacement.
            target, _, identity = staged[relative]
            try:
                if os.path.samestat(identity, target.lstat()):
                    replaced.append(relative)
                    del staged[relative]
            except FileNotFoundError:
                pass
            except OSError as verify_error:
                print(
                    f"{relative}: replacement unverified: {verify_error}",
                    file=sys.stderr,
                )
        for name in replaced:
            print(f"Already replaced: {name}", file=sys.stderr)
        status = 130 if isinstance(exc, KeyboardInterrupt) else 1
    finally:
        for relative, (_, temporary, identity) in staged.items():
            try:
                # This detects a reused name, but portable unlink is not atomic
                # with lstat: a concurrent rename can still win that race.
                if os.path.samestat(identity, temporary.lstat()):
                    temporary.unlink(missing_ok=True)
                else:
                    print(
                        f"{relative}: cannot verify temporary ownership; "
                        f"left in place: {temporary}",
                        file=sys.stderr,
                    )
                    status = status or 1
            except FileNotFoundError:
                pass
            except OSError as exc:
                print(f"{relative}: temporary cleanup failed: {exc}", file=sys.stderr)
                status = status or 1
    return status


def sync(root, *, write):
    try:
        help_text = canonical_help(root)
        quick_block = quick_start(root)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"CLI documentation inputs: {exc}", file=sys.stderr)
        return 1
    # The closing fence needs its own line even if help has no final newline.
    if help_text and not help_text.endswith(b"\n"):
        help_text += b"\n"
    block = b"```text\n" + help_text + b"```\n"

    changes = []
    invalid = False
    for relative in TARGETS:
        target = root / relative
        try:
            mode = target.lstat().st_mode
            if not stat.S_ISREG(mode):
                raise ValueError("expected a regular file")
            original = target.read_bytes()
            updated = replacement(original, block)
            if relative == README:
                # Reject nested markers instead of letting one replacement erase
                # the other block, leaving a document that fails the next check.
                quick_first = replacement(
                    original, quick_block, begin=QUICK_BEGIN, end=QUICK_END
                )
                updated = replacement(
                    updated, quick_block, begin=QUICK_BEGIN, end=QUICK_END
                )
                if updated != replacement(quick_first, block):
                    raise ValueError(
                        "generated CLI help and Quick start markers overlap"
                    )
        except (OSError, ValueError) as exc:
            print(f"{relative}: {exc}", file=sys.stderr)
            invalid = True
            continue
        if updated != original:
            changes.append((relative, target, updated, stat.S_IMODE(mode)))

    if invalid:
        return 1
    if write:
        return write_changes(changes)
    for relative, _, _, _ in changes:
        print(
            f"{relative}: generated CLI documentation is out of date", file=sys.stderr
        )
    return int(bool(changes))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--write", action="count", default=0, help="update stale help blocks"
    )
    modes.add_argument(
        "--check", action="count", default=0, help="check without writing"
    )
    args = parser.parse_args(argv)
    if args.write + args.check != 1:
        parser.error("specify exactly one of --write or --check")
    return sync(ROOT, write=bool(args.write))


if __name__ == "__main__":
    sys.exit(main())
