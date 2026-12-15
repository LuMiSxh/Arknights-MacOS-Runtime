# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import pytest

from scripts.lanes.arm64_assemble import BinaryPatchError, apply_binary_patches
from scripts.lock.model import BinaryPatch

DLL = "lib/wine/aarch64-windows/libarm64ecfex.dll"
ORIGINAL = b"\x00\x01\xa9\x02\x00\x34\x05"
PATCHED = b"\x00\x01\x15\x00\x00\x14\x05"
PATCH = BinaryPatch(
    id="fex-bounded-overcommit-commit",
    path=DLL,
    offset=2,
    before=bytes.fromhex("a9020034"),
    after=bytes.fromhex("15000014"),
    sha256_before="d72b5a676bf58d80131434cb718ba010a4a3a872f028ae295f8fb50079a380d1",
    sha256_after="802073362caefe98911c2036ba97b93f801bc8339429e3ac5bb3749306f72cc7",
    source="wine-build-new/fex/0002-windows-commit-overcommit-faults-near-the-fault.patch",
)


def _tree(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / DLL
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    return path


def test_applies_the_pinned_bytes(tmp_path: Path) -> None:
    path = _tree(tmp_path, ORIGINAL)

    apply_binary_patches(tmp_path, [PATCH])

    assert path.read_bytes() == PATCHED


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(ORIGINAL + b"\x00", id="different-build"),
        pytest.param(PATCHED, id="already-patched"),
    ],
)
def test_refuses_an_unpinned_input_without_writing(
    tmp_path: Path, content: bytes
) -> None:
    path = _tree(tmp_path, content)

    with pytest.raises(BinaryPatchError):
        apply_binary_patches(tmp_path, [PATCH])

    assert path.read_bytes() == content
