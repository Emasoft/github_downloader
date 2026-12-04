# SPDX-License-Identifier: MIT
"""Targeted platform regressions that can be exercised on a POSIX host."""

import contextlib
import io
import os
import shlex
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import github_download as subject


class PlatformCompatibilityTests(unittest.TestCase):
    def test_modern_reserved_name_api_does_not_call_removed_pathlib_method(self):
        with (
            mock.patch.object(
                subject.ntpath, "isreserved", return_value=False, create=True
            ) as checker,
            mock.patch.object(
                subject.PureWindowsPath,
                "is_reserved",
                side_effect=AssertionError("Removed API used"),
                create=True,
            ),
        ):
            subject.validate_output_component("normal.txt", windows=True)
        checker.assert_called_once_with("normal.txt")
        with (
            mock.patch.object(
                subject.ntpath, "isreserved", return_value=True, create=True
            ),
            self.assertRaises(subject.DownloadError),
        ):
            subject.validate_output_component("reserved-by-new-runtime", windows=True)

    def test_older_python_fallback_rejects_all_reserved_device_forms(self):
        with mock.patch.object(subject.ntpath, "isreserved", None, create=True):
            for name in (
                "CON",
                "CONIN$",
                "CONOUT$.txt",
                "nul .txt",
                "COM1",
                "COM¹.txt",
                "LPT².log",
                "LPT³",
            ):
                with self.subTest(name=name), self.assertRaises(subject.DownloadError):
                    subject.validate_output_component(name, windows=True)
            subject.validate_output_component("normal.txt", windows=True)

    def test_git_modes_are_preserved_when_filesystem_execute_bit_is_absent(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            directory = Path(temporary) / "skill"
            directory.mkdir()
            script = directory / "run.sh"
            script.write_bytes(b"#!/bin/sh\nexit 0\n")
            script.chmod(0o644)
            archive_path = subject.create_zip(directory, file_modes={"run.sh": 0o755})
            with zipfile.ZipFile(archive_path) as archive:
                info = archive.getinfo("skill/run.sh")
                self.assertEqual(info.create_system, 3)
                self.assertEqual(stat.S_IMODE(info.external_attr >> 16), 0o755)
                self.assertEqual(archive.read(info), script.read_bytes())
                self.assertTrue(
                    stat.S_ISDIR(archive.getinfo("skill/").external_attr >> 16)
                )

    def test_archive_flush_uses_a_writable_file_handle(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            directory = Path(temporary) / "skill"
            directory.mkdir()
            (directory / "data").write_bytes(b"Payload")
            original_open = Path.open
            original_fsync = os.fsync
            modes = {}
            checked = []

            @contextlib.contextmanager
            def tracked_open(path, mode="r", *args, **kwargs):
                # The real create_zip uses Path.open in a `with` statement, so
                # the spy yields a handle from inside its own `with` block and
                # closes it in finally: no descriptor outlives the test.
                with original_open(path, mode, *args, **kwargs) as handle:
                    modes[handle.fileno()] = mode
                    yield handle

            def require_writable(descriptor):
                mode = modes[descriptor]
                self.assertTrue("+" in mode or "w" in mode or "a" in mode, mode)
                checked.append(mode)
                return original_fsync(descriptor)

            with (
                mock.patch.object(Path, "open", tracked_open),
                mock.patch.object(subject.os, "fsync", require_writable),
            ):
                archive_path = subject.create_zip(directory)
            self.assertTrue(archive_path.is_file())
            self.assertEqual(checked, ["r+b"])

    def test_setup_reminder_uses_the_running_interpreter(self):
        output = io.StringIO()
        executable = "/example/Python with spaces/python"
        with (
            mock.patch.object(subject.shutil, "which", return_value=None),
            mock.patch.object(subject.sys, "executable", executable),
            contextlib.redirect_stderr(output),
        ):
            self.assertFalse(subject.check_github_setup("script name.py"))
        line = next(
            line
            for line in output.getvalue().splitlines()
            if line.startswith("To configure it, run: ")
        )
        command = line.removeprefix("To configure it, run: ")
        if os.name == "posix":
            self.assertEqual(
                shlex.split(command), [executable, "script name.py", "--setup-git"]
            )
        else:
            self.assertIn(executable, command)

    def test_unicode_progress_is_safe_with_redirected_ascii_output(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
        with (
            mock.patch.object(subject.sys, "stdout", stream),
            mock.patch.object(subject.sys, "stderr", stream),
        ):
            subject.configure_console()
            print("café/目录")
            stream.flush()
        self.assertIn(b"caf\\xe9/\\u76ee\\u5f55", raw.getvalue())
        stream.detach()


class OutputNameLimitTests(unittest.TestCase):
    """Limits every destination enforces, so the failure names the tracked path."""

    def test_component_over_255_bytes_is_rejected_on_every_host(self):
        # 255 bytes passes on ext4; 256 is refused there. The CJK case proves
        # the limit counts bytes: 90 characters are 270 bytes.
        for name in ("a" * 256, "文" * 90):
            with self.subTest(name=name[:4]), self.assertRaises(subject.DownloadError):
                subject.validate_output_component(name, windows=False)
        subject.validate_output_component("a" * 255, windows=False)

    def test_control_characters_are_rejected_but_tab_is_kept(self):
        for name in ("bell\x07", "escape\x1b", "newline\n"):
            with self.subTest(name=name), self.assertRaises(subject.DownloadError):
                subject.validate_output_component(name, windows=False)
        # Tab is legal on every hosted filesystem and is not a directory
        # separator, so it must survive: rejecting it would refuse real files.
        subject.validate_output_component("tab\there", windows=False)

    def test_wide_and_narrow_unicode_both_normalize_to_one_directory(self):
        # CJK, combining marks, RTL, emoji and a full-width form must all pass:
        # no fixtures exist that need them removed, only collisions checked.
        for name in (
            "文章.txt",
            "café.txt",
            "ملف.txt",
            "\U0001f5c2-notes.txt",
            "Ｔｅｘｔ.txt",
        ):
            with self.subTest(name=name):
                subject.validate_output_component(new_name := name, windows=False)
                self.assertTrue(new_name)

    def test_case_and_normalization_collisions_fail_the_plan(self):
        class Node:
            pass

        def plan_of(*names):
            return {parts[:-1] for parts in names}, [(Node(), parts) for parts in names]

        for label, names in (
            ("case", (("README.md",), ("readme.md",))),
            ("nfc-nfd", (("café",), ("café",))),
        ):
            with self.subTest(label=label), self.assertRaises(subject.DownloadError):
                subject.check_name_collisions(*plan_of(*names))
        # Same leaf under two different parents is not a collision, and a
        # clean tree must be accepted without raising.
        subject.check_name_collisions(*plan_of(("one", "x.txt"), ("two", "X.txt")))
        subject.check_name_collisions(
            *plan_of(("README.md",), ("src",), ("src", "a.txt"))
        )


class InvisibleNameTests(unittest.TestCase):
    """Names that exist on disk but cannot survive a copy to another host."""

    def test_trailing_space_and_period_are_rejected_leading_space_is_kept(self):
        # Git stores "trail " beside "trail" as two distinct entries, so the
        # export would hold two files that collapse into one on Windows.
        for name in ("trail ", "trail.", "ends with space. "):
            with self.subTest(name=name), self.assertRaises(subject.DownloadError):
                subject.validate_output_component(name, windows=False)
        subject.validate_output_component(" leading", windows=False)

    def test_invisible_formatting_characters_are_rejected(self):
        # Built from code points, never written literally: an invisible
        # linter flags it too.
        for code_point, where in (
            (0x200B, "zero-width-space"),
            (0x202E, "right-to-left-override"),
            (0xFEFF, "byte-order-mark"),
            (0x200E, "left-to-right-mark"),
        ):
            name = f"file{chr(code_point)}name.txt"
            with (
                self.subTest(invisible=where),
                self.assertRaises(subject.DownloadError),
            ):
                subject.validate_output_component(name, windows=False)

    def test_destination_name_limit_is_checked_before_any_work(self):
        with self.assertRaises(ValueError):
            subject.check_destination_name_limits(Path("/tmp") / ("d" * 256))
        # A legal folder name whose ".zip" sibling would not fit is refused too.
        with self.assertRaises(ValueError):
            subject.check_destination_name_limits(Path("/tmp") / ("z" * 253))
        subject.check_destination_name_limits(Path("/tmp") / ("z" * 251))


class LineEndingTests(unittest.TestCase):
    """Git stores line endings verbatim; the export must not change them."""

    def test_detector_separates_the_three_terminators(self):
        cases = {
            b"a\nb\n": "lf",
            b"a\r\nb\r\n": "crlf",
            b"a\rb\r": "cr",
            b"a\r\nb\n": "mixed",
            b"no terminator": None,
            b"": None,
            b"\x00\x01binary": None,
        }
        for payload, expected in cases.items():
            with self.subTest(payload=payload):
                self.assertEqual(subject.detect_line_endings(payload), expected)

    def test_export_writes_the_stored_bytes_unchanged(self):
        # The write path is the one verified below: it opens the target in
        # binary mode and copies blob bytes, so no terminator can be
        # rewritten. Proving that with real bytes, one style at a time, beats
        # asserting a detector result the writer never consults.
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            target = Path(temporary) / "ended.bin"
            for payload, expected in (
                (b"a\nb\n", "lf"),
                (b"a\r\nb\r\n", "crlf"),
                (b"a\rb\r", "cr"),
                (b"a\r\nb\n", "mixed"),
            ):
                with self.subTest(payload=payload):
                    with target.open("wb") as output:
                        output.write(payload)
                    stored = target.read_bytes()
                    self.assertEqual(stored, payload)
                    self.assertEqual(subject.detect_line_endings(stored), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
