# SPDX-License-Identifier: MIT
"""Regression and portability checks for the exact standalone downloader."""

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import github_download as downloader

SCRIPT = Path(__file__).with_name("github_download.py").resolve()
# Every fixture Git process gets a bound: a hung Git must fail the test
# instead of wedging the suite.
GIT_TIMEOUT = 300


class DownloadRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(
            prefix="export-regression-", dir=SCRIPT.parent
        )
        cls.work = Path(cls.temporary.name)
        cls.source = cls.work / "source"
        cls.source.mkdir()
        cls.configuration = cls.work / "isolated.gitconfig"
        cls.configuration.write_text("", encoding="utf-8")
        cls.environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "GH_", "GITHUB_"))
        }
        cls.environment.update(
            GIT_CONFIG_GLOBAL=str(cls.configuration),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GH_CONFIG_DIR=str(cls.work / "gh-config"),
            GH_NO_UPDATE_NOTIFIER="1",
        )
        cls.git("init", "-b", "main")
        cls.git("config", "user.name", "Export Test")
        cls.git("config", "user.email", "test@example.invalid")
        cls.git("config", "commit.gpgsign", "false")
        cls.git("config", "uploadpack.allowFilter", "true")
        cls.git("config", "uploadpack.allowAnySHA1InWant", "true")
        cls.contents = {
            "README.md": b"Root readme\n",
            "skill/normal.txt": b"First version\n",
            "skill/large.bin": bytes(range(256)) * 100,
            "skill/.hidden": b"Hidden data\n",
            "skill/.gitignore": b"ignored.txt\n",
            "skill/.gitattributes": b"exported.txt export-ignore\nsecret.txt filter=unavailable-filter\n",
            "skill/ignored.txt": b"Tracked despite gitignore\n",
            "skill/exported.txt": b"Included despite export-ignore\n",
            "skill/literal[one]/a*b?.txt": b"Literal name\n",
            "skill/文 章.txt": b"Unicode\n",
            "skill/ spaced .txt ": b"Spaces are significant\n",
            "--setup-git": b"This is an ordinary tracked filename\n",
        }
        for name, data in cls.contents.items():
            path = cls.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (cls.source / "skill/file-link").symlink_to("normal.txt")
        cls.git("add", "--force", ".")
        cls.git("commit", "-m", "First version")
        cls.git("tag", "v1")
        (cls.source / "skill/normal.txt").write_bytes(b"Main version\n")
        cls.git("add", ".")
        cls.git("commit", "-m", "Main version")
        cls.git("switch", "-c", "feature")
        (cls.source / "skill/normal.txt").write_bytes(b"Feature version\n")
        cls.git("add", ".")
        cls.git("commit", "-m", "Feature version")
        cls.git("switch", "-c", "custom-filter")
        (cls.source / "skill/secret.txt").write_bytes(b"Not automatically decoded\n")
        cls.git("add", ".")
        cls.git("commit", "-m", "Custom filter requirement")
        cls.git("switch", "-c", "annex-pointer")
        (cls.source / "annex-file").write_bytes(
            b"/annex/objects/SHA256E-s1--" + b"a" * 64 + b"\n"
        )
        cls.git("add", ".")
        cls.git("commit", "-m", "Unavailable annex payload")
        cls.git("switch", "main")

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @classmethod
    def git(cls, *arguments):
        return subprocess.run(
            ["git", *arguments],
            cwd=cls.source,
            env=cls.environment,
            check=True,
            capture_output=True,
            timeout=GIT_TIMEOUT,
        ).stdout

    def setUp(self):
        self.destination = self.work / self._testMethodName

    def invoke(self, paths, flags=(), success=True, url=None, environment=None):
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--output",
                str(self.destination),
                *flags,
                "--",
                url or self.source.as_uri(),
                *paths,
            ],
            env=environment or self.environment,
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        return result

    def test_literal_names_binary_hidden_and_tracked_ignore_rules(self):
        self.invoke(["skill"], flags=["--no-zip"])
        expected = {
            name: data
            for name, data in self.contents.items()
            if name.startswith("skill/")
        }
        expected["skill/normal.txt"] = b"Main version\n"
        expected["skill/file-link"] = b"Main version\n"
        actual = {
            file.relative_to(self.destination).as_posix(): file.read_bytes()
            for file in self.destination.rglob("*")
            if file.is_file()
        }
        self.assertEqual(actual, expected)
        self.assertFalse(any(file.is_symlink() for file in self.destination.rglob("*")))

    def test_branch_and_tag(self):
        original_destination = self.destination
        for branch, content in (
            ("feature", b"Feature version\n"),
            ("v1", b"First version\n"),
        ):
            with self.subTest(branch=branch):
                self.destination = original_destination.with_name(
                    original_destination.name + branch
                )
                self.invoke(
                    ["skill/normal.txt"], flags=["--branch", branch, "--no-zip"]
                )
                self.assertEqual(
                    (self.destination / "skill/normal.txt").read_bytes(), content
                )

    def test_missing_path_never_publishes_partial_output(self):
        self.invoke(["skill/normal.txt", "missing"], success=False)
        self.assertFalse(self.destination.exists())
        self.assertFalse(
            self.destination.with_name(self.destination.name + ".zip").exists()
        )

    def test_custom_filter_is_reported_instead_of_exporting_raw_content(self):
        result = self.invoke(
            ["skill"], flags=["--branch", "custom-filter"], success=False
        )
        self.assertIn("unavailable-filter", result.stderr)
        self.assertFalse(self.destination.exists())

    def test_root_selection_and_default_zip(self):
        self.invoke(["."])
        archive_path = self.destination.with_name(self.destination.name + ".zip")
        self.assertEqual(
            (self.destination / "README.md").read_bytes(), b"Root readme\n"
        )
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                archive.read(self.destination.name + "/skill/large.bin"),
                bytes(range(256)) * 100,
            )

    def test_annex_pointer_without_attributes_is_reported(self):
        result = self.invoke(
            ["annex-file"], flags=["--branch", "annex-pointer"], success=False
        )
        self.assertIn("git-annex pointer", result.stderr)
        self.assertFalse(self.destination.exists())

    def test_literal_setup_option_filename_after_separator(self):
        self.invoke(["--setup-git"], flags=["--no-zip"])
        self.assertEqual(
            (self.destination / "--setup-git").read_bytes(),
            self.contents["--setup-git"],
        )

    def test_existing_destination_is_unchanged(self):
        self.destination.mkdir()
        sentinel = self.destination / "sentinel"
        sentinel.write_bytes(b"Keep me\n")
        self.invoke(["skill"], success=False)
        self.assertEqual(sentinel.read_bytes(), b"Keep me\n")

    def test_existing_zip_is_preserved_and_new_archive_gets_suffix(self):
        archive_path = self.destination.with_name(self.destination.name + ".zip")
        archive_path.write_bytes(b"Existing archive\n")
        result = self.invoke(["skill/normal.txt"])
        self.assertEqual(archive_path.read_bytes(), b"Existing archive\n")
        expected = b"Main version\n"
        self.assertEqual((self.destination / "skill/normal.txt").read_bytes(), expected)
        suffixed = self.destination.with_name(self.destination.name + "-1.zip")
        with zipfile.ZipFile(suffixed) as archive:
            self.assertEqual(
                archive.read(self.destination.name + "/skill/normal.txt"), expected
            )
            self.assertIsNone(archive.testzip())
        self.assertIn(suffixed.name, result.stdout)

    def test_no_zip_does_not_replace_an_existing_archive(self):
        archive_path = self.destination.with_name(self.destination.name + ".zip")
        archive_path.write_bytes(b"Existing archive\n")
        self.invoke(["skill/normal.txt"], flags=["--no-zip"])
        self.assertEqual(archive_path.read_bytes(), b"Existing archive\n")

    def test_gh_default_port_normalization_without_external_network(self):
        url = "https://github.com/example/regression.git"
        configuration = self.work / "rewrite.gitconfig"
        subprocess.run(
            [
                "git",
                "config",
                "--file",
                str(configuration),
                f"url.{self.source.as_uri()}.insteadOf",
                url,
            ],
            check=True,
            env=self.environment,
            timeout=GIT_TIMEOUT,
        )
        environment = dict(self.environment, GIT_CONFIG_GLOBAL=str(configuration))
        self.invoke(
            ["skill/normal.txt"],
            flags=["--use-gh", "--no-zip"],
            url="https://github.com:443/example/regression.git",
            environment=environment,
        )
        self.assertEqual(
            (self.destination / "skill/normal.txt").read_bytes(), b"Main version\n"
        )

    def test_symlinks_work_when_git_symlink_checkout_is_disabled(self):
        environment = dict(
            self.environment,
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="core.symlinks",
            GIT_CONFIG_VALUE_0="false",
        )
        self.invoke(["skill/file-link"], flags=["--no-zip"], environment=environment)
        self.assertEqual(
            (self.destination / "skill/file-link").read_bytes(), b"Main version\n"
        )
        self.assertFalse((self.destination / "skill/file-link").is_symlink())

    def test_windows_names_rejected_without_changing_posix_names(self):
        for name in (
            "a\\..\\outside",
            "C:relative",
            "\\rooted",
            "name:stream",
            "NUL",
            "CON.txt",
            "COM1",
            "trailing.",
            "trailing ",
            "a?b",
            "a*b",
            "control\x01",
        ):
            with self.subTest(name=name), self.assertRaises(downloader.DownloadError):
                downloader.validate_output_component(name, windows=True)
        for name in ("a*b?.txt", "[literal]", " trailing ", "文 章.txt"):
            downloader.validate_output_component(name, windows=False)
        downloader.validate_output_component("normal.txt", windows=True)

    def test_input_paths_and_overlap_normalization(self):
        self.assertEqual(
            downloader.normalize_paths([".\\skill\\", "skill/file.txt"]), [("skill",)]
        )
        self.assertEqual(downloader.normalize_paths(["skill/file.txt", "."]), [()])
        for name in (
            "",
            "/absolute",
            "../outside",
            "a/../b",
            "C:\\folder",
            ".git",
            "a/.GIT/config",
            "a\0b",
            "a\nb",
        ):
            with self.subTest(name=repr(name)), self.assertRaises(ValueError):
                downloader.normalize_paths([name])


if __name__ == "__main__":
    unittest.main(verbosity=2)
