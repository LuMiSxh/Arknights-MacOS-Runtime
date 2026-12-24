# SPDX-License-Identifier: MPL-2.0

import os
import tempfile
import unittest
from pathlib import Path

import pytest

from scripts.lanes import runtime_archive_name
from scripts.lib.artifact import write_archive


class ArchiveDeterminismTests(unittest.TestCase):
    def test_writing_the_same_tree_twice_yields_identical_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = root / "Runtime"
            (tree / "bin").mkdir(parents=True)
            (tree / "bin" / "tool").write_bytes(b"tool")
            (tree / "bin" / "tool").chmod(0o755)
            (tree / "data.txt").write_bytes(b"data")
            (tree / "bin" / "link").symlink_to("tool")
            name = runtime_archive_name("arm64")
            (root / "first").mkdir()
            (root / "second").mkdir()

            first = write_archive(root / "first", name, [(tree, "Runtime")])
            os.utime(tree / "data.txt", (1_000_000, 1_000_000))
            second = write_archive(root / "second", name, [(tree, "Runtime")])

            self.assertEqual(first.read_bytes(), second.read_bytes())


def test_write_archive_removes_the_partial_file_when_xz_dies_early(
    tmp_path, monkeypatch
):
    xz = tmp_path / "xz"
    xz.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    xz.chmod(0o755)
    monkeypatch.setattr("scripts.lib.artifact.shutil.which", lambda _: str(xz))
    payload = tmp_path / "payload"
    payload.write_bytes(bytes(5 * 1024 * 1024))

    with pytest.raises(BrokenPipeError):
        write_archive(tmp_path, "out.tar.xz", [(payload, "payload")])

    assert not (tmp_path / "out.tar.xz").exists()


if __name__ == "__main__":
    unittest.main()
