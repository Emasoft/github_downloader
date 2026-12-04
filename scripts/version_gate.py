"""Prepare version and changelog bytes without touching the callers Git state."""

from __future__ import annotations

import os
import re
import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

GIT_CLIFF_VERSION = "2.14.2"
ROOT_VERSION = "0.1.0"
CHANGELOG_HEADER = b"# Changelog\n\n"
_TIMEOUT = 15
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,19})(?:\.(?:0|[1-9][0-9]{0,19})){2}")
_SUMMARY = re.compile(r"[A-Za-z][A-Za-z0-9-]*(?:\([^()]+\))?!?: (?P<description>\S.*)")
_VERSION_LINE = re.compile(
    rb"(?m)^[ \t]*version[ \t]*=[ \t]*(?P<quote>[\x22\x27])"
    rb"(?P<value>[0-9.]+)(?P=quote)[ \t]*(?:\#[^\r\n]*)?\r?$"
)


class VersionGateError(ValueError):
    """Invalid release input or unavailable release tool; safe to display."""


def _version_parts(version: str) -> tuple[int, ...]:
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise VersionGateError("Expected a canonical MAJOR.MINOR.PATCH version.")
    parts = tuple(map(int, version.split(".")))
    if any(part > (1 << 64) - 1 for part in parts):
        raise VersionGateError("Version component is outside the git-cliff range.")
    return parts


def read_project_version(tracked_toml: bytes) -> str:
    """Read project.version from bytes, e.g. the tracked parent pyproject.toml."""
    try:
        version = tomllib.loads(tracked_toml.decode("utf-8"))["project"]["version"]
    except (UnicodeError, tomllib.TOMLDecodeError, KeyError, TypeError):
        raise VersionGateError(
            "Could not read project.version from pyproject.toml."
        ) from None
    _version_parts(version)
    return version


def _replace_project_version(staged: bytes, old: str, new: str) -> bytes:
    if old == new:
        return staged
    # Reparse each candidate so a version line in a comment, string or other
    # table cannot be edited in place of project.version.
    for match in _VERSION_LINE.finditer(staged):
        start, end = match.span("value")
        if staged[start:end] != old.encode("ascii"):
            continue
        edited = staged[:start] + new.encode("ascii") + staged[end:]
        if read_project_version(edited) == new:
            return edited
    raise VersionGateError("Use a plain quoted version assignment in [project].")


def _message_parts(message: str) -> tuple[str, str]:
    message = message.replace("\r\n", "\n")
    summary = message.partition("\n")[0].rstrip(" \t")
    if (
        "\x00" in message
        or "\r" in message
        or len(summary.splitlines()) != 1
        or any(ord(char) < 32 or ord(char) == 127 for char in summary)
        or not _SUMMARY.fullmatch(summary)
    ):
        raise VersionGateError(
            "Commit summary must be Conventional Commits: type(scope)!: description."
        )
    return message, summary


class _Scratch:
    def __init__(self, directory: Path, config: Path, base_version: str) -> None:
        self.directory = directory
        self.config = config
        # No inherited Git/Cliff context: hooks can export an index, work tree,
        # config overrides and Cliff options that must not reach this repo.
        self.env = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "WINDIR")
            if key in os.environ
        }
        self.env.update(
            HOME=str(directory),
            XDG_CONFIG_HOME=str(directory),
            USERPROFILE=str(directory),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_TERMINAL_PROMPT="0",
        )
        if self.run(
            "git-cliff", "--version"
        ).strip() != f"git-cliff {GIT_CLIFF_VERSION}".encode("ascii"):
            raise VersionGateError(f"Expected git-cliff {GIT_CLIFF_VERSION} on PATH.")
        self.run("git", "init", "--quiet", "--template=", "--initial-branch=main")
        self.run(
            "git",
            "-c",
            "user.name=Version Gate",
            "-c",
            "user.email=version-gate@invalid",
            "commit",
            "--quiet",
            "--allow-empty",
            "-m",
            "chore: synthetic version base",
        )
        self.run("git", "tag", f"v{base_version}")

    def run(self, tool: str, *args: str) -> bytes:
        try:
            result = subprocess.run(
                [tool, *args],
                cwd=self.directory,
                env=self.env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=_TIMEOUT,
                check=False,
            )
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise VersionGateError(
                f"Could not run {tool} in the scratch repository."
            ) from None
        if result.returncode:
            # Tool output and exception command lines can contain the message body.
            raise VersionGateError(
                f"{tool} failed in the scratch repository (exit {result.returncode})."
            )
        return result.stdout

    def cliff(self, message: str, *args: str) -> bytes:
        return self.run(
            "git-cliff",
            "--no-exec",
            "--offline",
            "--config",
            str(self.config),
            "--repository",
            str(self.directory),
            "--unreleased",
            f"--with-commit={message}",
            *args,
        )


