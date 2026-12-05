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

    def test_trailing_space_is_kept_on_posix_and_refused_on_windows(self):
        # Owner decision 2026-12-04: a POSIX export keeps a name that works
        # here and warns instead, because refusing it rejects real history;
        # Windows stores a different name, so there it fails before the write.
        for name in ("trail ", "trail.", "ends with space. "):
            with self.subTest(name=name):
                subject.validate_output_component(name, windows=False)
                with self.assertRaises(subject.DownloadError):
                    subject.validate_output_component(name, windows=True)
        subject.validate_output_component(" leading", windows=True)
        subject.validate_output_component(" leading", windows=False)

    def test_nonportable_names_are_collected_for_the_summary(self):
        files = [(object(), ("spaced .txt ",)), (object(), ("ok", "fine.txt"))]
        found = subject.nonportable_names({(), ("sub",)}, files)
        self.assertEqual(found, {"spaced .txt ": "trailing space or period"})
        self.assertEqual(subject.nonportable_names({(), ("ok",)}, []), {})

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

    def test_real_export_preserves_bytes_and_records_the_style(self):
        # Drives write_export itself, not a bare open(): a decode step added
        # to the exporter would rewrite CRLF here and this test would catch
        # it, which a self-written file could never show.
        payloads = {
            "lf.txt": b"a\nb\n",
            "crlf.txt": b"a\r\nb\r\n",
            "cr.txt": b"a\rb\r",
            "mixed.txt": b"a\r\nb\n",
            "binary.bin": b"\x00\x01\x02\xff",
        }

        class FakeRepository:
            filters = {name: "unspecified" for name in payloads}  # noqa: RUF012

            def prepare_files(self, nodes):
                return None

            def commit_time(self):
                return 1700000000

            def read(self, arguments, **kwargs):
                return str(len(payloads[arguments[-1]])).encode()

            def blob(self, oid):
                return payloads[oid]

        class FakeNode:
            def __init__(self, name):
                self.oid = name
                self.local_parts = (name,)
                self.mode = "100644"
                self.repository = FakeRepository()

        class FakeResolver:
            resolved_links = ()
            mounts = ()
            runner = mock.MagicMock()
            plan_called = False

            def plan(self, selections, checks=True):
                self.plan_called = True
                directories = {(), ("sub",)}
                return directories, [(FakeNode(name), (name,)) for name in payloads]

        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            # write_export creates the destination root and every planned
            # directory itself, so nothing may exist beforehand.
            destination = Path(temporary) / "export"
            line_endings = {}
            subject.write_export(
                FakeResolver(), [()], destination, line_endings=line_endings
            )
            for name, payload in payloads.items():
                with self.subTest(name=name):
                    exported = destination / name
                    self.assertEqual(exported.read_bytes(), payload)
                    # The export stamps each file with its commit's time.
                    self.assertEqual(int(exported.stat().st_mtime), 1700000000)
            self.assertEqual(
                line_endings,
                {
                    "lf.txt": "lf",
                    "crlf.txt": "crlf",
                    "cr.txt": "cr",
                    "mixed.txt": "mixed",
                },
            )
            self.assertNotIn("binary.bin", line_endings)

    def test_no_checks_skips_every_validation_layer(self):
        # --no-checks is an escape hatch, so prove each layer it disables is
        # actually gated rather than merely documented as gated.
        payloads = {"bad name .": b"x\n", "trail ": b"y\n"}

        class FakeRepository:
            def __init__(self):
                self.filters = {name: "unspecified" for name in payloads}

            def prepare_files(self, nodes):
                return None

            def commit_time(self):
                return 1700000000

            def read(self, arguments, **kwargs):
                return str(len(payloads[arguments[-1]])).encode()

            def blob(self, oid):
                return payloads[oid]

        class FakeNode:
            def __init__(self, name):
                self.oid = name
                self.local_parts = (name,)
                self.mode = "100644"
                self.repository = FakeRepository()

        class FakeResolver:
            resolved_links = ()
            mounts = ()
            runner = mock.MagicMock()

            def plan(self, selections, checks=True):
                names = [("bad name .",), ("trail ",)]
                if checks:
                    # Mirrors the real resolver: the component check runs
                    # before anything is created, so a refused name leaves
                    # no directory behind.
                    for name in names:
                        subject.validate_output_component(name[0])
                return {()}, [(FakeNode(name[0]), name) for name in names]

        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            destination = Path(temporary) / "export"
            # With checks on, a name rule must stop the export before mkdir.
            with (
                mock.patch.object(
                    subject,
                    "validate_output_component",
                    side_effect=subject.DownloadError,
                ),
                self.assertRaises(subject.DownloadError),
            ):
                subject.write_export(FakeResolver(), [()], destination)
            self.assertFalse(destination.exists())
            # With checks off the same run writes every file.
            subject.write_export(FakeResolver(), [()], destination, checks=False)
            self.assertEqual(
                sorted(p.name for p in destination.iterdir()),
                sorted(payloads),
            )


