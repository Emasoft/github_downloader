# SPDX-License-Identifier: MIT
"""Exercise setup and archive behavior without accessing a GitHub account."""

import contextlib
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
        (self.directory / "SKILL.md").write_text("# Example\n", encoding="utf-8")
        (self.directory / ".hidden").write_bytes(b"hidden\0content")
        (self.directory / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
        (self.directory / "empty").mkdir()
        (self.directory / "run.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (self.directory / "run.sh").chmod(0o755)

    def test_zip_contains_entire_export_and_preserves_execute_bits(self):
        archive_path = subject.package_download(self.directory)
        self.assertEqual(archive_path, self.root / "my-skill.zip")
        self.assertTrue(self.directory.exists())
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(
                set(archive.namelist()),
                {
                    "my-skill/",
                    "my-skill/SKILL.md",
                    "my-skill/.hidden",
                    "my-skill/.gitignore",
                    "my-skill/empty/",
                    "my-skill/run.sh",
                },
            )
            self.assertEqual(archive.read("my-skill/.hidden"), b"hidden\0content")
            if os.name != "nt":
                mode = archive.getinfo("my-skill/run.sh").external_attr >> 16
                self.assertEqual(stat.S_IMODE(mode), 0o755)

    def test_zip_fallback_preserves_reused_staging_path(self):
        destination = self.root / "my-skill.zip"
        sentinel = b"reused ZIP staging path"
        staging_paths = []
        original_replace = Path.replace

        def replace(source, target):
            result = original_replace(source, target)
            if Path(target) == destination:
                source.write_bytes(sentinel)
                staging_paths.append(source)
            return result

        with (
            mock.patch.object(
                subject.os,
                "link",
                side_effect=PermissionError("Hard links unsupported"),
            ),
            mock.patch.object(Path, "replace", replace),
        ):
            archive_path = subject.create_zip(self.directory)

        self.assertEqual(archive_path, destination)
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("my-skill/SKILL.md"), b"# Example\n")
        self.assertEqual(len(staging_paths), 1)
        self.assertTrue(staging_paths[0].is_file())
        self.assertEqual(staging_paths[0].read_bytes(), sentinel)

    def test_no_zip_keeps_only_directory(self):
        self.assertIsNone(subject.package_download(self.directory, no_zip=True))
        self.assertTrue(self.directory.exists())
        self.assertFalse((self.root / "my-skill.zip").exists())

    def test_zip_only_wins_over_no_zip(self):
        archive_path = subject.package_download(
            self.directory, no_zip=True, zip_only=True
        )
        self.assertTrue(archive_path.is_file())
        self.assertFalse(self.directory.exists())
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(archive.read("my-skill/SKILL.md"), b"# Example\n")

    def test_existing_archive_is_preserved(self):
        existing = self.root / "my-skill.zip"
        existing.write_bytes(b"Keep existing content")
        with self.assertRaises(FileExistsError):
            subject.package_download(self.directory, zip_only=True)
        self.assertEqual(existing.read_bytes(), b"Keep existing content")
        self.assertTrue(self.directory.is_dir())

    def test_verification_failure_never_deletes_directory(self):
        with (
            mock.patch.object(
                subject.zipfile.ZipFile, "testzip", return_value="my-skill/SKILL.md"
            ),
            self.assertRaisesRegex(OSError, "verification failed"),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.is_dir())
        self.assertFalse((self.root / "my-skill.zip").exists())
        self.assertEqual(
            sorted(path.name for path in self.root.iterdir()), ["my-skill"]
        )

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

    def test_publication_race_never_overwrites_archive_or_deletes_export(self):
        original_link = os.link

        def competing_link(source, destination):
            Path(destination).write_bytes(b"Concurrent archive")
            return original_link(source, destination)

        with (
            mock.patch.object(subject.os, "link", side_effect=competing_link),
            self.assertRaises(FileExistsError),
        ):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.is_dir())
        self.assertEqual(
            (self.root / "my-skill.zip").read_bytes(), b"Concurrent archive"
        )

    def test_unresolved_symlink_is_not_silently_skipped(self):
        if os.name == "nt":
            self.skipTest("Creating symlinks may require Windows privileges")
        (self.directory / "linked").symlink_to("SKILL.md")
        with self.assertRaisesRegex(ValueError, "unresolved symlink"):
            subject.package_download(self.directory, zip_only=True)
        self.assertTrue(self.directory.exists())
        self.assertFalse((self.root / "my-skill.zip").exists())

    def test_filesystem_without_hardlinks_uses_atomic_replace(self):
        with mock.patch.object(
            subject.os, "link", side_effect=PermissionError("Hard links unsupported")
        ):
            archive_path = subject.package_download(self.directory, zip_only=True)
        self.assertFalse(self.directory.exists())
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("my-skill/SKILL.md"), b"# Example\n")

    def _run_zip_publication(self, failure):
        destination = self.root.resolve() / "export"
        zip_path = destination.with_suffix(".zip")
        stdout, stderr = io.StringIO(), io.StringIO()
        stages, stage_unlinks, reservations, close_calls, zip_opens = [], [], [], [], []
        original_link, original_open, original_close = os.link, os.open, os.close
        original_replace, original_unlink = Path.replace, Path.unlink

        def export_content(resolver, selections, content, **kwargs):
            content.mkdir()
            (content / "SKILL.md").write_bytes(b"# Example\n")
            return 1, 0, 0, 0

        def link(source, target):
            self.assertEqual(target, zip_path)
            stages.append(source)
            if failure == "link cleanup":
                return original_link(source, target)
            if failure == "reservation conflict":
                target.write_bytes(b"previous result")
            raise PermissionError("Hard links unsupported")

        def open_file(path, flags, *args, **kwargs):
            if Path(path) != zip_path:
                return original_open(path, flags, *args, **kwargs)
            zip_opens.append(flags)
            fd = original_open(path, flags, *args, **kwargs)
            reservations.append((fd, os.fstat(fd)))
            return fd

        def close(fd):
            original_close(fd)
            if reservations and fd == reservations[-1][0]:
                close_calls.append(fd)
                if failure == "reservation close":
                    raise OSError("Reserved descriptor close failed")

        def replace(source, target):
            if target != zip_path:
                return original_replace(source, target)
            self.assertNotEqual(failure, "reservation close")
            self.assertEqual(target.read_bytes(), b"")
            if failure == "before rename":
                raise KeyboardInterrupt
            if failure in {"after rename", "after rename reused"}:
                original_replace(source, target)
                if failure == "after rename reused":
                    source.write_bytes(b"unrelated staging name")
                raise KeyboardInterrupt
            raise OSError("Primary ZIP publication failure")

        def unlink(path, *args, **kwargs):
            if path in stages:
                stage_unlinks.append(path)
                if failure in {"replace cleanup", "link cleanup"}:
                    raise PermissionError("Secondary staging unlink failure")
            return original_unlink(path, *args, **kwargs)

        with (
            mock.patch.object(subject, "check_github_setup"),
            mock.patch.object(subject, "install_interrupt_handlers"),
            mock.patch.object(subject, "Repository"),
            mock.patch.object(subject, "ContentResolver") as resolver,
            mock.patch.object(subject, "write_export", side_effect=export_content),
            mock.patch.object(subject.os, "link", link),
            mock.patch.object(subject.os, "open", open_file),
            mock.patch.object(subject.os, "close", close),
            mock.patch.object(Path, "replace", replace),
            mock.patch.object(Path, "unlink", unlink),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            resolver.return_value.plan.return_value = ([], [(None, ("SKILL.md",))])
            result = subject.main(
                [
                    "https://github.com/example/repo",
                    ".",
                    "--zip-only",
                    "--output",
                    str(destination),
                ]
            )

        diagnostic = stderr.getvalue()
        self.assertNotIn("Download complete:", stdout.getvalue())
        self.assertNotIn(f"ZIP: {zip_path}", stdout.getvalue() + diagnostic)
        self.assertTrue(destination.is_dir(), diagnostic)
        self.assertEqual((destination / "SKILL.md").read_bytes(), b"# Example\n")
        self.assertEqual(len(stages), 1)
        if failure != "link cleanup":
            self.assertEqual(len(zip_opens), 1)
            self.assertTrue(zip_opens[0] & os.O_EXCL)
        self.assertEqual(close_calls, [fd for fd, _ in reservations])
        return (
            result,
            diagnostic,
            destination,
            zip_path,
            stages[0],
            stage_unlinks,
            reservations,
        )

    def _assert_kept_reservation(self, zip_path, reservations):
        self.assertEqual(len(reservations), 1)
        self.assertTrue(os.path.samestat(zip_path.lstat(), reservations[0][1]))
        self.assertEqual(zip_path.read_bytes(), b"")

    def _assert_published_zip(self, zip_path):
        with zipfile.ZipFile(zip_path) as archive:
            self.assertEqual(archive.namelist(), ["export/", "export/SKILL.md"])
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("export/SKILL.md"), b"# Example\n")

    def test_zip_reservation_close_error_keeps_folder_and_empty_zip(self):
        rc, error, folder, archive, stage, unlinks, reservations = (
            self._run_zip_publication("reservation close")
        )
        self.assertEqual(rc, 1)
        self.assertIn("Error: Reserved descriptor close failed", error)
        self.assertIn(f"{archive} was left untouched by cleanup", error)
        self.assertIn(f"Export kept: {folder}", error)
        self._assert_kept_reservation(archive, reservations)
        self.assertEqual(unlinks, [stage])
        self.assertFalse(stage.exists())

    def test_zip_interrupt_before_fallback_rename_keeps_reservation(self):
        rc, error, folder, archive, stage, unlinks, reservations = (
            self._run_zip_publication("before rename")
        )
        self.assertEqual(rc, 130)
        self.assertIn("Download interrupted.", error)
        self.assertIn(f"{archive} was left untouched by cleanup", error)
        self.assertIn(f"Export kept: {folder}", error)
        self._assert_kept_reservation(archive, reservations)
        self.assertEqual(unlinks, [stage])
        self.assertFalse(stage.exists())

    def test_zip_interrupt_after_fallback_rename_never_unlinks_old_name(self):
        for failure in ("after rename", "after rename reused"):
            with (
                self.subTest(failure=failure),
                tempfile.TemporaryDirectory(dir=self.root) as case_root,
                mock.patch.object(self, "root", Path(case_root)),
            ):
                rc, error, folder, archive, stage, unlinks, _ = (
                    self._run_zip_publication(failure)
                )
                self.assertEqual(rc, 130)
                self.assertIn("Download interrupted.", error)
                self.assertIn(f"{archive} was left untouched by cleanup", error)
                self.assertIn(f"Export kept: {folder}", error)
                self.assertEqual(unlinks, [])
                self._assert_published_zip(archive)
                if failure == "after rename reused":
                    self.assertEqual(stage.read_bytes(), b"unrelated staging name")
                else:
                    self.assertFalse(stage.exists())

    def test_zip_primary_error_survives_staging_unlink_error(self):
        rc, error, folder, archive, stage, unlinks, reservations = (
            self._run_zip_publication("replace cleanup")
        )
        self.assertEqual(rc, 1)
        self.assertIn("Error: Primary ZIP publication failure", error)
        self.assertIn(
            f"Could not clean ZIP staging file {stage}: Secondary staging unlink failure",
            error,
        )
        self.assertIn(f"{archive} was left untouched by cleanup", error)
        self.assertIn(f"Export kept: {folder}", error)
        self._assert_kept_reservation(archive, reservations)
        self.assertEqual(unlinks, [stage])
        self._assert_published_zip(stage)

    def test_zip_exclusive_reservation_refuses_post_preflight_conflict(self):
        rc, error, _, archive, stage, unlinks, reservations = self._run_zip_publication(
            "reservation conflict"
        )
        self.assertEqual(rc, 1)
        self.assertIn("File exists", error)
        self.assertIn(str(archive), error)
        self.assertEqual(archive.read_bytes(), b"previous result")
        self.assertEqual(reservations, [])
        self.assertEqual(unlinks, [stage])
        self.assertFalse(stage.exists())

    def test_zip_link_success_with_unlink_error_reports_both_paths(self):
        rc, error, folder, archive, stage, unlinks, _ = self._run_zip_publication(
            "link cleanup"
        )
        self.assertEqual(rc, 1)
        self.assertIn(f"Error: Verified ZIP was published at {archive}", error)
        self.assertIn(
            f"could not be removed at {stage}: Secondary staging unlink failure",
            error,
        )
        self.assertIn(f"Export kept: {folder}", error)
        self.assertEqual(unlinks, [stage])
        self.assertTrue(os.path.samefile(stage, archive))
        self._assert_published_zip(archive)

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
        self.assertIn("Missing parent folders are created", flat)
        self.assertIn("With --no-zip alone, an existing DIR.zip is ignored", flat)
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
                directory = Path(temporary) / f"skill-{index}"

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
                ):
                    result = subject.main(
                        [
                            "https://github.com/example/repo",
                            "skill",
                            "-o",
                            str(directory),
                            *flags,
                        ]
                    )
                self.assertEqual(result, 0)
                self.assertFalse(directory.exists())
                with zipfile.ZipFile(
                    directory.with_name(directory.name + ".zip")
                ) as archive:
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
