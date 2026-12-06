# SPDX-License-Identifier: MIT
"""Real local Git LFS checks, without network or account credentials."""

import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT.parent / "github_download.py"
sys.path.insert(0, str(ROOT.parent))
from github_download import hydrate_lfs_pointer, parse_lfs_pointer

# A hung fixture Git or CLI child must fail the check, never wedge the suite.
LFS_TIMEOUT = 300


class LFSChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="lfs-tests-", dir=ROOT)
        cls.work = Path(cls.temp.name)
        cls.source = cls.work / "source"
        cls.source.mkdir()
        cls.config = cls.work / "empty.gitconfig"
        cls.config.write_text("")
        cls.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "GH_", "GITHUB_"))
        }
        cls.env.update(
            GIT_CONFIG_GLOBAL=str(cls.config),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GH_CONFIG_DIR=str(cls.work / "empty-gh"),
            GH_NO_UPDATE_NOTIFIER="1",
        )
        # These fixtures intentionally use local file remotes for nested repos.
        # Enable that transport only in this isolated test configuration.
        cls.git(
            cls.work,
            "config",
            "--file",
            str(cls.config),
            "protocol.file.allow",
            "always",
        )
        cls.git(cls.source, "init", "-b", "main")
        cls.git(cls.source, "config", "user.name", "LFS Test")
        cls.git(cls.source, "config", "user.email", "test@example.invalid")
        cls.git(cls.source, "config", "commit.gpgsign", "false")
        cls.git(cls.source, "config", "uploadpack.allowFilter", "true")
        cls.git(cls.source, "lfs", "install", "--local")
        cls.git(cls.source, "lfs", "track", "*.bin")
        cls.payload = bytes(range(256)) * 8192
        (cls.source / "selected.bin").write_bytes(cls.payload)
        (cls.source / "unselected.bin").write_bytes(b"not selected" * 1024)
        (cls.source / "skill").mkdir()
        (cls.source / "skill/SKILL.md").write_text("# Complete example\n")
        (cls.source / "skill/model-link.bin").symlink_to("../selected.bin")
        cls.git(cls.source, "add", ".")
        cls.git(cls.source, "commit", "-m", "LFS files")
        cls.pointer = cls.git(cls.source, "show", "HEAD:selected.bin")
        cls.unselected = parse_lfs_pointer(
            cls.git(cls.source, "show", "HEAD:unselected.bin")
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def git(cls, cwd, *arguments):
        return subprocess.run(
            ["git", *arguments],
            cwd=cwd,
            env=cls.env,
            capture_output=True,
            check=True,
            timeout=LFS_TIMEOUT,
        ).stdout

    def make_bare(self, name):
        bare = self.work / name
        self.git(
            self.work, "clone", "--bare", "--depth=1", self.source.as_uri(), str(bare)
        )
        return bare

    def run_cli(self, repository, selection, name, extra=(), expected=0):
        destination = self.work / name
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                repository.as_uri(),
                selection,
                "--output",
                str(destination),
                *extra,
            ],
            env=self.env,
            capture_output=True,
            check=False,
            timeout=LFS_TIMEOUT,
        )
        self.assertEqual(
            result.returncode,
            expected,
            result.stdout.decode(errors="replace")
            + result.stderr.decode(errors="replace"),
        )
        return destination, result

    def test_bare_smudge_streams_selected_object_only(self):
        bare = self.make_bare("bare")
        destination = self.work / "restored.bin"
        count = hydrate_lfs_pointer(
            bare, self.pointer, "selected.bin", destination, env=self.env
        )
        self.assertEqual(count, len(self.payload))
        self.assertEqual(destination.read_bytes(), self.payload)
        missing_cache = (
            bare
            / "lfs"
            / "objects"
            / self.unselected.oid[:2]
            / self.unselected.oid[2:4]
            / self.unselected.oid
        )
        self.assertFalse(missing_cache.exists())

    def test_bare_smudge_preserves_reused_staging_path(self):
        bare = self.make_bare("reused-staging")
        destination = self.work / "restored-reused-staging.bin"
        sentinel = b"reused staging path"
        staging_paths = []
        original_replace = Path.replace

        def replace(source, target):
            result = original_replace(source, target)
            if Path(target) == destination:
                # Simulate another writer claiming the old name after publication.
                source.write_bytes(sentinel)
                staging_paths.append(source)
            return result

        with patch.object(Path, "replace", replace):
            hydrate_lfs_pointer(
                bare, self.pointer, "selected.bin", destination, env=self.env
            )

        self.assertEqual(destination.read_bytes(), self.payload)
        self.assertEqual(len(staging_paths), 1)
        self.assertTrue(staging_paths[0].is_file())
        self.assertEqual(staging_paths[0].read_bytes(), sentinel)

    def test_bare_smudge_removes_staging_file_when_replace_fails(self):
        # TRDD-0TGU9F6R: cleanup is disarmed only after a successful replace,
        # so a failed publication must still remove the task-owned staging file.
        bare = self.make_bare("failed-replace")
        destination = self.work / "restored-failed-replace.bin"
        staging_paths = []
        original_replace = Path.replace

        def replace(source, target):
            if Path(target) != destination:
                return original_replace(source, target)
            staging_paths.append(Path(source))
            self.assertEqual(Path(source).read_bytes(), self.payload)
            raise OSError("forced replace failure")

        with (
            patch.object(Path, "replace", replace),
            self.assertRaisesRegex(OSError, "forced replace failure"),
        ):
            hydrate_lfs_pointer(
                bare, self.pointer, "selected.bin", destination, env=self.env
            )

        self.assertEqual(len(staging_paths), 1)
        self.assertFalse(staging_paths[0].exists())
        self.assertFalse(destination.exists())

    def test_exclusion_and_skip_settings_cannot_leave_pointer(self):
        bare = self.make_bare("excluded")
        self.git(bare, "config", "lfs.fetchinclude", "not-this-file")
        self.git(bare, "config", "lfs.fetchexclude", "*")
        self.git(bare, "config", "lfs.skipdownloaderrors", "true")
        env = dict(self.env, GIT_LFS_SKIP_SMUDGE="1", GIT_LFS_SKIP_DOWNLOAD_ERRORS="1")
        destination = self.work / "restored-excluded.bin"
        hydrate_lfs_pointer(bare, self.pointer, "selected.bin", destination, env=env)
        self.assertEqual(destination.read_bytes(), self.payload)

    def test_lfsconfig_is_read_from_bare_head(self):
        custom = self.work / "custom-source"
        self.git(self.work, "clone", "--no-checkout", self.source.as_uri(), str(custom))
        self.git(custom, "config", "user.name", "LFS Test")
        self.git(custom, "config", "user.email", "test@example.invalid")
        self.git(custom, "config", "commit.gpgsign", "false")
        (custom / ".lfsconfig").write_text(
            "[lfs]\n\turl = "
            + self.source.as_uri()
            + "\n\tfetchinclude = no-match\n\tfetchexclude = *\n"
        )
        self.git(custom, "read-tree", "HEAD")
        self.git(custom, "add", ".lfsconfig")
        self.git(custom, "commit", "-m", "Custom LFS endpoint")
        bare = self.work / "config-bare"
        self.git(self.work, "clone", "--bare", "--depth=1", custom.as_uri(), str(bare))
        # Origin has no LFS objects. Successful smudge proves .lfsconfig wins.
        self.assertFalse((custom / ".git/lfs/objects").exists())
        destination = self.work / "restored-custom.bin"
        hydrate_lfs_pointer(
            bare, self.pointer, "selected.bin", destination, env=self.env
        )
        self.assertEqual(destination.read_bytes(), self.payload)

    def test_missing_object_is_failure_and_no_output(self):
        bare = self.make_bare("missing")
        oid = hashlib.sha256(b"unavailable").hexdigest()
        pointer = f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize 11\n".encode()
        destination = self.work / "missing.bin"
        with self.assertRaises(subprocess.CalledProcessError):
            hydrate_lfs_pointer(bare, pointer, "missing.bin", destination, env=self.env)
        self.assertFalse(destination.exists())

    def test_pointer_parsing_and_extension_hash_selection(self):
        oid = hashlib.sha256(b"stored").hexdigest()
        original = hashlib.sha256(b"original").hexdigest()
        pointer = (
            f"version https://git-lfs.github.com/spec/v1\n"
            f"ext-0-decompress sha256:{original}\n"
            f"oid sha256:{oid}\nsize 6\n"
        ).encode()
        parsed = parse_lfs_pointer(pointer)
        self.assertEqual(parsed.original_oid, original)
        self.assertTrue(parsed.has_extensions)
        self.assertIsNone(parse_lfs_pointer(b"ordinary contents"))
        with self.assertRaises(ValueError):
            parse_lfs_pointer(b"version https://git-lfs.github.com/spec/v1\nsize 1\n")

    def test_registered_lfs_extension_and_missing_extension(self):
        bare = self.make_bare("extension")
        extension = self.work / "compression_extension.py"
        extension.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\nimport zlib\n"
            "data = sys.stdin.buffer.read()\n"
            "operation = zlib.compress if sys.argv[1] == 'clean' else zlib.decompress\n"
            "sys.stdout.buffer.write(operation(data))\n"
        )
        self.git(
            bare,
            "config",
            "lfs.extension.compress.clean",
            shlex.join([sys.executable, str(extension), "clean"]),
        )
        self.git(
            bare,
            "config",
            "lfs.extension.compress.smudge",
            shlex.join([sys.executable, str(extension), "smudge"]),
        )
        self.git(bare, "config", "lfs.extension.compress.priority", "0")
        pointer = subprocess.run(
            ["git", "lfs", "clean", "--", "extension.bin"],
            cwd=bare,
            env=self.env,
            input=self.payload,
            capture_output=True,
            check=True,
            timeout=LFS_TIMEOUT,
        ).stdout
        parsed = parse_lfs_pointer(pointer)
        self.assertTrue(parsed.has_extensions)
        self.assertNotEqual(parsed.size, len(self.payload))
        destination = self.work / "extension-restored.bin"
        hydrate_lfs_pointer(bare, pointer, "extension.bin", destination, env=self.env)
        self.assertEqual(destination.read_bytes(), self.payload)
        self.git(bare, "config", "--remove-section", "lfs.extension.compress")
        missing = self.work / "extension-missing.bin"
        with self.assertRaises(subprocess.CalledProcessError):
            hydrate_lfs_pointer(bare, pointer, "extension.bin", missing, env=self.env)
        self.assertFalse(missing.exists())

    def test_cli_selected_symlink_to_lfs_with_root_attributes_outside_selection(self):
        destination, result = self.run_cli(self.source, "skill", "cli-links")
        target = destination / "skill/model-link.bin"
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.read_bytes(), self.payload)
        self.assertNotIn(
            ".gitattributes", {item.name for item in destination.iterdir()}
        )
        with zipfile.ZipFile(
            destination.with_name(destination.name + ".zip")
        ) as archive:
            self.assertEqual(
                archive.read("cli-links/skill/model-link.bin"), self.payload
            )
            self.assertTrue(
                all(".git" not in Path(name).parts for name in archive.namelist())
            )
        self.assertIn(b"1 symlinks resolved", result.stdout)
        self.assertIn(b"1 LFS files", result.stdout)

    def test_cli_lfsconfig_outside_selection_in_no_checkout_index(self):
        custom = self.work / "cli-custom-source"
        self.git(self.work, "clone", "--no-checkout", self.source.as_uri(), str(custom))
        self.git(custom, "config", "user.name", "LFS Test")
        self.git(custom, "config", "user.email", "test@example.invalid")
        self.git(custom, "config", "commit.gpgsign", "false")
        self.git(custom, "config", "uploadpack.allowFilter", "true")
        self.git(custom, "read-tree", "HEAD")
        (custom / ".lfsconfig").write_text(
            "[lfs]\n\turl = "
            + self.source.as_uri()
            + "\n\tfetchinclude = no-match\n\tfetchexclude = *\n"
        )
        self.git(custom, "add", ".lfsconfig")
        self.git(custom, "commit", "-m", "Use separate LFS endpoint")
        self.assertFalse((custom / ".git/lfs/objects").exists())
        destination, _ = self.run_cli(
            custom, "skill", "cli-config", extra=("--no-zip",)
        )
        self.assertEqual(
            (destination / "skill/model-link.bin").read_bytes(), self.payload
        )

    def test_cli_nested_submodule_lfs(self):
        def create(name):
            repository = self.work / name
            repository.mkdir()
            self.git(repository, "init", "-b", "main")
            self.git(repository, "config", "user.name", "LFS Test")
            self.git(repository, "config", "user.email", "test@example.invalid")
            self.git(repository, "config", "commit.gpgsign", "false")
            self.git(repository, "config", "uploadpack.allowFilter", "true")
            return repository

        middle = create("lfs-middle")
        self.git(
            middle,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            self.source.as_uri(),
            "nested-lfs",
        )
        self.git(middle, "commit", "-am", "Nested LFS module")
        outer = create("lfs-outer")
        self.git(
            outer,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            middle.as_uri(),
            "skill/reference",
        )
        self.git(outer, "commit", "-am", "Outer module")
        destination, result = self.run_cli(
            outer, "skill/reference/nested-lfs/skill", "cli-nested-lfs"
        )
        target = destination / "skill/reference/nested-lfs/skill/model-link.bin"
        self.assertEqual(target.read_bytes(), self.payload)
        self.assertIn(b"2 submodules", result.stdout)
        self.assertIn(b"1 LFS files", result.stdout)

    def test_cli_missing_lfs_payload_publishes_neither_folder_nor_zip(self):
        custom = self.work / "cli-missing-source"
        self.git(self.work, "clone", "--no-checkout", self.source.as_uri(), str(custom))
        self.git(custom, "config", "user.name", "LFS Test")
        self.git(custom, "config", "user.email", "test@example.invalid")
        self.git(custom, "config", "commit.gpgsign", "false")
        self.git(custom, "read-tree", "HEAD")
        (custom / "broken.bin").write_bytes(
            b"version https://git-lfs.github.com/spec/v1\noid sha256:"
            + hashlib.sha256(b"unavailable").hexdigest().encode()
            + b"\nsize 11\n"
        )
        self.git(custom, "add", "broken.bin")
        self.git(custom, "commit", "-m", "Unavailable LFS reference")
        destination, _ = self.run_cli(
            custom, "broken.bin", "cli-missing-lfs", expected=1
        )
        self.assertFalse(destination.exists())
        self.assertFalse(destination.with_name(destination.name + ".zip").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
