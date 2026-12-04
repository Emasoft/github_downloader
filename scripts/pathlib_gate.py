"""Ratchet Ruff PTH diagnostics in the staged index or a commit.

Use `inventory [--commit REV]` to print the complete snapshot allowance.
Only a root snapshot may introduce that allowance; later checks read it
from the first-parent root, never from the working tree or a later commit.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path, PurePosixPath

MANIFEST = "scripts/pathlib-baseline.json"
PYTHON_SUFFIXES = {".py", ".pyi", ".pyw"}
FILE_MODES = {b"100644", b"100755"}
RULE = re.compile(r"PTH[0-9]{3}")
type Fingerprint = tuple[str, str]
type Findings = dict[str, Counter[Fingerprint]]
type Blobs = dict[str, bytes | None]


class GateError(Exception):
    """The snapshot could not be checked safely."""


def run(argv, *, cwd=None, env=None, data=None):
    try:
        return subprocess.run(
            argv,
            check=False,
            cwd=cwd,
            env=env,
            input=data,
            capture_output=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        # Fixed message on purpose: a timeout must never echo argv or command
        # bytes (they may carry paths or credentials) into the raised error.
        raise GateError("external command timed out") from None


def require_success(result):
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()
        raise GateError(f"{result.args[0]} exited {result.returncode}: {detail}")
    return result.stdout


class Repository:
    def __init__(self):
        root = require_success(run(["git", "rev-parse", "--show-toplevel"]))
        self.root = Path(os.fsdecode(root.removesuffix(b"\n")))
        self.env = os.environ.copy()
        # Git normally interprets a caller-supplied relative index from its
        # invocation directory. Keep that meaning when running at the root.
        if self.env.get("GIT_INDEX_FILE"):
            self.env["GIT_INDEX_FILE"] = str(Path.cwd() / self.env["GIT_INDEX_FILE"])

    def git(self, *args, data=None):
        return require_success(self._git(*args, data=data))

    def _git(self, *args, data=None):
        return run(
            ["git", "--no-replace-objects", *args],
            cwd=self.root,
            env=self.env,
            data=data,
        )

    def head(self):
        result = self._git("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        if result.returncode == 1 and not result.stderr:
            ref = self.git("symbolic-ref", "-q", "HEAD").rstrip(b"\n")
            exists = self._git("show-ref", "--exists", os.fsdecode(ref))
            if (
                exists.returncode == 2
            ):  # Git distinguishes absent refs from lookup errors.
                return None
        return require_success(result).strip().decode("ascii")

    def commit(self, revision):
        return (
            self.git(
                "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}"
            )
            .strip()
            .decode("ascii")
        )

    def first_parent(self, commit):
        parents = (
            self.git("rev-list", "--parents", "-1", commit).decode("ascii").split()
        )
        return parents[1] if len(parents) > 1 else None

    def root_commit(self, commit):
        roots = (
            self.git("rev-list", "--first-parent", "--max-parents=0", commit)
            .decode()
            .split()
        )
        if len(roots) != 1:
            raise GateError("could not find a unique first-parent root")
        return roots[0]

    def changed(self, base, candidate):
        args = [
            "diff",
            "--name-only",
            "-z",
            "--no-renames",
            "--no-relative",
            "--no-ext-diff",
        ]
        if candidate is None:
            args += ["--cached", "--ita-invisible-in-index"]
            if base is not None:
                args.append(base)
        else:
            if base is None:
                base = (
                    self.git("hash-object", "-t", "tree", "--stdin", data=b"")
                    .strip()
                    .decode()
                )
            args += [base, candidate]
        return {
            os.fsdecode(name) for name in self.git(*args, "--").split(b"\0") if name
        }

    def blobs(self, commit) -> Blobs:
        if commit is None:
            records = self.git("ls-files", "--stage", "--full-name", "-z")
        else:
            records = self.git("ls-tree", "--full-tree", "-r", "-z", commit)
        result = {}
        for entry in records.split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            if commit is None:
                mode, oid, stage = metadata.split()
                if stage != b"0":
                    raise GateError(f"unmerged index entry: {os.fsdecode(name)!r}")
            else:
                mode, _, oid = metadata.split()
            if mode in FILE_MODES or name == MANIFEST.encode():
                result[os.fsdecode(name)] = oid if mode in FILE_MODES else None
        return result

    def blob(self, oid):
        return self.git("cat-file", "blob", oid.decode("ascii"))


def python_file(name):
    return PurePosixPath(name).suffix in PYTHON_SUFFIXES


def source_expression(source, item):
    # Ruff columns are one-based Unicode character positions, not byte offsets.
    positions = []
    for key in ("location", "end_location"):
        row, column = (item[key][axis] for axis in ("row", "column"))
        if type(row) is not int or type(column) is not int:
            raise ValueError("non-integer Ruff location")
        if not (1 <= row <= len(source) and 1 <= column <= len(source[row - 1]) + 1):
            raise ValueError("Ruff location outside source")
        positions.append((row - 1, column - 1))
    (first, start), (last, end) = positions
    if (first, start) >= (last, end):
        raise ValueError("empty or reversed Ruff source span")
    if first == last:
        return source[first][start:end]
    return "\n".join(
        [source[first][start:], *source[first + 1 : last], source[last][:end]]
    )


def lint(ruff, repo, name, oid) -> Counter[Fingerprint]:
    data = repo.blob(oid)
    # Ruff does not flag every Python compile-time error (e.g. top-level return).
    try:
        compile(data, name, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as exc:
        raise GateError(f"{name!r}: invalid Python: {exc}") from exc
    result = run(
        [
            ruff,
            "check",
            "--isolated",
            "--select",
            "PTH",
            "--target-version",
            "py313",
            "--stdin-filename",
            name,
            "--ignore-noqa",
            "--no-cache",
            "--output-format",
            "json",
            "-",
        ],
        cwd=repo.root,
        data=data,
    )
    if result.returncode not in (0, 1):
        require_success(result)
    try:
        items = json.loads(result.stdout)
        if not isinstance(items, list) or bool(items) != (result.returncode == 1):
            raise ValueError(
                "expected a diagnostic list consistent with the exit status"
            )
        source = re.split(r"\r\n|\n|\r", data.decode("utf-8-sig"))
        findings = Counter()
        for item in items:
            code = item["code"]
            if not isinstance(code, str) or not RULE.fullmatch(code):
                raise ValueError(f"unexpected Ruff diagnostic: {code!r}")
            findings[code, source_expression(source, item)] += 1
    except (KeyError, TypeError, ValueError) as exc:
        raise GateError(f"{name!r}: invalid Ruff JSON diagnostics: {exc}") from exc
    return findings


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def allowance(repo, blobs) -> Findings:
    if MANIFEST not in blobs:
        return {}
    if blobs[MANIFEST] is None:
        raise GateError(f"{MANIFEST} must be a regular Git blob")
    try:
        records = json.loads(repo.blob(blobs[MANIFEST]), object_pairs_hook=unique_keys)
        if not isinstance(records, dict) or not records:
            raise ValueError("omit the manifest when there are no PTH findings")
        result = {}
        for name, entries in records.items():
            posix = PurePosixPath(name)
            if (
                not python_file(name)
                or posix.is_absolute()
                or ".." in posix.parts
                or str(posix) != name
                or not isinstance(entries, list)
                or not entries
            ):
                raise ValueError(f"invalid manifest file entry {name!r}")
            counts = Counter()
            for entry in entries:
                if not isinstance(entry, dict) or entry.keys() != {
                    "rule",
                    "expression",
                    "count",
                }:
                    raise ValueError(f"invalid diagnostic entry for {name!r}")
                code, expression, count = (
                    entry["rule"],
                    entry["expression"],
                    entry["count"],
                )
                if (
                    not isinstance(code, str)
                    or not RULE.fullmatch(code)
                    or not isinstance(expression, str)
                    or not expression
                    or type(count) is not int
                    or count < 1
                    or (code, expression) in counts
                ):
                    raise ValueError(f"invalid or duplicate fingerprint for {name!r}")
                counts[code, expression] = count
            result[name] = counts
        return result
    except (TypeError, ValueError) as exc:
        raise GateError(f"invalid {MANIFEST}: {exc}") from exc


def inventory_json(findings):
    return json.dumps(
        {
            name: [
                {"rule": code, "expression": expression, "count": count}
                for (code, expression), count in sorted(counts.items())
            ]
            for name, counts in sorted(findings.items())
        },
        indent=2,
    )


def differences(name, actual, allowed, label):
    for (code, expression), count in sorted(actual.items()):
        ceiling = allowed[code, expression]
        if count > ceiling:
            yield f"{name!r}: {code} {expression!r}: found {count}, {label} allows {ceiling}"


def check(repo, ruff, revision, inventory):
    candidate = repo.commit(revision) if revision is not None else None
    blobs = repo.blobs(candidate)
    if inventory:
        if candidate is None:
            # Intent-to-add paths have an empty stage-0 placeholder, not staged bytes.
            empty = (
                repo.git("hash-object", "-t", "tree", "--stdin", data=b"")
                .strip()
                .decode()
            )
            names = repo.changed(empty, None)
        else:
            names = blobs
        counts = {
            name: findings
            for name in sorted(names)
            if python_file(name)
            and (oid := blobs.get(name)) is not None
            and (findings := lint(ruff, repo, name, oid))
        }
        print(inventory_json(counts))
        return 0

    if repo.git("rev-parse", "--is-shallow-repository").strip() == b"true":
        raise GateError(
            "full first-parent history is required for baseline verification"
        )
    base = repo.first_parent(candidate) if candidate is not None else repo.head()
    names = repo.changed(base, candidate)
    current = {
        name: lint(ruff, repo, name, oid)
        for name in sorted(names)
        if python_file(name) and (oid := blobs.get(name)) is not None
    }
    errors = []
    if base is None:
        approved = allowance(
            repo, {name: blobs[name] for name in blobs if name in names}
        )
        for name in sorted(current.keys() | approved.keys()):
            found, expected = (
                current.get(name, Counter()),
                approved.get(name, Counter()),
            )
            errors.extend(differences(name, found, expected, "root manifest"))
            errors.extend(differences(name, expected, found, "root snapshot"))
        if errors:
            errors.append(
                f"Root findings must exactly match {MANIFEST}; use inventory to review them."
            )
    else:
        approved = allowance(repo, repo.blobs(repo.root_commit(base)))
        previous = repo.blobs(base)
        for name, findings in current.items():
            # Baseline capacity never transfers to another path or back from a migration.
            oid = previous.get(name)
            old = lint(ruff, repo, name, oid) if oid is not None else Counter()
            errors.extend(differences(name, findings, old, "parent"))
            errors.extend(
                differences(
                    name, findings, approved.get(name, Counter()), "root manifest"
                )
            )
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", nargs="?", choices=("check", "inventory"), default="check"
    )
    parser.add_argument(
        "--commit", metavar="REV", help="read this commit instead of the staged index"
    )
    args = parser.parse_args()
    try:
        ruff = shutil.which("ruff")
        if ruff is None:
            raise GateError(
                "Ruff not found on PATH; run the gate in the pinned uv environment"
            )
        return check(Repository(), ruff, args.commit, args.mode == "inventory")
    except (GateError, OSError) as exc:
        print(f"pathlib gate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
