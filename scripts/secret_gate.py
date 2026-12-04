"""Local staged-secret gate: install once, then check [COMMIT_MSG_FILE].

Requires Python 3.13, Git with --no-lazy-fetch, and Bun 1.3.14 on PATH.
Use python3.13 or uv run --no-project --offline --python 3.13 python.
Install fetches secrets-shield-core v0.1.1 at its pinned commit, authenticates
every file against the committed SHA-256 manifest, and smoke-checks
clean text and a public test card number. Check never fetches or auto-installs.

Limits: 512 changed entries, 2 MiB per blob/message and 8 MiB total raw input
(including paths). Over-limit inputs block; Git links are not blobs and block.
Scan UTF-8 (with replacement) or BOM-marked UTF-16/32. This is a text-pattern
scan, not archive decompression or arbitrary binary/encoding detection.
"""

import codecs
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

CORE_REV = "73c9e997dca827ab2857f65a4cc3a55fbdfab110"
CORE_URL = "https://github.com/Emasoft/secrets-shield-core.git"
BUN_VERSION = b"1.3.14\n"
CACHE_NAME = f"secret-gate-core-{CORE_REV}"
PROBE = Path(__file__).resolve().with_name("secret_probe.ts")
MANIFEST = Path(__file__).resolve().with_name("secret_core_sha256.json")
MAX_ITEM = 2 * 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_ENTRIES = 512
OID = rb"(?:[0-9a-f]{40}|[0-9a-f]{64})"
DELTA = re.compile(
    rb":[0-7]{6} ([0-7]{6}) " + OID + rb" (" + OID + rb") ([ACMRT][0-9]{0,3})"
)


class GateError(Exception):
    """Fixed, safe diagnostic; never interpolate subprocess or user input."""


def bounded_output(argv, label, timeout, limit, *, cwd, env, data):
    # Drain incrementally: an oversized raw diff must not fill process memory.
    # Worker threads replace selectors, which ignore pipe events on Windows.
    # The reader buffers at most limit + 1 bytes; stdin closes after the
    # payload so the child sees EOF. Only pipes are used, never a shell.
    end = time.monotonic() + timeout
    child = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE if data else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )
    lock = threading.Lock()
    output = bytearray()
    state = {"overflow": False, "error": None, "active": 0}
    settled = threading.Event()

    def finish():
        with lock:
            state["active"] -= 1
            if not state["active"]:
                settled.set()

    def drain():
        try:
            while True:
                with lock:
                    room = limit + 1 - len(output)
                if room <= 0:
                    with lock:
                        state["overflow"] = True
                    return
                chunk = os.read(child.stdout.fileno(), min(65536, room))
                if not chunk:
                    return
                with lock:
                    output.extend(chunk)
                    if len(output) > limit:
                        state["overflow"] = True
                        return
        except (OSError, ValueError) as exc:
            with lock:
                state["error"] = exc
        finally:
            finish()

    def feed():
        # A broken pipe fails closed: the child stopped accepting input.
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(child.stdin.fileno(), view[:65536]) :]
            child.stdin.close()
        except (OSError, ValueError) as exc:
            with lock:
                state["error"] = exc
        finally:
            finish()

    workers = [threading.Thread(target=drain, daemon=True)]
    if child.stdin is not None:
        workers.append(threading.Thread(target=feed, daemon=True))
    with lock:
        state["active"] = len(workers)
    try:
        for worker in workers:
            worker.start()
        timed_out = False
        while not settled.is_set():
            with lock:
                overflow = state["overflow"]
            if overflow:
                break
            remaining = end - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            settled.wait(min(0.05, remaining))
        if timed_out:
            raise subprocess.TimeoutExpired(argv, timeout)
        with lock:
            error, overflow = state["error"], state["overflow"]
        if overflow:
            raise GateError(f"{label}: output exceeds {limit} bytes")
        if error is not None:
            raise error
        if child.wait(timeout=max(0.001, end - time.monotonic())):
            raise subprocess.CalledProcessError(child.returncode, argv)
        return bytes(output)
    finally:
        if child.poll() is None:
            child.kill()
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        for handle in (child.stdout, child.stdin):
            if handle is not None:
                try:
                    handle.close()
                except OSError:
                    pass
        # Bounded joins only: a descendant may hold the pipe open, so a
        # worker is never awaited without a deadline.
        for worker in workers:
            worker.join(1)


