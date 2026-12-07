# SPDX-License-Identifier: MPL-2.0

"""Repack the external native-arm64 tree into the client runtime contract.

The external builder ships a signed `wine/` tree. DXMT is built locally for
ARM64EC by `scripts/lanes/arm64_dxmt.py`, KosmicKrisp (Mesa) by
`scripts/lanes/arm64_mesa.py`, and `stepministrator.exe` by
`scripts/lanes/arm64_stepministrator.py`. This wrapper moves them into the
`Libraries/` layout, adds the launcher aliases, replaces any upstream DXMT,
WineMetal, and KosmicKrisp modules with the macOS-floor builds, and clears
the Wine DOS-stub marker from the native DXMT D3D payloads. It renames the
signed `wine.app` loader bundle to `Arknights.app`, duplicates it verbatim as
`Arknights Endfield.app`, and never rewrites bytes inside either bundle.
"""

import os
import re
import shutil
from pathlib import Path, PurePosixPath

from scripts.build_common import ROOT, WINE_BUILD_NEW_REPOSITORY, clear_dos_stub
from scripts.lanes.arm64_mesa import KOSMICKRISP_DYLIB, KOSMICKRISP_ICD
from scripts.lanes.arm64_stepministrator import STEPMINISTRATOR_BINARY
from scripts.lock.model import Interface
from scripts.release.licenses import EXTERNAL_NOTICE_FILES

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")

# The signed loader keeps riverfog's bundle name. macOS labels the game process in the
# Dock with the bundle folder name, so renaming it to `Arknights.app` and duplicating
# it verbatim as `Arknights Endfield.app` preserves the Developer ID signature while
# giving each game its own Dock label.
UPSTREAM_LOADER_BUNDLE = "wine.app"
LOADER_BUNDLE = "Arknights.app"
ENDFIELD_LOADER_BUNDLE = "Arknights Endfield.app"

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
    target = os.readlink(path)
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
    endfield = bin_directory / "Endfield"
    if endfield.exists() or endfield.is_symlink():
        raise AssemblyError("Wine/bin/Endfield already exists")
    endfield.symlink_to(
        f"../lib/wine/aarch64-unix/{ENDFIELD_LOADER_BUNDLE}/Contents/MacOS/wine"
    )


def _rename_loader_bundle(wine: Path) -> None:
    """Rename the signed loader bundle, duplicate it for Endfield, and repoint links."""

    unix = wine / "lib" / "wine" / "aarch64-unix"
    upstream = _require_directory(unix / UPSTREAM_LOADER_BUNDLE, "Wine loader bundle")
    renamed = unix / LOADER_BUNDLE
    if renamed.exists() or renamed.is_symlink():
        raise AssemblyError(f"{LOADER_BUNDLE} already exists")
    upstream.rename(renamed)

    endfield = unix / ENDFIELD_LOADER_BUNDLE
    if endfield.exists() or endfield.is_symlink():
        raise AssemblyError(f"{ENDFIELD_LOADER_BUNDLE} already exists")
    shutil.copytree(renamed, endfield, symlinks=True)

    for directory, directory_names, file_names in os.walk(wine, followlinks=False):
        for name in (*directory_names, *file_names):
            path = Path(directory) / name
            if not path.is_symlink():
                continue
            parts = PurePosixPath(os.readlink(path)).parts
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
    "runtime/MIT.txt": "FEX and Mesa, MIT.",
    "runtime/Apache-2.0.txt": "MoltenVK, Apache-2.0.",
}


def _render_notice() -> str:
    lines = [
        "# Third-party notices",
        "",
        "This archive repackages the external native-arm64 Wine runtime from",
        f"[wine-build-new]({WINE_BUILD_NEW_REPOSITORY}), adds a local ARM64EC DXMT",
        "build, a patched portable Mesa KosmicKrisp Vulkan driver, and the",
        "`stepministrator.exe` launch helper (MPL-2.0).",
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
    *,
    mesa_root: Path | None = None,
    stepministrator_exe: Path | None = None,
) -> Path:
    """Build the `Libraries/` tree. Returns that directory."""

    wine_root = _require_directory(wine_root, "wine root")
    dxmt_root = _require_directory(dxmt_root, "dxmt root")
    if mesa_root is not None:
        mesa_root = _require_directory(mesa_root, "mesa root")
    if stepministrator_exe is not None:
        stepministrator_exe = _require_file(stepministrator_exe, "stepministrator")
    if output.exists():
        raise AssemblyError(f"output already exists: {output}")

    _validate_tree(wine_root)
    _validate_tree(dxmt_root)
    if mesa_root is not None:
        _validate_tree(mesa_root)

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
    if mesa_root is not None:
        _copy_file(mesa_root / KOSMICKRISP_DYLIB, wine / KOSMICKRISP_DYLIB)
        _copy_file(mesa_root / KOSMICKRISP_ICD, wine / KOSMICKRISP_ICD)
    if stepministrator_exe is not None:
        _copy_file(stepministrator_exe, windows / STEPMINISTRATOR_BINARY)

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
