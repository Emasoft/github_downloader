# SPDX-License-Identifier: MIT
"""Exercise setup and archive behavior without accessing a GitHub account."""

import contextlib
import errno
import io
import os
import re
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import github_download as subject


def _declared_version():
    """Return project.version from pyproject.toml, scoped to the [project] table.

    Reading it here rather than importing a build backend keeps the check
    honest: the value comes from the file, not from a constant that could
    drift alongside the code it is meant to guard.
    """
    text = (Path(__file__).resolve().parent / "pyproject.toml").read_text("utf-8")
    project = re.search(r"(?ms)^\[project\]\n(.*?)(?=^\[|\Z)", text)
    if project is None:
        raise AssertionError("pyproject.toml has no [project] table")
    declared = re.search(r'(?m)^version = "([^"]+)"$', project.group(1))
    if declared is None:
        raise AssertionError("[project] declares no version")
    return declared.group(1)


class SetupTests(unittest.TestCase):
    def test_setup_runs_exact_commands_in_order(self):
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(subject.subprocess, "run") as run,
        ):
            subject.setup_github()
        self.assertEqual(
            run.call_args_list,
            [
                mock.call(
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
                    timeout=subject.GH_LOGIN_TIMEOUT,
                ),
                mock.call(
                    ["gh", "auth", "setup-git", "--hostname", "github.com"],
                    check=True,
                    timeout=subject.GH_SETUP_GIT_TIMEOUT,
                ),
            ],
        )

    def test_login_failure_does_not_run_setup_git(self):
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(
                subject.subprocess,
                "run",
                side_effect=subprocess.CalledProcessError(1, "gh"),
            ) as run,
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                subject.setup_github()
            self.assertEqual(run.call_count, 1)

    def test_missing_tool_fails_before_interactive_setup(self):
        with (
            mock.patch.object(subject.shutil, "which", return_value=None),
            mock.patch.object(subject.subprocess, "run") as run,
        ):
            with self.assertRaises(FileNotFoundError):
                subject.setup_github()
            run.assert_not_called()

    def test_configured_check_is_silent_and_does_not_expose_status(self):
        statuses = [
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess(
                [], 0, stdout=b'\0!"/usr/bin/gh" auth git-credential\0'
            ),
        ]
        output = io.StringIO()
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(subject.subprocess, "run", side_effect=statuses) as run,
            contextlib.redirect_stderr(output),
        ):
            self.assertTrue(subject.check_github_setup("script name.py"))
        self.assertEqual(output.getvalue(), "")
        first = run.call_args_list[0]
        self.assertEqual(first.kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(first.kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(first.kwargs["env"]["GH_PROMPT_DISABLED"], "1")
        self.assertEqual(first.kwargs["timeout"], 10)

    def test_missing_or_unverifiable_setup_warns_but_returns(self):
        statuses = [
            subprocess.TimeoutExpired("gh", 10),
            subprocess.CompletedProcess([], 1, stdout=b""),
        ]
        output = io.StringIO()
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(subject.subprocess, "run", side_effect=statuses),
            contextlib.redirect_stderr(output),
        ):
            self.assertFalse(subject.check_github_setup("github_download.py"))
        self.assertIn("--setup-git", output.getvalue())
        self.assertIn("Continuing the download", output.getvalue())

    def test_later_empty_helper_clears_earlier_gh_helper(self):
        statuses = [
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess(
                [], 0, stdout=b"!gh auth git-credential\0\0manager\0"
            ),
        ]
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(subject.subprocess, "run", side_effect=statuses),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertFalse(subject.check_github_setup())

    def test_helper_recognizes_windows_quoted_executable(self):
        self.assertTrue(
            subject._is_gh_helper(
                '!"C:/Program Files/GitHub CLI/gh.exe" auth git-credential'
            )
        )
        self.assertFalse(subject._is_gh_helper("!echo gh auth git-credential"))
        self.assertFalse(subject._is_gh_helper("!wrong-gh auth git-credential"))


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / "my-skill"
        self.directory.mkdir()
        (self.directory / "SKILL.md").write_bytes(b"# Example\n")
        (self.directory / ".hidden").write_bytes(b"hidden\0content")
        (self.directory / ".gitignore").write_bytes(b"*.tmp\n")
        (self.directory / "empty").mkdir()
        (self.directory / "run.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        (self.directory / "run.sh").chmod(0o755)

    def _assert_zip_matches_export(self, archive_path, directory, *, file_modes=None):
        file_modes = {} if file_modes is None else file_modes
        expected = {
            f"{directory.name}/": (b"", directory),
            f"{directory.name}/SKILL.md": (b"# Example\n", directory / "SKILL.md"),
            f"{directory.name}/.hidden": (b"hidden\0content", directory / ".hidden"),
            f"{directory.name}/.gitignore": (b"*.tmp\n", directory / ".gitignore"),
            f"{directory.name}/empty/": (b"", directory / "empty"),
            f"{directory.name}/run.sh": (b"#!/bin/sh\nexit 0\n", directory / "run.sh"),
        }
        with zipfile.ZipFile(archive_path) as archive:
            self.assertCountEqual(archive.namelist(), expected)
            self.assertIsNone(archive.testzip())
            for name, (payload, original) in expected.items():
                with self.subTest(member=name):
                    self.assertEqual(archive.read(name), payload)
                    relative = original.relative_to(directory).as_posix()
                    if relative in file_modes:
                        mode = archive.getinfo(name).external_attr >> 16
                        self.assertEqual(stat.S_IMODE(mode), file_modes[relative])
                    elif os.name != "nt":
                        mode = archive.getinfo(name).external_attr >> 16
                        self.assertEqual(
                            stat.S_IMODE(mode), stat.S_IMODE(original.stat().st_mode)
                        )

    def _assert_inventory(self, *expected):
        self.assertCountEqual(self.root.iterdir(), expected)

    def test_zip_contains_entire_export_and_preserves_execute_bits(self):
        # The Git mode must override the non-executable on-disk mode.
        (self.directory / "run.sh").chmod(0o644)
        file_modes = {"run.sh": 0o755}
        archive_path = subject.package_download(self.directory, file_modes=file_modes)
        self.assertEqual(archive_path, self.root / "my-skill.zip")
        self._assert_zip_matches_export(
            archive_path, self.directory, file_modes=file_modes
        )
        self._assert_inventory(self.directory, archive_path)

    def test_zip_fallback_publishes_verified_archive_and_keeps_export(self):
        destination = self.root / "my-skill.zip"

        def rename(source, target):
            self.assertEqual(target, destination)
            self.assertFalse(target.exists())
            source.rename(target)

        with (
            mock.patch.object(subject.os, "link", side_effect=self._unsupported_link()),
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=rename
            ) as fallback,
        ):
            archive_path = subject.package_download(self.directory)

        fallback.assert_called_once()
        self.assertEqual(archive_path, destination)
        self._assert_zip_matches_export(archive_path, self.directory)
        self._assert_inventory(self.directory, archive_path)

    def test_zip_fallback_preserves_reused_staging_path(self):
        destination = self.root / "my-skill.zip"
        sentinel = b"reused ZIP staging path"
        staging_paths = []

        def rename(source, target):
            self.assertEqual(target, destination)
            self.assertFalse(target.exists())
            source.rename(target)
            source.write_bytes(sentinel)
            staging_paths.append(source)

        with (
            mock.patch.object(subject.os, "link", side_effect=self._unsupported_link()),
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=rename
            ) as fallback,
            self.assertRaisesRegex(OSError, "ZIP path identity changed"),
        ):
            subject.package_download(self.directory, zip_only=True)

        (stage,) = staging_paths
        fallback.assert_called_once_with(stage, destination)
        self.assertEqual(stage.read_bytes(), sentinel)
        self._assert_zip_matches_export(destination, self.directory)
        self.assertCountEqual(stage.parent.iterdir(), [stage])
        self._assert_inventory(self.directory, destination, stage.parent)

    def test_no_zip_keeps_only_directory(self):
        self.assertIsNone(subject.package_download(self.directory, no_zip=True))
        self.assertTrue(self.directory.exists())
        self.assertFalse((self.root / "my-skill.zip").exists())

    def test_zip_only_wins_over_no_zip(self):
        if os.name == "nt":
            directory = self.directory.absolute()
            archive_path = directory.with_suffix(".zip")
            with (
                mock.patch.object(subject, "_remove_verified_zip_export") as remove,
                self.assertRaises(subject.DownloadError) as raised,
            ):
                subject.package_download(directory, no_zip=True, zip_only=True)
            remove.assert_not_called()
            self.assertIn(f"Export kept: {directory}.", str(raised.exception))
            self.assertIn(f"Verified ZIP kept: {archive_path}.", str(raised.exception))
            self.assertEqual((directory / "SKILL.md").read_bytes(), b"# Example\n")
            self.assertEqual((directory / ".hidden").read_bytes(), b"hidden\0content")
            self.assertEqual((directory / ".gitignore").read_bytes(), b"*.tmp\n")
            self.assertEqual(
                (directory / "run.sh").read_bytes(), b"#!/bin/sh\nexit 0\n"
            )
            self.assertEqual(list((directory / "empty").iterdir()), [])
            self._assert_zip_matches_export(archive_path, directory)
            self._assert_inventory(directory, archive_path)
        else:
            archive_path = subject.package_download(
                self.directory, no_zip=True, zip_only=True
            )
            self.assertTrue(archive_path.is_file())
            self.assertFalse(self.directory.exists())
            with zipfile.ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("my-skill/SKILL.md"), b"# Example\n")

    def test_zip_only_retains_changed_bytes_under_same_root(self):
        directory = self.directory.resolve()
        original = subject.create_zip
        root_identity = directory.stat()

        def archive_then_change(*args, **kwargs):
            archive = original(*args, **kwargs)
            (directory / "SKILL.md").write_bytes(b"# Changed\n")
            self.assertTrue(os.path.samestat(directory.stat(), root_identity))
            return archive

        with (
            mock.patch.object(subject, "create_zip", side_effect=archive_then_change),
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=Path.rename
            ),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(OSError, "Export bytes differ from ZIP"),
        ):
            subject.package_download(directory, zip_only=True)

        archive_path = directory.with_suffix(".zip")
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(archive.read("my-skill/SKILL.md"), b"# Example\n")
        self.assertEqual((directory / "SKILL.md").read_bytes(), b"# Changed\n")
        self._assert_inventory(self.directory, self.root / archive_path.name)

    def test_zip_only_removes_nested_read_only_posix_directories(self):
        if os.name == "nt" or os.geteuid() == 0:
            self.skipTest("Requires a non-root POSIX user")
        nested = self.directory / "empty" / "nested"
        nested.mkdir()
        (nested / "data").write_bytes(b"nested data")
        for directory in (nested, nested.parent, self.directory):
            directory.chmod(0o555)
            self.addCleanup(
                lambda file=directory: file.chmod(0o755) if file.exists() else None
            )
        with mock.patch.object(subject, "_rename_zip_exclusive") as exclusive:
            archive_path = subject.package_download(self.directory, zip_only=True)
        exclusive.assert_not_called()
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(archive.read("my-skill/empty/nested/data"), b"nested data")
        self._assert_inventory(archive_path)

    def test_zip_only_cleanup_failure_reports_zip_and_retained_detached_tree(self):
        diagnostic = io.StringIO()
        with (
            mock.patch.object(
                subject,
                "_delete_zip_cleanup_entry",
                side_effect=PermissionError("cleanup failed"),
            ) as remove,
            mock.patch.object(subject, "_rename_zip_exclusive") as restore,
            contextlib.redirect_stderr(diagnostic),
            self.assertRaisesRegex(PermissionError, "cleanup failed"),
        ):
            subject.package_download(self.directory, zip_only=True)

        restore.assert_not_called()
        detached = remove.call_args.args[0].parent
        archive = self.directory.resolve().with_suffix(".zip")
        self.assertIn(
            f"Verified ZIP path (untouched): {archive}", diagnostic.getvalue()
        )
        self.assertIn(
            f"Export retained (possibly partial): {detached}", diagnostic.getvalue()
        )
        self.assertFalse(self.directory.exists())
        self.assertEqual((detached / "SKILL.md").read_bytes(), b"# Example\n")
        with zipfile.ZipFile(archive) as saved:
            self.assertEqual(saved.read("my-skill/SKILL.md"), b"# Example\n")

    def test_zip_only_retains_unverified_post_comparison_entry(self):
        compare = subject._compare_zip_cleanup_tree
        destination = self.directory.resolve()
        locations = []
        contender = []

        def compare_then_add(detached, *args, **kwargs):
            manifest = compare(detached, *args, **kwargs)
            (detached / "empty" / "new").write_bytes(b"not archived")
            destination.mkdir()
            contender.append(destination.stat())
            locations.append(detached)
            return manifest

        diagnostic = io.StringIO()
        with (
            mock.patch.object(
                subject, "_compare_zip_cleanup_tree", side_effect=compare_then_add
            ),
            contextlib.redirect_stderr(diagnostic),
            self.assertRaisesRegex(OSError, "Export namespace changed"),
        ):
            subject.package_download(destination, zip_only=True)
        (detached,) = locations
        self.assertTrue(os.path.samestat(destination.stat(), contender[0]))
        self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual((detached / "empty" / "new").read_bytes(), b"not archived")
        self.assertEqual((detached / "SKILL.md").read_bytes(), b"# Example\n")
        self.assertIn(
            f"Export retained (possibly partial): {detached}", diagnostic.getvalue()
        )

    def test_zip_only_retains_export_after_same_inode_zip_rewrite(self):
        compare = subject._compare_zip_cleanup_tree

        def compare_then_corrupt(
            detached, root_identity, root_name, archive, identity, **kwargs
        ):
            manifest = compare(
                detached, root_identity, root_name, archive, identity, **kwargs
            )
            before = archive.stat()
            with archive.open("r+b") as stream:
                stream.write(b"BAD!")
            os.utime(archive, ns=(before.st_atime_ns, before.st_mtime_ns))
            after = archive.stat()
            self.assertTrue(os.path.samestat(before, after))
            self.assertEqual(
                (before.st_size, before.st_mtime_ns), (after.st_size, after.st_mtime_ns)
            )
            return manifest

        with (
            mock.patch.object(
                subject, "_compare_zip_cleanup_tree", side_effect=compare_then_corrupt
            ),
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=Path.rename
            ),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(OSError, "Verified ZIP changed before cleanup"),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertEqual((self.directory / "SKILL.md").read_bytes(), b"# Example\n")
        self._assert_inventory(self.directory, self.root / "my-skill.zip")

    def test_zip_only_retains_multiply_linked_export_before_deletion(self):
        original = self.directory / "SKILL.md"
        alias = self.directory / "alias"
        os.link(original, alias)
        with (
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=Path.rename
            ),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(OSError, "multiply linked file"),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(original.samefile(alias))
        self.assertEqual(alias.read_bytes(), b"# Example\n")
        self._assert_inventory(self.directory, self.root / "my-skill.zip")

    def test_zip_rechecks_public_path_after_stage_cleanup(self):
        destination = self.directory.resolve().with_suffix(".zip")
        original_rmdir = Path.rmdir
        for consume_stage in (False, True):
            with self.subTest(consume_stage=consume_stage):
                replacement = self.root / f"verified-{consume_stage}.zip"

                def cleanup(stage, replacement=replacement):
                    original_rmdir(stage)
                    destination.rename(replacement)
                    destination.write_bytes(b"not the verified ZIP")

                with (
                    mock.patch.object(Path, "rmdir", cleanup),
                    contextlib.ExitStack() as stack,
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaisesRegex(OSError, "Unsafe ZIP-only cleanup entry"),
                ):
                    if consume_stage:
                        stack.enter_context(
                            mock.patch.object(
                                subject.os, "link", side_effect=self._unsupported_link()
                            )
                        )
                        stack.enter_context(
                            mock.patch.object(
                                subject,
                                "_rename_zip_exclusive",
                                side_effect=Path.rename,
                            )
                        )
                    subject.package_download(self.directory)
                self.assertEqual(destination.read_bytes(), b"not the verified ZIP")
                self._assert_zip_matches_export(replacement, self.directory)
                destination.unlink()

    def test_linux_link_eperm_uses_only_exclusive_fallback(self):
        destination = self.directory.resolve().with_suffix(".zip")
        for platform, code, falls_back in (
            ("linux", errno.EPERM, True),
            ("linux", errno.EIO, False),
            ("linux", errno.EACCES, False),
            ("darwin", errno.EPERM, False),
        ):
            with (
                self.subTest(platform=platform, code=code),
                mock.patch.object(subject.sys, "platform", platform),
                mock.patch.object(
                    subject.os, "link", side_effect=OSError(code, "link failed")
                ) as link,
                mock.patch.object(
                    subject, "_rename_zip_exclusive", side_effect=Path.rename
                ) as rename,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                if falls_back:
                    self.assertEqual(
                        subject.package_download(self.directory), destination
                    )
                    rename.assert_called_once_with(*link.call_args.args)
                    self._assert_zip_matches_export(destination, self.directory)
                    destination.unlink()
                else:
                    with self.assertRaises(OSError) as raised:
                        subject.package_download(self.directory)
                    self.assertEqual(raised.exception.errno, code)
                    rename.assert_not_called()
                    self.assertFalse(destination.exists())
                link.assert_called_once()
        self._assert_inventory(self.directory)

    def test_zip_only_rejects_changed_staging_bytes_despite_same_size_and_mtime(self):
        destination = self.directory.resolve().with_suffix(".zip")
        original_link = os.link

        def tamper_then_publish(stage, target):
            before = stage.stat()
            with stage.open("r+b") as stream:
                # Modify a local-header field, not file data: the archive can
                # still extract and compare successfully without a digest check.
                stream.seek(10)
                original = stream.read(1)
                stream.seek(10)
                stream.write(bytes([original[0] ^ 1]))
            os.utime(stage, ns=(before.st_atime_ns, before.st_mtime_ns))
            after = stage.stat()
            self.assertTrue(os.path.samestat(before, after))
            self.assertEqual(
                (before.st_size, before.st_mtime_ns), (after.st_size, after.st_mtime_ns)
            )
            original_link(stage, target)

        with (
            mock.patch.object(
                subject.os, "link", side_effect=tamper_then_publish
            ) as link,
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(
                OSError, "Verified ZIP bytes changed during publication"
            ),
        ):
            subject.package_download(self.directory, zip_only=True)
        link.assert_called_once()
        self._assert_zip_matches_export(destination, self.directory)
        self._assert_inventory(self.directory, self.root / destination.name)

    def test_zip_only_rejects_stage_rewrite_during_snapshot_verification(self):
        testzip = zipfile.ZipFile.testzip
        stage_checks = []

        def verify_then_rewrite(archive):
            result = testzip(archive)
            (stage,) = self.root.glob(".ghd-*/archive.zip")
            before = stage.stat()
            with stage.open("r+b") as stream:
                stream.seek(10)
                original = stream.read(1)
                stream.seek(10)
                stream.write(bytes([original[0] ^ 1]))
            os.utime(stage, ns=(before.st_atime_ns, before.st_mtime_ns))
            after = stage.stat()
            self.assertTrue(os.path.samestat(before, after))
            self.assertEqual(
                (before.st_size, before.st_mtime_ns), (after.st_size, after.st_mtime_ns)
            )
            stage_checks.append(stage)
            return result

        def unchanged_creation_time(info):
            return info.st_size, info.st_mtime_ns, 0

        with (
            mock.patch.object(zipfile.ZipFile, "testzip", verify_then_rewrite),
            mock.patch.object(
                subject, "_zip_cleanup_file_version", unchanged_creation_time
            ),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(
                OSError, "Verified ZIP bytes changed during publication"
            ),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertEqual(len(stage_checks), 1)
        self.assertEqual((self.directory / "SKILL.md").read_bytes(), b"# Example\n")
        self._assert_inventory(self.directory, self.root / "my-skill.zip")

    def test_zip_only_reports_substituted_zip_as_unconfirmed(self):
        create = subject.create_zip

        def substitute_zip(*args, **kwargs):
            archive = create(*args, **kwargs)
            archive.rename(archive.with_name("verified.zip"))
            archive.write_bytes(b"replacement")
            return archive

        diagnostic = io.StringIO()
        with (
            mock.patch.object(subject, "create_zip", side_effect=substitute_zip),
            contextlib.redirect_stderr(diagnostic),
            self.assertRaises(OSError),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertIn(
            "Unconfirmed public ZIP path (untouched by cleanup)", diagnostic.getvalue()
        )
        self.assertNotIn("Verified ZIP path", diagnostic.getvalue())
        self.assertEqual((self.root / "my-skill.zip").read_bytes(), b"replacement")
        self.assertEqual((self.directory / "SKILL.md").read_bytes(), b"# Example\n")

    def test_existing_archive_is_preserved(self):
        existing = self.root / "my-skill.zip"
        existing.write_bytes(b"Keep existing content")
        archive_path = subject.package_download(self.directory)
        self.assertEqual(archive_path, self.root / "my-skill-1.zip")
        self.assertEqual(existing.read_bytes(), b"Keep existing content")
        self._assert_zip_matches_export(archive_path, self.directory)
        self._assert_inventory(self.directory, existing, archive_path)

    def test_verification_failure_never_deletes_directory(self):
        with (
            mock.patch.object(
                subject.zipfile.ZipFile, "testzip", return_value="my-skill/SKILL.md"
            ),
            self.assertRaisesRegex(OSError, "verification failed"),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.is_dir())
        self._assert_inventory(self.directory)

    def test_unreadable_directory_is_reported_instead_of_skipped(self):
        def failing_walk(path, *, followlinks, onerror):
            onerror(PermissionError("Cannot read directory"))
            return iter(())

        with (
            mock.patch.object(subject.os, "walk", side_effect=failing_walk),
            self.assertRaises(PermissionError),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.exists())
        self.assertFalse((self.root / "my-skill.zip").exists())

    def test_link_conflict_retries_next_suffix_and_preserves_competing_archive(self):
        existing = self.root / "my-skill.zip"
        next_candidate = self.root / "my-skill-1.zip"
        attempted = []
        original_link = os.link

        def competing_link(source, destination):
            attempted.append((source, destination))
            if destination == existing:
                existing.write_bytes(b"Concurrent archive")
                raise FileExistsError(errno.EEXIST, "Concurrent archive", destination)
            return original_link(source, destination)

        with mock.patch.object(subject.os, "link", side_effect=competing_link):
            archive_path = subject.package_download(self.directory)
        self.assertEqual(archive_path, next_candidate)
        self.assertEqual(
            [target for _, target in attempted], [existing, next_candidate]
        )
        self.assertEqual(attempted[0][0], attempted[1][0])
        self.assertEqual(existing.read_bytes(), b"Concurrent archive")
        self._assert_zip_matches_export(archive_path, self.directory)
        self._assert_inventory(self.directory, existing, archive_path)

    def test_multibyte_zip_candidates_shorten_without_renaming_members(self):
        # The export name fits a 255-byte component; adding a ZIP suffix does not.
        original_name = "界" * 85
        renamed = self.directory.rename(self.root / original_name)
        candidates = []
        original_candidate = subject._zip_candidate
        original_link = os.link
        attempted = []

        def candidate(*args, **kwargs):
            target = original_candidate(*args, **kwargs)
            candidates.append(target)
            return target

        def link(source, target):
            attempted.append(target)
            if len(attempted) <= 10:
                # Create the competing entry at the publication boundary, not during preflight.
                target.write_bytes(b"competing archive")
                raise FileExistsError(errno.EEXIST, "Concurrent archive", target)
            return original_link(source, target)

        with (
            mock.patch.object(subject, "_zip_candidate", side_effect=candidate),
            mock.patch.object(subject.os, "link", side_effect=link),
        ):
            archive_path = subject.package_download(renamed)

        self.assertEqual(len(attempted), 11)
        ninth, tenth = attempted[-2:]
        self.assertIn(ninth, candidates)
        self.assertEqual(ninth.name, "界" * 83 + "-9.zip")
        self.assertEqual(tenth.name, "界" * 82 + "-10.zip")
        self.assertIn(tenth, candidates)
        self.assertEqual(archive_path, tenth)
        for occupied in attempted[:-1]:
            self.assertEqual(occupied.read_bytes(), b"competing archive")
        self._assert_zip_matches_export(archive_path, renamed)
        self._assert_inventory(renamed, *attempted)

    def test_zip_publication_identity_mismatch_does_not_retry_or_replace_target(self):
        original_link = os.link
        sentinel = b"replacement stage"
        for consume_stage in (False, True):
            with (
                self.subTest(consume_stage=consume_stage),
                tempfile.TemporaryDirectory(dir=self.root) as case_root,
            ):
                root = Path(case_root).resolve()
                directory = root / "export"
                directory.mkdir()
                (directory / "keep.txt").write_bytes(b"keep the export")
                destination = root / "export.zip"
                attempted = []

                def publish(source, target, attempted=attempted, consume=consume_stage):
                    attempted.append((source, target))
                    # Keep the verified inode alive so this really changes identity.
                    source.rename(source.with_name("verified.zip"))
                    source.write_bytes(sentinel)
                    if consume:
                        source.rename(target)
                    else:
                        original_link(source, target)

                with (
                    mock.patch.object(
                        subject.os,
                        "link",
                        side_effect=self._unsupported_link()
                        if consume_stage
                        else publish,
                    ) as link,
                    mock.patch.object(
                        subject, "_rename_zip_exclusive", side_effect=publish
                    ) as fallback,
                    self.assertRaises(OSError) as raised,
                ):
                    subject.package_download(directory, zip_only=True)

                self.assertEqual(
                    str(raised.exception),
                    f"ZIP path identity changed or could not be established: {destination}",
                )
                ((stage, target),) = attempted
                self.assertEqual(target, destination)
                link.assert_called_once_with(stage, destination)
                if consume_stage:
                    fallback.assert_called_once_with(stage, destination)
                    self.assertFalse(stage.exists())
                else:
                    fallback.assert_not_called()
                    self.assertEqual(stage.read_bytes(), sentinel)
                self.assertEqual(destination.read_bytes(), sentinel)
                self.assertEqual(
                    (directory / "keep.txt").read_bytes(), b"keep the export"
                )
                self.assertCountEqual(
                    root.iterdir(), [directory, destination, stage.parent]
                )

    def test_unresolved_symlink_is_not_silently_skipped(self):
        if os.name == "nt":
            self.skipTest("Creating symlinks may require Windows privileges")
        (self.directory / "linked").symlink_to("SKILL.md")
        with self.assertRaisesRegex(ValueError, "unresolved symlink"):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.exists())
        self.assertFalse((self.root / "my-skill.zip").exists())

    @staticmethod
    def _unsupported_link():
        return OSError(errno.ENOTSUP, "Hard links unsupported")

    def _run_zip_publication(self, failure):
        destination = self.root.resolve() / "export"
        zip_path = destination.with_suffix(".zip")
        stdout, stderr = io.StringIO(), io.StringIO()
        stages, stage_unlinks, targets = [], [], []
        original_link, original_unlink = os.link, Path.unlink

        def export_content(resolver, selections, content, **kwargs):
            content.mkdir()
            (content / "SKILL.md").write_bytes(b"# Example\n")
            return 1, 0, 0, 0

        def link(source, target):
            stages.append(source)
            targets.append(target)
            if failure == "link cleanup":
                return original_link(source, target)
            raise self._unsupported_link()

        def rename(source, target):
            self.assertEqual(target, zip_path)
            self.assertFalse(target.exists())
            if failure == "before rename":
                raise KeyboardInterrupt
            if failure in {"after rename", "after rename reused", "late error"}:
                # Simulate the exclusive operation completing before its caller fails.
                source.rename(target)
                if failure == "after rename reused":
                    source.write_bytes(b"unrelated staging name")
                if failure == "late error":
                    raise OSError("Late ZIP publication failure")
                raise KeyboardInterrupt
            raise OSError("Primary ZIP publication failure")

        def unlink(path, *args, **kwargs):
            if path in stages:
                stage_unlinks.append(path)
                if failure in {"rename cleanup", "link cleanup"}:
                    raise PermissionError("Secondary staging unlink failure")
            return original_unlink(path, *args, **kwargs)

        with (
            mock.patch.object(subject, "check_github_setup"),
            mock.patch.object(subject, "install_interrupt_handlers"),
            mock.patch.object(subject, "Repository"),
            mock.patch.object(subject, "ContentResolver") as resolver,
            mock.patch.object(subject, "write_export", side_effect=export_content),
            mock.patch.object(subject.os, "link", side_effect=link),
            mock.patch.object(
                subject, "_rename_zip_exclusive", side_effect=rename
            ) as fallback,
            mock.patch.object(Path, "unlink", unlink),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            resolver.return_value.plan.return_value = ([], [(None, ("SKILL.md",))])
            result = subject.main(
                ["https://github.com/example/repo", ".", "--output", str(destination)]
            )

        diagnostic = stderr.getvalue()
        self.assertNotIn("Download complete:", stdout.getvalue())
        self.assertNotIn(f"ZIP: {zip_path}", stdout.getvalue())
        self.assertTrue(destination.is_dir(), diagnostic)
        self.assertEqual((destination / "SKILL.md").read_bytes(), b"# Example\n")
        self.assertIn(f"Export kept: {destination}", diagnostic)
        self.assertEqual(targets, [zip_path])
        (stage,) = stages
        if failure == "link cleanup":
            fallback.assert_not_called()
        else:
            fallback.assert_called_once_with(stage, zip_path)
        return result, diagnostic, destination, zip_path, stage, stage_unlinks

    def _assert_published_zip(self, zip_path):
        with zipfile.ZipFile(zip_path) as archive:
            self.assertEqual(archive.namelist(), ["export/", "export/SKILL.md"])
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("export/SKILL.md"), b"# Example\n")

    def test_zip_interrupt_before_fallback_rename_leaves_no_archive(self):
        rc, error, folder, archive, stage, unlinks = self._run_zip_publication(
            "before rename"
        )
        self.assertEqual(rc, 130)
        self.assertIn("Download interrupted.", error)
        self.assertFalse(archive.exists())
        self.assertEqual(unlinks, [stage])
        self._assert_inventory(self.directory, folder)

    def test_zip_interrupt_after_fallback_rename_never_unlinks_old_name(self):
        for failure in ("after rename", "after rename reused"):
            with (
                self.subTest(failure=failure),
                tempfile.TemporaryDirectory(dir=self.root) as case_root,
                mock.patch.object(self, "root", Path(case_root)),
            ):
                rc, error, folder, archive, stage, unlinks = self._run_zip_publication(
                    failure
                )
                self.assertEqual(rc, 130)
                self.assertIn("Download interrupted.", error)
                self.assertIn(str(archive), error)
                self.assertEqual(unlinks, [])
                self._assert_published_zip(archive)
                if failure == "after rename reused":
                    self.assertEqual(stage.read_bytes(), b"unrelated staging name")
                    self.assertCountEqual(stage.parent.iterdir(), [stage])
                    self._assert_inventory(folder, archive, stage.parent)
                else:
                    self._assert_inventory(folder, archive)

    def test_zip_late_fallback_error_keeps_single_verified_archive(self):
        rc, error, folder, archive, _, unlinks = self._run_zip_publication("late error")
        self.assertEqual(rc, 1)
        self.assertIn("Late ZIP publication failure", error)
        self.assertIn(str(archive), error)
        self.assertEqual(unlinks, [])
        self._assert_published_zip(archive)
        self._assert_inventory(self.directory, folder, archive)

    def test_zip_primary_error_survives_staging_unlink_error(self):
        rc, error, folder, archive, stage, unlinks = self._run_zip_publication(
            "rename cleanup"
        )
        self.assertEqual(rc, 1)
        self.assertIn("Error: Primary ZIP publication failure", error)
        self.assertIn(
            f"Could not clean ZIP staging directory {stage.parent}: "
            "Secondary staging unlink failure",
            error,
        )
        self.assertFalse(archive.exists())
        self.assertEqual(unlinks, [stage])
        self._assert_published_zip(stage)
        self.assertCountEqual(stage.parent.iterdir(), [stage])
        self._assert_inventory(self.directory, folder, stage.parent)

    def test_zip_link_success_with_unlink_error_reports_both_paths(self):
        rc, error, folder, archive, stage, unlinks = self._run_zip_publication(
            "link cleanup"
        )
        self.assertEqual(rc, 1)
        self.assertIn(f"Unconfirmed public ZIP path: {archive};", error)
        self.assertNotIn("Verified ZIP was published", error)
        self.assertIn(
            f"staging cleanup failed at {stage.parent}: Secondary staging unlink failure",
            error,
        )
        self.assertEqual(unlinks, [stage])
        self.assertTrue(stage.samefile(archive))
        self._assert_published_zip(archive)
        self.assertCountEqual(stage.parent.iterdir(), [stage])
        self._assert_inventory(self.directory, folder, archive, stage.parent)

    def test_git_metadata_is_excluded_but_git_source_files_remain(self):
        (self.directory / ".git").mkdir()
        (self.directory / ".git" / "config").write_text("metadata")
        (self.directory / ".gitmodules").write_text("source metadata")
        archive_path = subject.create_zip(self.directory)
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIn("my-skill/.gitmodules", archive.namelist())
            self.assertNotIn("my-skill/.git/config", archive.namelist())


class CommandLineTests(unittest.TestCase):
    def test_setup_alone_calls_only_setup(self):
        with (
            mock.patch.object(subject, "setup_github") as setup,
            mock.patch.object(subject, "check_github_setup") as check,
            mock.patch.object(subject, "download_repo") as download,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(subject.main(["--setup-git"]), 0)
        setup.assert_called_once_with()
        check.assert_not_called()
        download.assert_not_called()

    def test_setup_rejects_all_extra_options_and_positionals(self):
        cases = [
            ["--setup-git", "--help"],
            ["--help", "--setup-git"],
            ["--setup-git", "https://github.com/example/repo", "skill"],
            ["https://github.com/example/repo", "skill", "--setup-git"],
            ["--setup-git", "--zip-only"],
            ["--setup-git", "--no-zip"],
            ["--setup-git", "--use-gh"],
            ["--setup-git", "-o", "output"],
            ["--setup-git", "--setup-git"],
        ]
        for arguments in cases:
            with (
                self.subTest(arguments=arguments),
                mock.patch.object(subject, "setup_github") as setup,
                mock.patch.object(subject, "download_repo") as download,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as result:
                    subject.main(arguments)
                self.assertEqual(result.exception.code, 2)
                setup.assert_not_called()
                download.assert_not_called()

    def test_setup_failure_returns_nonzero_without_download(self):
        error = subprocess.CalledProcessError(1, ["gh", "auth", "login"])
        with (
            mock.patch.object(subject, "setup_github", side_effect=error),
            mock.patch.object(subject, "download_repo") as download,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(subject.main(["--setup-git"]), 1)
            download.assert_not_called()

    def test_program_version_matches_pyproject(self):
        """The --version string must track project.version, which nothing else checks."""
        self.assertEqual(subject.PROGRAM_VERSION, _declared_version())

    def test_version_prints_version_and_exits_zero(self):
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            self.assertRaises(SystemExit) as result,
        ):
            subject.main(["--version"])
        self.assertEqual(result.exception.code, 0)
        # Compared against pyproject rather than PROGRAM_VERSION: matching the
        # constant would pass even if --version printed nothing at all.
        self.assertIn(_declared_version(), output.getvalue())

    def test_help_lists_every_option_once_and_states_the_defaults(self):
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            self.assertRaises(SystemExit) as result,
        ):
            subject.main(["--help"])
        self.assertEqual(result.exception.code, 0)
        text = output.getvalue()
        flat = " ".join(text.split())
        sections = re.split(r"(?m)^examples:[ \t]*$", text, maxsplit=1)
        self.assertEqual(len(sections), 2, "help is missing the examples: heading")
        # The epilog can wrap illustrative option spellings onto their own lines.
        declarations = sections[0]
        for option in (
            "--output",
            "--branch",
            "--no-zip",
            "--zip-only",
            "--use-gh",
            "--setup-git",
            "--version",
        ):
            definitions = re.findall(
                rf"(?m)^  (-\w, )?{re.escape(option)}\b", declarations
            )
            self.assertEqual(len(definitions), 1, option)
        # Whitespace-collapsed assertions: argparse re-wraps the option helps
        # and the fixed-width epilog still breaks inside a phrase, so the
        # rendered line break falls wherever the terminal width puts it.
        self.assertIn("(default: github-download)", flat)
        self.assertIn("repository default branch when omitted", flat)
        self.assertIn("Missing parents are created", flat)
        self.assertIn("--no-zip alone skips ZIP publication", flat)
        self.assertIn(
            "git-lfs is required only when the selected content uses Git LFS", flat
        )
        self.assertIn(
            "Requires gh on PATH and an https://github.com URL with no embedded "
            "credentials and either no port or port 443",
            flat,
        )
        self.assertIn("advisory reminder to run --setup-git", flat)
        self.assertIn(
            "--output=DIR, --output DIR, -o DIR and -oDIR are equivalent", flat
        )
        self.assertIn("Long options are never abbreviated", flat)
        self.assertIn("a trailing space or period", flat)
        self.assertIn("Line endings are kept as stored in Git", flat)
        self.assertIn("130 interrupted with Ctrl-C.", flat)

    def test_normal_mode_prints_advisory_and_continues(self):
        statuses = [
            subprocess.CompletedProcess([], 1),
            subprocess.CompletedProcess([], 1, stdout=b""),
        ]
        output = io.StringIO()
        with (
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/tool"),
            mock.patch.object(subject.subprocess, "run", side_effect=statuses),
            mock.patch.object(subject, "setup_github") as setup,
            mock.patch.object(subject, "download_repo") as download,
            contextlib.redirect_stderr(output),
        ):
            self.assertEqual(
                subject.main(["https://github.com/example/repo", "skill"]), 0
            )
        setup.assert_not_called()
        download.assert_called_once_with(
            "https://github.com/example/repo",
            ["skill"],
            "github-download",
            branch=None,
            use_gh=False,
            no_zip=False,
            zip_only=False,
            checks=True,
        )
        self.assertIn("--setup-git", output.getvalue())
        self.assertIn("Continuing the download", output.getvalue())

    def test_zip_only_precedence_in_both_cli_orders(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            for index, flags in enumerate(
                (["--zip-only", "--no-zip"], ["--no-zip", "--zip-only"])
            ):
                directory = Path(temporary).absolute() / f"skill-{index}"
                archive_path = directory.with_suffix(".zip")
                diagnostic = io.StringIO()

                def export_for_packaging(url, paths, destination, **kwargs):
                    target = Path(destination)
                    target.mkdir()
                    (target / "SKILL.md").write_bytes(b"# Skill\n")
                    return subject.package_download(
                        target, no_zip=kwargs["no_zip"], zip_only=kwargs["zip_only"]
                    )

                with (
                    self.subTest(flags=flags),
                    mock.patch.object(subject, "check_github_setup", return_value=True),
                    mock.patch.object(
                        subject, "download_repo", side_effect=export_for_packaging
                    ),
                    contextlib.redirect_stderr(diagnostic),
                    contextlib.ExitStack() as stack,
                ):
                    if os.name == "nt":
                        remove = stack.enter_context(
                            mock.patch.object(subject, "_remove_verified_zip_export")
                        )
                    result = subject.main(
                        [
                            "https://github.com/example/repo",
                            "skill",
                            "-o",
                            str(directory),
                            *flags,
                        ]
                    )
                    if os.name == "nt":
                        self.assertEqual(result, 1)
                        self.assertIn(
                            f"Export kept: {directory}.", diagnostic.getvalue()
                        )
                        self.assertIn(
                            f"Verified ZIP kept: {archive_path}.", diagnostic.getvalue()
                        )
                        self.assertEqual(
                            (directory / "SKILL.md").read_bytes(), b"# Skill\n"
                        )
                        remove.assert_not_called()
                    else:
                        self.assertEqual(result, 0)
                        self.assertFalse(directory.exists())
                    with zipfile.ZipFile(archive_path) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertEqual(
                            archive.read(f"{directory.name}/SKILL.md"), b"# Skill\n"
                        )

    def _run_main(self, arguments):
        """Call main with the network-free bits mocked; return the download call."""
        with (
            mock.patch.object(subject, "check_github_setup", return_value=True),
            mock.patch.object(subject, "download_repo") as download,
        ):
            self.assertEqual(subject.main(arguments), 0)
        return download.call_args

    def test_option_value_accepts_both_spellings(self):
        """`--opt=v`, `--opt v`, `-o v` and `-ov` must agree, values with spaces included."""
        cases = {
            "long equals": ["--output=my dir"],
            "long spaced": ["--output", "my dir"],
            "short spaced": ["-o", "my dir"],
            "short glued": ["-omy dir"],
            "short equals": ["-o=my dir"],
        }
        for name, spelling in cases.items():
            with self.subTest(spelling=name):
                arguments = ["https://github.com/example/repo", "skill", *spelling]
                call = self._run_main(arguments)
                self.assertEqual(call.args[2], "my dir")

    def test_branch_accepts_both_spellings(self):
        cases = {
            "long equals": ["--branch=feat/a b"],
            "long spaced": ["--branch", "feat/a b"],
            "short spaced": ["-b", "feat/a b"],
            "short glued": ["-bfeat/a b"],
        }
        for name, spelling in cases.items():
            with self.subTest(spelling=name):
                arguments = ["https://github.com/example/repo", "skill", *spelling]
                call = self._run_main(arguments)
                self.assertEqual(call.kwargs["branch"], "feat/a b")

    def test_option_value_may_start_with_a_dash(self):
        # A separate argument cannot start with '-': argparse reads it as a new
        # option and refuses. The attached forms are the way to pass one, so
        # the help names both when it explains '-' handling.
        call = self._run_main(
            ["https://github.com/example/repo", "skill", "--output=-draft"]
        )
        self.assertEqual(call.args[2], "-draft")
        with (
            mock.patch.object(subject, "check_github_setup", return_value=True),
            mock.patch.object(subject, "download_repo"),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as result,
        ):
            subject.main(["https://github.com/example/repo", "skill", "-o", "-draft"])
        self.assertEqual(result.exception.code, 2)

    def test_repeated_scalar_option_keeps_the_last_value(self):
        call = self._run_main(
            [
                "https://github.com/example/repo",
                "skill",
                "-o",
                "first",
                "-o",
                "second",
                "-b",
                "one",
                "--branch=two",
            ]
        )
        self.assertEqual(call.args[2], "second")
        self.assertEqual(call.kwargs["branch"], "two")

    def test_empty_output_value_fails_before_any_network_export(self):
        # The parser accepts `--output=` and passes an empty string through;
        # download_repo resolves it to the current directory, finds it already
        # occupied, and fails closed instead of writing somewhere unnamed. Only
        # the Git lookup is stubbed, so the failure really is the occupancy
        # check and not a mocked return value.
        error = io.StringIO()
        with (
            mock.patch.object(subject, "check_github_setup", return_value=True),
            mock.patch.object(subject.shutil, "which", return_value="/synthetic/git"),
            contextlib.redirect_stderr(error),
        ):
            self.assertEqual(
                subject.main(["https://github.com/example/repo", "skill", "--output="]),
                1,
            )
        self.assertIn("already exists", error.getvalue())

    def test_quotes_stay_literal_because_the_shell_strips_them(self):
        # main() receives an argv the shell already split, so a quote that
        # survives into a value is a literal character, not a delimiter. The
        # help must send readers to their shell's own quoting rules.
        for quoted in ('"my dir"', "'my dir'"):
            with self.subTest(value=quoted):
                call = self._run_main(
                    ["https://github.com/example/repo", "skill", "--output", quoted]
                )
                self.assertEqual(call.args[2], quoted)

    def test_abbreviated_long_option_is_rejected(self):
        with (
            mock.patch.object(subject, "check_github_setup", return_value=True),
            mock.patch.object(subject, "download_repo"),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as result,
        ):
            subject.main(["https://github.com/example/repo", "skill", "--out=x"])
        self.assertEqual(result.exception.code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
