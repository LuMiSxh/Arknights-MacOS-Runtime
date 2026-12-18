# SPDX-License-Identifier: MPL-2.0

"""Repack the external native-arm64 tree into the client runtime contract.

The external builder ships a signed `wine/` tree. DXMT is built locally for
ARM64EC by `scripts/lanes/arm64_dxmt.py`. This wrapper moves both into the `Libraries/` layout,
adds the launcher aliases, replaces any upstream DXMT/WineMetal modules with the
macOS-floor build, and clears the Wine DOS-stub marker from the native DXMT D3D
payloads. It renames the signed `wine.app` loader bundle to `Arknights.app` and never
rewrites bytes inside it.
"""

import os
import re
import shutil
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from scripts.build_common import ROOT, WINE_BUILD_NEW_REPOSITORY, clear_dos_stub
from scripts.lib.artifact import sha256
from scripts.lib.console import info
from scripts.lock.model import BinaryPatch, Interface
from scripts.release.licenses import EXTERNAL_NOTICE_FILES

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")

# The signed loader keeps riverfog's bundle name. macOS labels the game process in the
# Dock with the bundle folder name, so the rename makes the Dock show the game name.
UPSTREAM_LOADER_BUNDLE = "wine.app"
LOADER_BUNDLE = "Arknights.app"

# The top-level notices the runtime archive carries in addition to the upstream
# `Licenses/external/` directory copied from `wine/share/licenses`.
# `EXTERNAL_NOTICE_FILES` is the same set the release verifier checks, so the
# assembled archive and the verifier agree on the shipped notices.


class AssemblyError(RuntimeError):
    """The external tree cannot be assembled into the client contract."""


def _require_directory(path: Path, label: str) -> Path:
    if not path.is_dir():
        raise AssemblyError(f"{label} is not a directory: {path}")
    return path


def _require_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise AssemblyError(f"{label} is not a file: {path}")
    return path


def _reject_escaping_link(path: Path, root: Path, resolved_root: Path) -> None:
    relative = path.relative_to(root)
    target = str(path.readlink())
    if target.startswith("/") or "\\" in target or _WINDOWS_DRIVE.match(target):
        raise AssemblyError(f"symlink escapes the runtime root: {relative}")
    try:
        path.resolve(strict=False).relative_to(resolved_root)
    except ValueError as problem:
        raise AssemblyError(
            f"symlink escapes the runtime root: {relative}"
        ) from problem


def _validate_tree(root: Path) -> None:
    """Reject macOS metadata entries and any symlink that escapes the source root."""
    resolved_root = root.resolve()
    for directory, directory_names, file_names in os.walk(root, followlinks=False):
        for name in (*directory_names, *file_names):
            path = Path(directory) / name
            relative = path.relative_to(root)
            if any(
                part == "__MACOSX" or part.startswith("._") for part in relative.parts
            ):
                raise AssemblyError(f"metadata entry is not allowed: {relative}")
            if path.is_symlink():
                _reject_escaping_link(path, root, resolved_root)


