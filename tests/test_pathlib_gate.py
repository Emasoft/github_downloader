"""Exercise the local Ruff gate against real Git snapshots."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

GATE = Path(__file__).resolve().parents[1] / "scripts" / "pathlib_gate.py"
MANIFEST = "scripts/pathlib-baseline.json"
LEGACY = 'import os\nlegacy = os.path.join("a", "b")\n'
PATHLIB = 'from pathlib import Path\nlegacy = Path("a") / "b"\n'
# A hung fixture Git or gate subprocess must fail the test, never wedge the suite.
GATE_TIMEOUT = 120


def parse_json(text, label):
    """Parse a gate's JSON output, failing with the document when it is malformed."""
    try:
        return json.loads(text)
    except ValueError as error:
        raise AssertionError(f"{label} is not valid JSON: {error}\n{text}") from error


class PathlibGateTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.repo = Path(folder)
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
        }
        self.env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_AUTHOR_NAME="Fixture",
            GIT_AUTHOR_EMAIL="fixture@example.invalid",
            GIT_COMMITTER_NAME="Fixture",
            GIT_COMMITTER_EMAIL="fixture@example.invalid",
        )
        self.git("init", "-q", "-b", "main")

    def git(self, *args, env=None):
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            check=True,
            timeout=GATE_TIMEOUT,
        ).stdout.strip()

    def write(self, name, text, *, stage=True):
        target = self.repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        if stage:
            self.git("add", "--", name)

    def gate(self, *args, env=None, cwd=None):
        return subprocess.run(
            [sys.executable, str(GATE), *args],
            check=False,
            cwd=cwd or self.repo,
            env=self.env if env is None else env,
            capture_output=True,
            text=True,
            timeout=GATE_TIMEOUT,
        )

    def assert_status(self, expected, *args, **kwargs):
        result = self.gate(*args, **kwargs)
        self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
        return result

    def legacy_root(self, name="legacy.py", source=LEGACY):
        self.write(name, source)
        inventory = self.assert_status(0, "inventory").stdout
        self.write(MANIFEST, inventory)
        self.assert_status(0)
        self.git("commit", "-qm", "root with verified allowance")
        return self.git("rev-parse", "HEAD")

    def test_added_join_in_legacy_file_fails(self):
        prior = 'import os\nprior = os.path.dirname("a")\n'
        self.legacy_root(source=prior)
        self.write("legacy.py", prior + LEGACY.split("\n", 1)[1])
        result = self.assert_status(1)
        self.assertIn("PTH118", result.stderr)
        self.assertIn("parent allows 0", result.stderr)

    def test_shifting_legacy_line_passes(self):
        self.legacy_root(source=LEGACY.replace("legacy = ", 'legacy = "🐍"; legacy = '))
        self.write(
            "legacy.py",
            "\n# Shifts the finding without changing its expression.\n"
            + LEGACY.replace("legacy = ", 'legacy = "🐍"; legacy = '),
        )
        self.assert_status(0)

    def test_another_identical_violation_fails_even_with_noqa(self):
        self.legacy_root()
        self.write(
            "legacy.py",
            "# ruff: noqa\n"
            + LEGACY
            + 'another = os.path.join("a", "b")  # noqa: PTH118\n',
        )
        result = self.assert_status(1)
        self.assertIn("found 2, parent allows 1", result.stderr)

    def test_migration_passes_and_cannot_restore_previous_violation(self):
        self.legacy_root()
        self.write("legacy.py", PATHLIB)
        self.assert_status(0)
        self.git("commit", "-qm", "migrate to pathlib")
        self.assert_status(0, "--commit", "HEAD")
        self.write("legacy.py", LEGACY)
        self.assertIn("parent allows 0", self.assert_status(1).stderr)

    def test_unstaged_bytes_do_not_affect_decision(self):
        self.legacy_root()
        self.write("legacy.py", PATHLIB)
        self.write(
            "legacy.py", LEGACY + 'another = os.path.join("a", "b")\n', stage=False
        )
        self.assert_status(0)
        self.git("add", "--", "legacy.py")
        self.write("legacy.py", PATHLIB, stage=False)
        self.assert_status(1)

    def test_relative_alternate_index_from_subdirectory(self):
        self.legacy_root()
        subdir = self.repo / "subdir"
        subdir.mkdir()
        env = dict(self.env, GIT_INDEX_FILE=str(subdir / "alternate-index"))
        self.git("read-tree", "HEAD", env=env)
        self.write(
            "legacy.py", LEGACY + 'another = os.path.join("a", "b")\n', stage=False
        )
        self.git("add", "--", "legacy.py", env=env)
        self.assert_status(0)
        result = self.assert_status(
            1, cwd=subdir, env=dict(env, GIT_INDEX_FILE="alternate-index")
        )
        self.assertIn("found 2, parent allows 1", result.stderr)

    def test_rename_gets_no_allowance_with_rename_detection_enabled(self):
        self.legacy_root()
        self.git("config", "diff.renames", "true")
        name = "renamed file\nwith newline.py"
        self.git("mv", "--", "legacy.py", name)
        self.assertIn(repr(name), self.assert_status(1).stderr)
        self.git("commit", "-qm", "rename without approval")
        self.assertIn(
            "parent allows 0", self.assert_status(1, "--commit", "HEAD").stderr
        )

    def test_root_inventory_and_exact_manifest(self):
        self.write("legacy.py", LEGACY)
        self.assert_status(1)
        manifest = self.assert_status(0, "inventory").stdout
        self.assertFalse((self.repo / MANIFEST).exists())
        self.assertEqual(
            {
                "legacy.py": [
                    {"rule": "PTH118", "expression": "os.path.join", "count": 1}
                ]
            },
            parse_json(manifest, "gate inventory"),
        )
        self.write(MANIFEST, manifest, stage=False)
        self.assert_status(1)
        too_many = parse_json(manifest, "gate inventory")
        too_many["legacy.py"][0]["count"] = 2
        self.write(MANIFEST, json.dumps(too_many))
        self.assertIn("root snapshot allows 1", self.assert_status(1).stderr)
        self.write(MANIFEST, manifest)
        self.assert_status(0)
        self.git("commit", "-qm", "root")
        self.assert_status(0, "--commit", "HEAD")

    def test_clean_root_needs_no_manifest(self):
        self.write("clean.py", PATHLIB)
        self.assertEqual(
            {}, parse_json(self.assert_status(0, "inventory").stdout, "gate inventory")
        )
        self.assert_status(0)
        self.git("commit", "-qm", "clean root")
        self.assert_status(0, "--commit", "HEAD")

    def test_intent_to_add_is_not_a_staged_blob(self):
        self.write("legacy.py", LEGACY, stage=False)
        self.git("add", "-N", "--", "legacy.py")
        self.assert_status(0)
        self.assertEqual(
            {}, parse_json(self.assert_status(0, "inventory").stdout, "gate inventory")
        )

    def test_root_ceiling_cannot_be_raised_in_later_commit(self):
        self.legacy_root()
        two = LEGACY + 'another = os.path.join("a", "b")\n'
        self.write("legacy.py", two)
        self.write(MANIFEST, self.assert_status(0, "inventory").stdout)
        self.git("commit", "-qm", "unchecked inflated allowance")
        self.write("legacy.py", "\n" + two)
        self.assertIn("root manifest allows 1", self.assert_status(1).stderr)
        self.git("commit", "-qm", "move both findings")
        self.assertIn(
            "root manifest allows 1", self.assert_status(1, "--commit", "HEAD").stderr
        )

    def test_merge_uses_first_parent(self):
        root = self.legacy_root()
        self.git("branch", "keep", root)
        self.write("legacy.py", PATHLIB)
        self.git("commit", "-qm", "first parent migrates")
        first = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "keep")
        self.write("side.txt", "second parent retains legacy\n")
        self.git("commit", "-qm", "second parent keeps violation")
        second = self.git("rev-parse", "HEAD")
        merge = self.git(
            "commit-tree",
            f"{second}^{{tree}}",
            "-p",
            first,
            "-p",
            second,
            "-m",
            "merge",
        )
        self.assertIn(
            "parent allows 0", self.assert_status(1, "--commit", merge).stderr
        )

    def test_shallow_history_cannot_approve_its_own_manifest(self):
        self.legacy_root()
        self.write("legacy.py", "\n" + LEGACY)
        self.git("commit", "-qm", "shift legacy finding")
        self.assert_status(0, "--commit", "HEAD")
        clone = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.git(
            "clone", "-q", "--no-local", "--depth", "1", str(self.repo), str(clone)
        )
        for args in ((), ("--commit", "HEAD")):
            with self.subTest(args=args):
                result = self.assert_status(2, *args, cwd=clone)
                self.assertIn("full first-parent history is required", result.stderr)

    def test_invalid_python_is_not_clean(self):
        self.write("broken.py", "return 1\n")
        self.assertIn("invalid Python", self.assert_status(2).stderr)

    def test_missing_ruff_is_not_clean(self):
        self.assertIn(
            "Ruff not found on PATH",
            self.assert_status(2, env=dict(self.env, PATH="")).stderr,
        )

    def test_bad_ruff_json_is_not_clean(self):
        sys.path.insert(0, str(GATE.parent))
        self.addCleanup(sys.path.remove, str(GATE.parent))
        import pathlib_gate

        self.write("clean.py", PATHLIB)
        repo = type(
            "FixtureRepository",
            (),
            {"root": self.repo, "blob": lambda self, oid: PATHLIB.encode()},
        )()
        for output in (b"not json", b"{}", b"[null]"):
            with self.subTest(output=output), patch.object(pathlib_gate, "run") as run:
                run.return_value = subprocess.CompletedProcess(
                    ["ruff"], 0, stdout=output, stderr=b""
                )
                with self.assertRaisesRegex(
                    pathlib_gate.GateError, "invalid Ruff JSON diagnostics"
                ):
                    pathlib_gate.lint("ruff", repo, "clean.py", b"oid")


if __name__ == "__main__":
    unittest.main()
