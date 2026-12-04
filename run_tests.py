#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the downloader's local tests and write a reproducible test report."""

import subprocess
import sys
from pathlib import Path

# A hung suite must fail the run, never wedge it: this is the whole test gate.
SUITE_TIMEOUT = 1800


def main():
    root = Path(__file__).resolve().parent
    suites = (
        "test_github_download.py",
        "test_setup_archive_parts.py",
        "test_platform_compatibility.py",
        "resolver_checks/test_resolved_download.py",
        "lfs_checks/test_lfs_candidate.py",
    )
    report = [f"Python: {sys.version}\nPlatform: {sys.platform}\n"]
    failed = False
    for suite in suites:
        try:
            result = subprocess.run(
                [sys.executable, str(root / suite)],
                cwd=root,
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                timeout=SUITE_TIMEOUT,
            )
        except subprocess.TimeoutExpired as error:
            failed = True
            print(
                f"{suite}: FAIL; no result within {SUITE_TIMEOUT} seconds",
                file=sys.stderr,
            )
            report.append(f"SUITE: {suite}\nEXIT: timeout\n{error}\n")
            continue
        combined = result.stdout + result.stderr
        report.append(f"SUITE: {suite}\nEXIT: {result.returncode}\n{combined}\n")
        summary = [line for line in combined.splitlines() if line.startswith("Ran ")]
        print(
            f"{suite}: {'PASS' if result.returncode == 0 else 'FAIL'}; {'; '.join(summary)}",
            flush=True,
        )
        if result.returncode:
            failed = True
            print(combined, file=sys.stderr)
    (root / "TEST_RESULTS.txt").write_text("\n".join(report), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