def _copy_file(source: Path, destination: Path) -> None:
    _require_file(source, "required source file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _add_launcher_links(wine: Path) -> None:
    bin_directory = wine / "bin"
    wine64 = bin_directory / "wine64"
    if wine64.exists() or wine64.is_symlink():
        raise AssemblyError("Wine/bin/wine64 already exists")
    wine64.symlink_to("wine")
    launcher = bin_directory / "Arknights"
    if launcher.exists() or launcher.is_symlink():
        raise AssemblyError("Wine/bin/Arknights already exists")
    launcher.symlink_to("wine64")


def _rename_loader_bundle(wine: Path) -> None:
    """Rename the signed loader bundle and repoint each symlink that named it."""
    unix = wine / "lib" / "wine" / "aarch64-unix"
    upstream = _require_directory(unix / UPSTREAM_LOADER_BUNDLE, "Wine loader bundle")
    renamed = unix / LOADER_BUNDLE
    if renamed.exists() or renamed.is_symlink():
        raise AssemblyError(f"{LOADER_BUNDLE} already exists")
    upstream.rename(renamed)

    for directory, directory_names, file_names in os.walk(wine, followlinks=False):
        for name in (*directory_names, *file_names):
            path = Path(directory) / name
            if not path.is_symlink():
                continue
            parts = PurePosixPath(str(path.readlink())).parts
            if UPSTREAM_LOADER_BUNDLE not in parts:
                continue
            retargeted = PurePosixPath(
                *(
                    LOADER_BUNDLE if part == UPSTREAM_LOADER_BUNDLE else part
                    for part in parts
                )
            )
            path.unlink()
            path.symlink_to(retargeted)


_NOTICE_DESCRIPTIONS = {
    "Wine-LGPL-2.1.txt": "Wine, LGPL-2.1-or-later.",
    "DXMT-LGPL-2.1.txt": "DXMT, LGPL-2.1-or-later.",
    "runtime/MIT.txt": "FEX, MIT.",
    "runtime/Apache-2.0.txt": "MoltenVK, Apache-2.0.",
}


def _render_notice() -> str:
    lines = [
        "# Third-party notices",
        "",
        "This archive repackages the external native-arm64 Wine runtime from",
        f"[wine-build-new]({WINE_BUILD_NEW_REPOSITORY}).",
        "",
        "The `Licenses/external/` directory preserves the upstream `wine/share/licenses`",
        "tree, which records the Wine, FEX, and Mesa notices shipped by the external build.",
        "",
        "The runtime adds these notices:",
        "",
    ]
    lines += [
        f"- `Licenses/{filename}` — {_NOTICE_DESCRIPTIONS[filename]}"
        for filename in EXTERNAL_NOTICE_FILES
    ]
    lines += [
        "",
        "The corresponding-source archive of the same release contains the modified source",
        "and the build scripts.",
        "",
    ]
    return "\n".join(lines)


def _write_notices(archive_root: Path, wine_root: Path) -> None:
    licenses = archive_root / "Licenses"
    if licenses.exists() or (archive_root / "NOTICE.md").exists():
        raise AssemblyError(f"notice output already exists below {archive_root}")

    external = licenses / "external"
    source_licenses = wine_root / "share" / "licenses"
    if source_licenses.is_dir():
        shutil.copytree(source_licenses, external, symlinks=True)
    else:
        external.mkdir(parents=True)

    for filename in EXTERNAL_NOTICE_FILES:
        source = ROOT / "LICENSES" / filename
        _copy_file(source, licenses / filename)

    (archive_root / "NOTICE.md").write_text(_render_notice(), encoding="utf-8")


def assemble(
    wine_root: Path,
    dxmt_root: Path,
    output: Path,
    archive_root: Path,
    interface: Interface,
) -> Path:
    """Build the `Libraries/` tree. Returns that directory."""
    wine_root = _require_directory(wine_root, "wine root")
    dxmt_root = _require_directory(dxmt_root, "dxmt root")
    if output.exists():
        raise AssemblyError(f"output already exists: {output}")

    _validate_tree(wine_root)
    _validate_tree(dxmt_root)

    output.mkdir(parents=True)

    wine = output / "Wine"
    shutil.copytree(wine_root, wine, symlinks=True)
    _rename_loader_bundle(wine)
    _add_launcher_links(wine)

    unix = _require_directory(
        wine / "lib" / "wine" / "aarch64-unix", "Wine aarch64-unix"
    )
    windows = _require_directory(
        wine / "lib" / "wine" / "aarch64-windows", "Wine aarch64-windows"
    )
    _copy_file(dxmt_root / "aarch64-unix" / "winemetal.so", unix / "winemetal.so")
    _copy_file(
        dxmt_root / "aarch64-windows" / "winemetal.dll", windows / "winemetal.dll"
    )

    payload = output / interface.dxmt.directory / "x64"
    payload.mkdir(parents=True)
    for name in interface.dxmt.libraries:
        source = dxmt_root / "aarch64-windows" / name
        # Replace any upstream builtin DXMT DLL so Wine's builtin directory matches
        # the locally built `winemetal.so`, keeping the Wine builtin DOS stub there.
        _copy_file(source, windows / name)
        destination = payload / name
        _copy_file(source, destination)
        clear_dos_stub(destination)

    _write_notices(archive_root, wine_root)
    return output


def verify_interface(libraries: Path, interface: Interface) -> None:
    for relative in interface.staged_paths():
        path = libraries / relative
        if not path.exists():
            raise AssemblyError(f"assembled tree is missing: {relative}")


class BinaryPatchError(RuntimeError):
    pass


def apply_binary_patches(wine_root: Path, patches: Iterable[BinaryPatch]) -> None:
    """Patch files under `wine_root` in place. Raise before writing on any mismatch.

    A binary patch is a stopgap for a fix that the external build does not carry yet. The
    pinned input and output hashes make a different catalog build fail the lane instead of
    shipping a wrong or missing fix.
    """
    for patch in patches:
        path = wine_root / patch.path
        if path.is_symlink() or not path.is_file():
            raise BinaryPatchError(f"{patch.id}: {patch.path} is not a regular file")
        actual = sha256(path)
        if actual != patch.sha256_before:
            raise BinaryPatchError(
                f"{patch.id}: {patch.path} has SHA-256 {actual}, "
                f"expected {patch.sha256_before}"
            )
        data = bytearray(path.read_bytes())
        end = patch.offset + len(patch.before)
        if data[patch.offset : end] != patch.before:
            raise BinaryPatchError(
                f"{patch.id}: unexpected bytes at offset {patch.offset:#x}"
            )
        data[patch.offset : end] = patch.after
        path.write_bytes(data)
        actual = sha256(path)
        if actual != patch.sha256_after:
            raise BinaryPatchError(
                f"{patch.id}: patched {patch.path} has SHA-256 {actual}, "
                f"expected {patch.sha256_after}"
            )
        info(f"Applied binary patch {patch.id}")