def run(argv, label, deadline, *, cwd=None, env=None, data=None, limit=MAX_TOTAL):
    try:
        timeout = min(deadline - time.monotonic(), 60)
        if timeout <= 0:
            raise subprocess.TimeoutExpired(argv, 0)
        return bounded_output(argv, label, timeout, limit, cwd=cwd, env=env, data=data)
    except FileNotFoundError:
        raise GateError(f"{label}: executable or directory unavailable") from None
    except subprocess.TimeoutExpired:
        raise GateError(f"{label}: timed out") from None
    except (OSError, subprocess.SubprocessError):
        raise GateError(f"{label}: failed") from None


def git(args, deadline, *, cwd=None, env=None, data=None, limit=MAX_TOTAL):
    if env is None:
        env = {**os.environ, "GIT_ALLOW_PROTOCOL": ""}
    return run(
        [
            "git",
            "--no-lazy-fetch",
            "--no-replace-objects",
            "--no-optional-locks",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "core.fsmonitor=false",
            *args,
        ],
        "Git",
        deadline,
        cwd=cwd,
        env=env,
        data=data,
        limit=limit,
    )


def isolated_env(*, fetch=False):
    # Do not let the parent repository index, Git config, Bun preloads, or
    # credential helpers leak into the dependency checkout/probe.
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": "https" if fetch else "",
        "BUN_BE_BUN": "1",
        "BUN_CRASH_REPORTER_DISABLE": "1",
    }


def git_dir(deadline):
    # Keep GIT_INDEX_FILE (including relative values) and the caller cwd.
    raw = git(["rev-parse", "--absolute-git-dir"], deadline)
    if not raw.endswith(b"\n") or b"\x00" in raw:
        raise GateError("invalid Git directory response")
    directory = Path(os.fsdecode(raw[:-1]))
    if not directory.is_absolute() or not directory.is_dir():
        raise GateError("invalid Git directory")
    return directory.resolve()


def nul_fields(data):
    if not data:
        return []
    if not data.endswith(b"\x00"):
        raise GateError("invalid NUL-delimited Git output")
    return data[:-1].split(b"\x00")


def rel_path(name):
    # Manifest keys are POSIX relative paths: never absolute, never a
    # backslash, NUL, empty, "." or ".." component, and never the .git dir.
    if not name or name.startswith("/") or "\\" in name or "\x00" in name:
        return False
    return all(part not in ("", ".", "..", ".git") for part in name.split("/"))


