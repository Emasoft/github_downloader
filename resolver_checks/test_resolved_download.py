# SPDX-License-Identifier: MIT
"""Independent black-box coverage for the completed downloader."""

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from fixtures import ResolverFixture

SCRIPT = Path(__file__).resolve().parents[1] / "github_download.py"


class ResolvedDownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(
            prefix="resolver-integration-", dir=Path(__file__).parent
        )
        cls.fixture = ResolverFixture(cls.temporary.name)
        # Local test remotes are deliberate; do not enable this for arbitrary
        # repositories in production downloader code.
        cls.fixture.config.write_text(
            '[protocol "file"]\n\tallow = always\n', encoding="utf-8"
        )

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.output = Path(self.temporary.name) / self._testMethodName

    def invoke(self, paths, flags=(), success=True):
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--output",
                str(self.output),
                *flags,
                "--",
                self.fixture.url,
                *paths,
            ],
            env=self.fixture.env,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
            timeout=30,
        )
        report = result.stdout + result.stderr
        if success:
            self.assertEqual(result.returncode, 0, report)
        else:
            self.assertNotEqual(result.returncode, 0, report)
            self.assertNotIn("Traceback", report)
        return result

    def test_complete_folder_materializes_all_supported_references(self):
        self.invoke(["skills/demo"], flags=["--no-zip"])
        demo = self.output / "skills/demo"
        expected = self.fixture.expected_demo_files()
        actual = {
            path.relative_to(demo).as_posix(): path.read_bytes()
            for path in demo.rglob("*")
            if path.is_file()
        }
        self.assertEqual(actual, expected)
        self.assertFalse(any(path.is_symlink() for path in self.output.rglob("*")))
        self.assertFalse(any(path.name == ".git" for path in self.output.rglob("*")))
        if os.name != "nt":
            self.assertTrue((demo / "bin/run.sh").stat().st_mode & 0o111)
            self.assertTrue((demo / "vendor/bin/run.sh").stat().st_mode & 0o111)
        self.assertFalse(Path(str(self.output) + ".zip").exists())

    def test_nested_submodule_direct_file_path_uses_recorded_commits(self):
        path = "skills/demo/vendor/nested/leaf/leaf.txt"
        self.invoke([path], flags=["--no-zip"])
        self.assertEqual((self.output / path).read_bytes(), b"Pinned leaf payload\n")

    def test_directory_symlink_with_remaining_path(self):
        path = "skills/demo/dir_chain/inner.txt"
        self.invoke([path], flags=["--no-zip"])
        self.assertEqual(
            (self.output / path).read_bytes(), b"Shared directory payload\n"
        )

    def test_link_to_ancestor_is_allowed_when_suffix_makes_it_finite(self):
        path = "shared/root_up/skills/demo/data/self.txt"
        self.invoke([path], flags=["--no-zip"])
        self.assertEqual((self.output / path).read_bytes(), b"Local skill payload\n")

    def test_semantic_dotdot_follows_directory_link_first(self):
        path = "skills/demo/semantic_link"
        self.invoke([path], flags=["--no-zip"])
        self.assertEqual(
            (self.output / path).read_bytes(), b"Semantic dotdot payload\n"
        )

    def test_overlapping_requested_paths(self):
        self.invoke(
            ["skills/demo/data", "skills/demo/data/self.txt"], flags=["--no-zip"]
        )
        self.assertEqual(
            (self.output / "skills/demo/data/self.txt").read_bytes(),
            b"Local skill payload\n",
        )

    def test_default_zip_contains_actual_link_and_submodule_content(self):
        self.invoke(["skills/demo"])
        archive = Path(str(self.output) + ".zip")
        self.assertTrue(self.output.is_dir())
        self.assertTrue(archive.is_file())
        with zipfile.ZipFile(archive) as handle:
            self.assertIsNone(handle.testzip())
            files = {
                info.filename[
                    len(self.output.name) + len("/skills/demo/") :
                ]: handle.read(info)
                for info in handle.infolist()
                if not info.is_dir()
            }
            self.assertEqual(files, self.fixture.expected_demo_files())
            self.assertFalse(
                any(".git" in Path(info.filename).parts for info in handle.infolist())
            )

    def test_zip_only_overrides_no_zip_in_both_argument_orders(self):
        base = self.output
        for index, flags in enumerate(
            (["--no-zip", "--zip-only"], ["--zip-only", "--no-zip"])
        ):
            with self.subTest(flags=flags):
                self.output = base.with_name(base.name + str(index))
                self.invoke(["skills/demo/file_link"], flags=flags)
                self.assertFalse(self.output.exists())
                with zipfile.ZipFile(Path(str(self.output) + ".zip")) as handle:
                    self.assertIsNone(handle.testzip())
                    self.assertEqual(
                        handle.read(self.output.name + "/skills/demo/file_link"),
                        b"Shared root payload\n",
                    )

    def test_unsupported_or_unresolvable_references_fail(self):
        base = self.output
        for index, path in enumerate(
            (
                "bad/broken",
                "bad/absolute",
                "bad/outside",
                "bad/cycle-a",
                "bad/directory-loop",
                "bad/annex",
                "bad/unregistered",
            )
        ):
            with self.subTest(path=path):
                self.output = base.with_name(base.name + str(index))
                self.invoke([path], success=False)
                self.assertFalse(Path(str(self.output) + ".zip").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
