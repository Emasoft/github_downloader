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


if __name__ == "__main__":
    unittest.main(verbosity=2)