def _bumped_version(output: bytes) -> str:
    try:
        tag = output.strip().decode("ascii")
    except UnicodeError:
        raise VersionGateError("git-cliff returned an invalid version.") from None
    if not tag.startswith("v") or not _VERSION.fullmatch(tag[1:]):
        raise VersionGateError("git-cliff returned an invalid version.")
    return tag[1:]


def _derive_version(scratch: _Scratch, message: str, parent: str) -> str:
    version = _bumped_version(scratch.cliff(message, "--bumped-version"))
    if version == parent:
        version = _bumped_version(
            scratch.cliff(message, "--bump", "patch", "--bumped-version")
        )
    if _version_parts(version) <= _version_parts(parent):
        raise VersionGateError("git-cliff did not increase the parent version.")
    return version


def _render_entry(scratch: _Scratch, summary: str, version: str) -> bytes:
    entry = scratch.cliff(summary, "--tag", f"v{version}", "--strip", "all")
    lines = entry.splitlines()
    if (
        len(lines) != 2
        or lines[0] != f"## v{version}".encode("ascii")
        or not lines[1].startswith(b"- ")
        or not lines[1][2:].strip()
    ):
        raise VersionGateError(
            "git-cliff did not render one heading and one changelog entry."
        )
    return entry.rstrip(b"\r\n") + b"\n\n"


def prepare(
    message: str,
    parent_version: str | None,
    staged_toml: bytes,
    parent_changelog: bytes | None,
    config: Path,
    *,
    scratch_dir: Path | None = None,
) -> tuple[bytes, bytes]:
    """Return (new pyproject.toml, new CHANGELOG.md); None parent means root."""
    message, summary = _message_parts(message)
    staged_version = read_project_version(staged_toml)
    if parent_version is not None:
        _version_parts(parent_version)
    if parent_changelog is None and parent_version is None:
        parent_changelog = CHANGELOG_HEADER
    if parent_changelog is None or not parent_changelog.startswith(CHANGELOG_HEADER):
        raise VersionGateError("Parent changelog is missing the stable header.")
    if parent_version is None and parent_changelog != CHANGELOG_HEADER:
        raise VersionGateError("Root changelog must contain only the stable header.")

    # git-cliff needs a tagged commit even for rendering the first release.
    # The pending message is synthetic input, never a second scratch commit.
    config = config.absolute()
    try:
        with TemporaryDirectory(prefix="version-gate-", dir=scratch_dir) as directory:
            scratch = _Scratch(
                Path(directory).absolute(), config, parent_version or ROOT_VERSION
            )
            version = (
                ROOT_VERSION
                if parent_version is None
                else _derive_version(scratch, message, parent_version)
            )
            entry = _render_entry(scratch, summary, version)
    except OSError:
        raise VersionGateError(
            "Could not create or clean up the scratch repository."
        ) from None

    toml = _replace_project_version(staged_toml, staged_version, version)
    return toml, CHANGELOG_HEADER + entry + parent_changelog[len(CHANGELOG_HEADER) :]