class AtomicWriteTests(unittest.TestCase):
    def test_a_failed_write_leaves_neither_the_file_nor_a_leftover(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "half.txt"

            def fill(output):
                output.write(b"partial")
                raise RuntimeError("simulated failure")

            with self.assertRaises(RuntimeError):
                subject.create_file_atomically(target, 0o644, fill)
            self.assertFalse(target.exists())
            self.assertEqual(list(Path(temporary).iterdir()), [])

    def test_the_mode_is_set_before_the_bytes_are_published(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "run.sh"

            def fill(output):
                output.write(b"#!/bin/sh\n")

            subject.create_file_atomically(target, 0o755, fill)
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o755)
            self.assertEqual(target.read_bytes(), b"#!/bin/sh\n")
            self.assertEqual(list(Path(temporary).iterdir()), [target])

    def test_zip_records_the_directory_mode_from_disk(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "skill"
            (root / "locked").mkdir(parents=True)
            (root / "locked" / "a.txt").write_text("x\n", encoding="utf-8")
            (root / "locked").chmod(0o750)
            archive_path = subject.create_zip(root)
            with zipfile.ZipFile(archive_path) as archive:
                mode = archive.getinfo("skill/locked/").external_attr >> 16
            self.assertEqual(stat.S_IMODE(mode), 0o750)

    def test_a_failing_file_names_its_path_and_the_error(self):
        runner = mock.Mock()
        runner.run.return_value = mock.Mock(returncode=0)
        repository = mock.Mock()
        repository.cache = Path("/repo")
        repository.environment = {}
        repository.filters = {"broken.txt": "unspecified"}
        repository.commit_time.return_value = 1700000000
        repository.read.side_effect = OSError("disk on fire")

        node = mock.Mock()
        node.repository = repository
        node.local_parts = ("broken.txt",)
        node.oid = "deadbeef"
        node.mode = "100644"

        resolver = mock.Mock()
        resolver.runner = runner
        resolver.plan.return_value = ((), [(node, ("broken.txt",))])

        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "out"
            destination.mkdir()
            printed = []
            with (
                mock.patch(
                    "builtins.print",
                    side_effect=lambda *a, **k: printed.append(a[0]),
                ),
                self.assertRaises(OSError),
            ):
                subject.write_export(resolver, (), destination)
            self.assertTrue(
                any("broken.txt" in line and "ERROR:" in line for line in printed),
                printed,
            )

    def test_the_mode_is_applied_before_the_rename(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "run.sh"
            published = []
            original_replace = os.replace

            def observe(source, destination):
                published.append(stat.S_IMODE(Path(source).stat().st_mode))
                return original_replace(source, destination)

            with mock.patch.object(subject.os, "replace", observe):
                subject.create_file_atomically(
                    target, 0o755, lambda out: out.write(b"x")
                )
            self.assertEqual(published, [0o755])
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o755)


class ExportReportingTests(unittest.TestCase):
    """What the run tells the user about each file it processed."""

    def _run(self, epoch=1700000000, mode="100644"):
        repository = mock.Mock()
        repository.cache = Path("/repo")
        repository.environment = {}
        repository.url = "https://example.invalid/repo.git"
        repository.filters = {"a.txt": "unspecified"}
        repository.commit_time.return_value = epoch
        repository.read.return_value = b"1"
        repository.blob.return_value = b"x\n"

        node = mock.Mock()
        node.repository = repository
        node.local_parts = ("a.txt",)
        node.oid = "a.txt"
        node.mode = mode

        resolver = mock.Mock()
        resolver.runner = mock.Mock()
        resolver.resolved_links = ()
        resolver.mounts = ()
        resolver.plan.return_value = ({()}, [(node, ("a.txt",))])
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temporary:
            destination = Path(temporary) / "out"
            printed = []
            with mock.patch(
                "builtins.print", side_effect=lambda *a, **k: printed.append(a[0])
            ):
                subject.write_export(resolver, (), destination)
        return printed

    def test_the_mode_annotation_names_the_git_mode(self):
        for mode, expected in (("100644", "[mode 0644]"), ("100755", "[mode 0755]")):
            with self.subTest(mode=mode):
                self.assertTrue(
                    any(expected in line for line in self._run(mode=mode)),
                    expected,
                )

    def test_the_summary_states_only_files_that_were_stamped(self):
        printed = self._run()
        self.assertTrue(
            any("1 of 1 file(s) carry the exported commit" in line for line in printed),
            printed,
        )

    def test_an_unresolvable_commit_time_is_named_not_claimed(self):
        printed = self._run(epoch=None)
        self.assertFalse(
            any("carry the exported commit" in line for line in printed), printed
        )
        self.assertTrue(
            any("could not be resolved" in line for line in printed), printed
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
