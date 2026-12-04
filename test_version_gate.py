"""Focused integration checks for release preparation with git-cliff 2.14.2."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call

from scripts.version_gate import (
    CHANGELOG_HEADER,
    VersionGateError,
    _derive_version,
    prepare,
    read_project_version,
)

CONFIG = Path(__file__).with_name("cliff.toml")
TOML = b'[project]\r\nname = "example"\r\nversion = "0.1.0" # keep\r\n'


class VersionGateTest(unittest.TestCase):
    def test_root_and_consecutive_releases(self):
        with TemporaryDirectory() as directory:
            scratch = Path(directory)
            history = None
            parent = None
            for message, expected, description in (
                ("feat: initial release", "0.1.0", b"initial release"),
                ("fix(core): fix parsing", "0.1.1", b"fix parsing"),
                ("feat: add output", "0.2.0", b"add output"),
                ("docs: explain output", "0.2.1", b"explain output"),
                (
                    "fix: replace API\n\nBREAKING CHANGE: do not render this",
                    "1.0.0",
                    b"replace API",
                ),
            ):
                with self.subTest(version=expected):
                    # Even a staged version not matching the parent is not the bump base.
                    staged = TOML.replace(b"0.1.0", b"9.9.9")
                    toml, changelog = prepare(
                        message, parent, staged, history, CONFIG, scratch_dir=scratch
                    )
                    entry = (
                        f"## v{expected}\n- ".encode("ascii") + description + b"\n\n"
                    )
                    self.assertEqual(
                        toml, TOML.replace(b"0.1.0", expected.encode("ascii"))
                    )
                    self.assertEqual(read_project_version(toml), expected)
                    self.assertEqual(
                        changelog,
                        CHANGELOG_HEADER
                        + entry
                        + (history or b"")[len(CHANGELOG_HEADER) :],
                    )
                    parent, history = expected, changelog
            self.assertEqual(list(scratch.iterdir()), [])

    def test_breaking_from_seed(self):
        staged, changelog = prepare(
            "feat!: new API", "0.1.0", TOML, CHANGELOG_HEADER, CONFIG
        )
        self.assertEqual(read_project_version(staged), "1.0.0")
        self.assertEqual(changelog, CHANGELOG_HEADER + b"## v1.0.0\n- new API\n\n")

    def test_equal_bump_uses_patch_once(self):
        scratch = Mock()
        scratch.cliff.side_effect = [b"v0.1.0\n", b"v0.1.1\n"]
        self.assertEqual(_derive_version(scratch, "docs: example", "0.1.0"), "0.1.1")
        self.assertEqual(
            scratch.cliff.call_args_list,
            [
                call("docs: example", "--bumped-version"),
                call("docs: example", "--bump", "patch", "--bumped-version"),
            ],
        )

    def test_rejects_bad_tool_versions_and_sanitizes_errors(self):
        for outputs in ([b"v0.0.9\n"], [b"v0.1.0\n", b"v0.1.0\n"], [b"private value"]):
            with self.subTest(outputs=outputs):
                scratch = Mock()
                scratch.cliff.side_effect = outputs
                with self.assertRaises(VersionGateError) as error:
                    _derive_version(scratch, "docs: private value", "0.1.0")
                self.assertNotIn("private value", str(error.exception))
        with self.assertRaisesRegex(
            VersionGateError, "Commit summary must be Conventional Commits"
        ):
            prepare(
                "private value\n\nfix: not the first line", None, TOML, None, CONFIG
            )
