# SPDX-License-Identifier: MIT
"""Independent local Git fixtures for resolved-content downloader tests."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

# A hung fixture Git process must fail the test, never wedge the suite.
GIT_TIMEOUT = 300


class ResolverFixture:
    def __init__(self, base):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)
        self.config = self.base / "isolated.gitconfig"
        self.config.write_text("", encoding="utf-8")
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GIT_", "GH_", "GITHUB_"))
        }
        self.env.update(
            GIT_CONFIG_GLOBAL=str(self.config),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GH_CONFIG_DIR=str(self.base / "gh-config"),
            GH_PROMPT_DISABLED="1",
            GH_NO_UPDATE_NOTIFIER="1",
        )
        self.leaf = self.init_repo("leaf")
        self.write(self.leaf, "leaf.txt", "Pinned leaf payload\n")
        self.write(self.leaf, ".hidden-leaf", "Hidden nested payload\n")
        self.link(self.leaf, "superproject.txt", "../../../../../shared/root.txt")
        self.leaf_pin = self.commit(self.leaf, "Pinned leaf version")
        self.write(self.leaf, "leaf.txt", "WRONG newer leaf payload\n")
        self.commit(self.leaf, "Newer leaf version")

        self.child = self.init_repo("child")
        self.write(self.child, "payload.txt", "Pinned child payload\n")
        self.write(self.child, "bin/run.sh", "#!/bin/sh\necho fixture\n")
        (self.child / "bin/run.sh").chmod(0o755)
        self.write(
            self.child,
            ".gitmodules",
            '[submodule "nested leaf"]\n'
            "\tpath = nested/leaf\n"
            "\turl = ../leaf\n"
            "\tupdate = none\n",
        )
        self.link(self.child, "leaf_alias", "nested/leaf")
        self.link(self.child, "superproject.txt", "../../../shared/root.txt")
        self.git(self.child, "add", ".")
        self.gitlink(self.child, "nested/leaf", self.leaf_pin)
        self.child_pin = self.commit(self.child, "Pinned child version", add=False)
        self.write(self.child, "payload.txt", "WRONG newer child payload\n")
        self.commit(self.child, "Newer child version")

        self.root = self.init_repo("root")
        files = {
            "shared/root.txt": "Shared root payload\n",
            "shared/dir/inner.txt": "Shared directory payload\n",
            "shared/real/deep/file.txt": "Deep payload\n",
            "shared/real/sibling.txt": "Semantic dotdot payload\n",
            "shared/a file [x].txt": "Spaces and brackets\n",
            "skills/demo/SKILL.md": "# Independent resolver fixture\n",
            "skills/demo/.hidden": "Hidden skill payload\n",
            "skills/demo/data/self.txt": "Local skill payload\n",
            "skills/demo/bin/run.sh": "#!/bin/sh\necho skill\n",
        }
        for path, content in files.items():
            self.write(self.root, path, content)
        (self.root / "skills/demo/bin/run.sh").chmod(0o755)
        self.write(
            self.root,
            ".gitmodules",
            '[submodule "child module"]\n'
            "\tpath = skills/demo/vendor\n"
            "\turl = ../child\n"
            "\tupdate = none\n",
        )
        links = {
            "shared/route": "real/deep",
            "shared/root_up": "..",
            "skills/demo/file_link": "../../shared/root.txt",
            "skills/demo/dir_link": "../../shared/dir",
            "skills/demo/chain": "file_link",
            "skills/demo/dir_chain": "dir_link",
            "skills/demo/suffix_link": "dir_link/inner.txt",
            "skills/demo/semantic_link": "../../shared/route/../sibling.txt",
            "skills/demo/space_link": "../../shared/a file [x].txt",
            "skills/demo/up_then_back": "../../skills/demo/data/self.txt",
            "skills/demo/module_link": "vendor",
            "skills/demo/module_file": "vendor/payload.txt",
            "skills/demo/nested_leaf": "vendor/nested/leaf",
            "bad/broken": "missing-target",
            "bad/absolute": "/etc/passwd",
            "bad/outside": "../../outside",
            "bad/cycle-a": "cycle-b",
            "bad/cycle-b": "cycle-a",
            "bad/directory-loop": ".",
            "bad/annex": "../.git/annex/objects/example/object",
        }
        for path, target in links.items():
            self.link(self.root, path, target)
        self.git(self.root, "add", ".")
        self.gitlink(self.root, "skills/demo/vendor", self.child_pin)
        self.gitlink(self.root, "bad/unregistered", self.leaf_pin)
        self.root_pin = self.commit(self.root, "Root fixture", add=False)

    def init_repo(self, name):
        path = self.base / name
        path.mkdir()
        self.git(path, "init", "-b", "main")
        self.git(path, "config", "user.name", "Resolver Fixture")
        self.git(path, "config", "user.email", "fixture@example.invalid")
        self.git(path, "config", "commit.gpgsign", "false")
        self.git(path, "config", "uploadpack.allowFilter", "true")
        self.git(path, "config", "uploadpack.allowAnySHA1InWant", "true")
        return path

    def git(self, repo, *args, input_bytes=None, check=True):
        result = subprocess.run(
            ["git", *args],
            cwd=repo,
            env=self.env,
            input=input_bytes,
            capture_output=True,
            check=check,
            timeout=GIT_TIMEOUT,
        )
        return result.stdout.decode("utf-8", errors="surrogateescape").strip()

    @staticmethod
    def write(repo, name, content):
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    @staticmethod
    def link(repo, name, target):
        link = repo / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)

    def gitlink(self, repo, name, commit):
        self.git(repo, "update-index", "--add", "--cacheinfo", "160000", commit, name)

    def commit(self, repo, message, add=True):
        if add:
            self.git(repo, "add", ".")
        self.git(repo, "commit", "-m", message)
        return self.git(repo, "rev-parse", "HEAD")

    @property
    def url(self):
        return self.root.as_uri()

    def expected_demo_files(self):
        root_content = b"Shared root payload\n"
        expected = {
            "SKILL.md": b"# Independent resolver fixture\n",
            ".hidden": b"Hidden skill payload\n",
            "data/self.txt": b"Local skill payload\n",
            "bin/run.sh": b"#!/bin/sh\necho skill\n",
            "file_link": root_content,
            "chain": root_content,
            "dir_link/inner.txt": b"Shared directory payload\n",
            "dir_chain/inner.txt": b"Shared directory payload\n",
            "suffix_link": b"Shared directory payload\n",
            "semantic_link": b"Semantic dotdot payload\n",
            "space_link": b"Spaces and brackets\n",
            "up_then_back": b"Local skill payload\n",
            "module_file": b"Pinned child payload\n",
        }
        leaf_files = {
            "leaf.txt": b"Pinned leaf payload\n",
            ".hidden-leaf": b"Hidden nested payload\n",
            "superproject.txt": root_content,
        }
        child_files = {
            ".gitmodules": (self.child / ".gitmodules").read_bytes(),
            "payload.txt": b"Pinned child payload\n",
            "bin/run.sh": b"#!/bin/sh\necho fixture\n",
            "superproject.txt": root_content,
        }
        for prefix in ("nested/leaf", "leaf_alias"):
            child_files.update(
                {f"{prefix}/{path}": data for path, data in leaf_files.items()}
            )
        for prefix in ("vendor", "module_link"):
            expected.update(
                {f"{prefix}/{path}": data for path, data in child_files.items()}
            )
        expected.update(
            {f"nested_leaf/{path}": data for path, data in leaf_files.items()}
        )
        return expected


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        prefix="resolver-fixture-", dir=Path(__file__).parent
    ) as directory:
        fixture = ResolverFixture(directory)
        print(
            json.dumps(
                {
                    "root_commit": fixture.root_pin,
                    "child_commit": fixture.child_pin,
                    "leaf_commit": fixture.leaf_pin,
                    "expected_demo_files": len(fixture.expected_demo_files()),
                    "fixture_valid": True,
                }
            )
        )