def pinned_manifest():
    # The committed SHA-256 manifest is generated from authenticated upstream
    # HTTPS content and replaces the SHA-1 Git object walk: hashing actual
    # worktree bytes rejects a stale, modified, extra or symlinked file without
    # trusting Git object IDs.
    try:
        with MANIFEST.open("rb") as handle:
            raw = handle.read(MAX_TOTAL + 1)
    except OSError:
        raise GateError("pinned detector manifest missing; run install") from None
    if len(raw) > MAX_TOTAL:
        raise GateError("pinned detector manifest too large")
    try:
        data = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise GateError("invalid pinned detector manifest") from None
    if not isinstance(data, dict) or set(data) != {"commit", "files"}:
        raise GateError("invalid pinned detector manifest")
    if data["commit"] != CORE_REV:
        raise GateError("pinned detector manifest revision mismatch")
    files = data["files"]
    if not isinstance(files, dict):
        raise GateError("invalid pinned detector manifest")
    expected = {}
    for name, digest in files.items():
        if (
            not isinstance(name, str)
            or not isinstance(digest, str)
            or not rel_path(name)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise GateError("invalid pinned detector manifest")
        expected[name] = digest
    return expected


def file_sha256(item):
    with item.open("rb") as handle:
        content = handle.read(MAX_ITEM + 1)
    if len(content) > MAX_ITEM:
        raise GateError("installed detector file exceeds 2 MiB")
    return hashlib.sha256(content).hexdigest()


def verify_core(core, deadline):
    if (
        core.is_symlink()
        or not core.is_dir()
        or (core / ".git").is_symlink()
        or not (core / ".git").is_dir()
    ):
        raise GateError("pinned detector missing or invalid; run install")
    env = isolated_env()
    if (
        git(["rev-parse", "--verify", "HEAD"], deadline, cwd=core, env=env)
        != CORE_REV.encode() + b"\n"
    ):
        raise GateError("installed detector revision mismatch")
    expected = pinned_manifest()

    def walk_error(exc):
        raise exc

    # Compare actual source bytes to the pinned SHA-256 manifest and reject
    # extra files (even ignored ones) that Bun might otherwise load.
    for directory, dirs, files in core.walk(on_error=walk_error):
        if directory == core:
            if ".git" not in dirs:
                raise GateError("detector Git directory disappeared")
            dirs.remove(".git")
        if any((directory / name).is_symlink() for name in dirs):
            raise GateError("unexpected installed detector symlink")
        for name in files:
            item = directory / name
            digest = expected.pop(item.relative_to(core).as_posix(), None)
            if digest is None or item.is_symlink() or not item.is_file():
                raise GateError("unexpected installed detector file")
            if file_sha256(item) != digest:
                raise GateError("installed detector file mismatch")
    if expected or not (core / "core" / "pipeline.ts").is_file():
        raise GateError("installed detector files missing")


def require_bun(deadline, cwd):
    if (
        run(["bun", "--version"], "Bun", deadline, cwd=cwd, env=isolated_env())
        != BUN_VERSION
    ):
        raise GateError("Bun 1.3.14 required")


def scan(core, texts, deadline):
    result = run(
        [
            "bun",
            f"--config={os.devnull}",
            "--no-install",
            "--no-env-file",
            "--tsconfig-override",
            str(core / "tsconfig.json"),
            str(PROBE),
            str(core / "core" / "pipeline.ts"),
        ],
        "detector",
        deadline,
        cwd=core,
        env=isolated_env(),
        data=json.dumps(texts, ensure_ascii=True).encode("ascii"),
    )
    if not re.fullmatch(rb"(?:0|[1-9][0-9]{0,14})\n", result):
        raise GateError("invalid detector response")
    return int(result)


def install(core, deadline):
    require_bun(deadline, core.parent)
    if core.exists() or core.is_symlink():
        verify_core(core, deadline)
        smoke(core, deadline)
        return
    # Publish only a verified checkout that passed the smoke check.
    with tempfile.TemporaryDirectory(prefix="secret-gate-", dir=core.parent) as scratch:
        checkout = Path(scratch)
        env = isolated_env(fetch=True)
        git(
            ["init", "--quiet", "--object-format=sha1", "--template="],
            deadline,
            cwd=checkout,
            env=env,
        )
        git(
            [
                "fetch",
                "--quiet",
                "--no-tags",
                "--no-recurse-submodules",
                "--depth=1",
                "--no-write-fetch-head",
                CORE_URL,
                CORE_REV,
            ],
            deadline,
            cwd=checkout,
            env=env,
        )
        env = isolated_env()
        git(
            ["checkout", "--quiet", "--detach", CORE_REV],
            deadline,
            cwd=checkout,
            env=env,
        )
        verify_core(checkout, deadline)
        smoke(checkout, deadline)
        checkout.rename(core)


def smoke(core, deadline):
    if (
        scan(core, ["ordinary text"], deadline) != 0
        or scan(
            core,
            ["public test card: " + " ".join(["4242"] * 4)],
            deadline,
        )
        != 1
    ):
        raise GateError("detector smoke check failed")


def decode(blob):
    if blob.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return blob.decode("utf-32", errors="replace")
    if blob.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return blob.decode("utf-16", errors="replace")
    return blob.decode("utf-8-sig", errors="replace")


def staged(deadline):
    # Raw cached diff carries the stage-0 destination OID, not a path lookup.
    # Do not detect renames/copies: their destination still appears as an add.
    raw = git(
        [
            "diff",
            "--cached",
            "--raw",
            "--no-abbrev",
            "-z",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--no-relative",
            "--ignore-submodules=none",
            "--ita-invisible-in-index",
            "--",
        ],
        deadline,
    )
    if len(raw) > MAX_TOTAL:
        raise GateError("staged change metadata exceeds 8 MiB")
    fields = iter(nul_fields(raw))
    for index, header in enumerate(fields, 1):
        if index > MAX_ENTRIES:
            raise GateError("more than 512 staged changes")
        name = next(fields, b"")
        if not name:
            raise GateError("missing path in staged change")
        if re.fullmatch(rb":[0-7]{6} 000000 " + OID + rb" 0{40}(?:0{24})? D", header):
            continue
        match = DELTA.fullmatch(header)
        if not match:
            raise GateError(
                "unsupported or malformed staged change (resolve conflicts first)"
            )
        mode, oid, status = match.groups()
        if status[:1] in (b"R", b"C"):
            name = next(fields, b"")
            if not name:
                raise GateError("missing destination in staged change")
        if mode not in (b"100644", b"100755", b"120000") or not oid.strip(b"0"):
            raise GateError("staged entry is not a supported blob (Git links block)")
        yield name, oid


def inputs(message, deadline):
    total = 0
    texts = []
    for name, oid in staged(deadline):
        ident = oid.decode("ascii")
        metadata = git(["cat-file", "--batch-check"], deadline, data=oid + b"\n")
        size_text = re.fullmatch(oid + rb" blob ([0-9]{1,20})\n", metadata)
        if not size_text:
            raise GateError("staged object missing or not a blob")
        size = int(size_text[1])
        total += len(name) + size
        if size > MAX_ITEM or total > MAX_TOTAL:
            raise GateError("staged scan exceeds 2 MiB per item or 8 MiB total")
        data = git(["cat-file", "blob", ident], deadline)
        if len(data) != size:
            raise GateError("staged blob size mismatch")
        # Scan the path, too, but never print it; it may itself hold a token.
        texts.extend((name.decode("utf-8", errors="replace"), decode(data)))
    if message is not None:
        if not message.is_file():
            raise GateError("commit message is not a regular file")
        with message.open("rb") as handle:
            data = handle.read(min(MAX_ITEM, MAX_TOTAL - total) + 1)
        if len(data) > MAX_ITEM or total + len(data) > MAX_TOTAL:
            raise GateError("commit message exceeds 2 MiB per item or 8 MiB total")
        texts.append(decode(data))
    return texts


def main(args):
    # Reject bad argv without argparse echoing an arbitrary argument or path.
    usage = "usage: python3 scripts/secret_gate.py install | check [COMMIT_MSG_FILE]"
    if args in (["--help"], ["-h"]):
        print(usage)
        return 0
    if args != ["install"] and not (len(args) in (1, 2) and args[0] == "check"):
        print(usage, file=sys.stderr)
        return 2
    deadline = time.monotonic() + (120 if args[0] == "install" else 60)
    try:
        core = git_dir(deadline) / CACHE_NAME
        if args == ["install"]:
            install(core, deadline)
            print("secret gate: pinned detector installed")
            return 0
        verify_core(core, deadline)
        require_bun(deadline, core)
        message = Path(args[1]) if len(args) == 2 else None
        count = scan(core, inputs(message, deadline), deadline)
    except GateError as exc:
        print(f"secret gate: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyboardInterrupt):
        print("secret gate: local input or filesystem error", file=sys.stderr)
        return 2
    if count:
        print(f"secret gate: {count} finding(s); commit blocked", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
