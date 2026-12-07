# SPDX-License-Identifier: MPL-2.0

import json
import os
import struct
from pathlib import Path

import pytest

from scripts.build_common import Builder, BuildError
from scripts.lanes.arm64_assemble import ENDFIELD_LOADER_BUNDLE, assemble
from scripts.lanes.arm64_mesa import (
    KOSMICKRISP_DYLIB,
    KOSMICKRISP_ICD,
    KOSMICKRISP_ICD_LIBRARY_PATH,
    rewrite_kosmickrisp_icd,
    verify_kosmickrisp_install,
)
from scripts.lanes.arm64_stepministrator import (
    PE32_PLUS_MAGIC,
    PE_MACHINE_ARM64,
    PE_SUBSYSTEM_WINDOWS_GUI,
    verify_stepministrator_pe,
)
from scripts.lock.model import DxmtPayload, Interface, Launcher
from scripts.validate_runtime import (
    RuntimeValidationError,
    validate_required_architectures,
)


def _pe_bytes(
    *,
    machine: int = PE_MACHINE_ARM64,
    magic: int = PE32_PLUS_MAGIC,
    subsystem: int = PE_SUBSYSTEM_WINDOWS_GUI,
) -> bytes:
    dos = bytearray(0x40)
    dos[0:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 0x40)
    header = bytearray(24)
    header[0:4] = b"PE\0\0"
    struct.pack_into("<H", header, 4, machine)
    struct.pack_into("<H", header, 20, 0x70)
    optional = bytearray(0x70)
    struct.pack_into("<H", optional, 0, magic)
    struct.pack_into("<H", optional, 68, subsystem)
    return bytes(dos + header + optional)


def _interface() -> Interface:
    return Interface(
        executables=("bin/wine64", "bin/Endfield"),
        required_files=(
            "lib/libvulkan_kosmickrisp.dylib",
            "lib/wine/aarch64-windows/stepministrator.exe",
        ),
        mac_driver="lib/wine/aarch64-unix/winemac.so",
        launcher=Launcher("bin/Arknights", "wine64"),
        dxmt=DxmtPayload(
            "DXMT", {"x64": "system32"}, ("d3d10core.dll", "d3d11.dll", "dxgi.dll")
        ),
        features={},
    )


def _build_trees(root: Path) -> tuple[Path, Path, Path, Path]:
    wine = root / "wine"
    (wine / "bin").mkdir(parents=True)
    unix = wine / "lib" / "wine" / "aarch64-unix"
    loader = unix / "wine.app" / "Contents" / "MacOS"
    loader.mkdir(parents=True)
    (wine / "lib" / "wine" / "aarch64-windows").mkdir(parents=True)
    (loader / "wine").write_bytes(b"signed loader bytes")
    (wine / "bin" / "wine").symlink_to(
        "../lib/wine/aarch64-unix/wine.app/Contents/MacOS/wine"
    )

    dxmt = root / "dxmt"
    (dxmt / "aarch64-unix").mkdir(parents=True)
    (dxmt / "aarch64-windows").mkdir(parents=True)
    (dxmt / "aarch64-unix" / "winemetal.so").write_bytes(b"winemetal.so")
    (dxmt / "aarch64-windows" / "winemetal.dll").write_bytes(b"winemetal.dll")
    for name in ("d3d10core.dll", "d3d11.dll", "dxgi.dll"):
        (dxmt / "aarch64-windows" / name).write_bytes(
            bytes(64) + b"Wine builtin DLL\0" + b"\0" * 16 + name.encode()
        )

    mesa = root / "mesa"
    (mesa / KOSMICKRISP_DYLIB).parent.mkdir(parents=True)
    (mesa / KOSMICKRISP_ICD).parent.mkdir(parents=True)
    (mesa / KOSMICKRISP_DYLIB).write_bytes(b"patched kosmickrisp")
    (mesa / KOSMICKRISP_ICD).write_text(
        json.dumps({"ICD": {"library_path": KOSMICKRISP_ICD_LIBRARY_PATH}}),
        encoding="utf-8",
    )

    step = root / "stepministrator.exe"
    step.write_bytes(_pe_bytes())
    return wine, dxmt, mesa, step


def test_stepministrator_pe_accepts_aarch64_gui_and_rejects_invalid_headers(tmp_path):
    good = tmp_path / "good.exe"
    good.write_bytes(_pe_bytes())
    verify_stepministrator_pe(good)

    x64 = tmp_path / "x64.exe"
    x64.write_bytes(_pe_bytes(machine=0x8664))
    with pytest.raises(BuildError, match="AArch64"):
        verify_stepministrator_pe(x64)

    console = tmp_path / "console.exe"
    console.write_bytes(_pe_bytes(subsystem=3))
    with pytest.raises(BuildError, match="Windows GUI subsystem"):
        verify_stepministrator_pe(console)


def test_validate_runtime_enforces_aarch64_gui_for_stepministrator(
    tmp_path, monkeypatch
):
    step = (
        tmp_path / "Wine" / "lib" / "wine" / "aarch64-windows" / "stepministrator.exe"
    )
    step.parent.mkdir(parents=True)
    step.write_bytes(_pe_bytes(subsystem=3))

    monkeypatch.setattr(
        "scripts.validate_runtime.subprocess.run",
        lambda *args, **kwargs: type("Result", (), {"stdout": "PE32+ executable"})(),
    )
    with pytest.raises(RuntimeValidationError, match="Windows GUI executable"):
        validate_required_architectures(
            tmp_path, ["Wine/lib/wine/aarch64-windows/stepministrator.exe"]
        )

    step.write_bytes(_pe_bytes())
    assert (
        validate_required_architectures(
            tmp_path, ["Wine/lib/wine/aarch64-windows/stepministrator.exe"]
        )
        == 1
    )


def test_assemble_duplicates_signed_loader_for_endfield_and_stages_mesa_and_helper(
    tmp_path,
):
    wine, dxmt, mesa, step = _build_trees(tmp_path)
    layout = assemble(
        wine,
        dxmt,
        tmp_path / "Libraries",
        archive_root=tmp_path,
        interface=_interface(),
        mesa_root=mesa,
        stepministrator_exe=step,
    )

    arknights_loader = (
        layout / "Wine/lib/wine/aarch64-unix/Arknights.app/Contents/MacOS/wine"
    )
    endfield_loader = (
        layout
        / f"Wine/lib/wine/aarch64-unix/{ENDFIELD_LOADER_BUNDLE}/Contents/MacOS/wine"
    )
    assert arknights_loader.read_bytes() == b"signed loader bytes"
    assert endfield_loader.read_bytes() == b"signed loader bytes"
    assert os.stat(arknights_loader).st_ino != os.stat(endfield_loader).st_ino
    assert (layout / "Wine/bin/Endfield").is_symlink()
    assert (layout / "Wine/bin/Endfield").resolve() == endfield_loader.resolve()
    assert (layout / "Wine" / KOSMICKRISP_DYLIB).read_bytes() == b"patched kosmickrisp"
    assert (layout / "Wine" / KOSMICKRISP_ICD).is_file()
    assert (
        layout / "Wine/lib/wine/aarch64-windows/stepministrator.exe"
    ).read_bytes() == _pe_bytes()


def test_rewrite_and_verify_kosmickrisp_install_rejects_homebrew_linkage(tmp_path):
    install = tmp_path / "mesa-install"
    dylib = install / KOSMICKRISP_DYLIB
    icd = install / KOSMICKRISP_ICD
    dylib.parent.mkdir(parents=True)
    icd.parent.mkdir(parents=True)
    dylib.write_bytes(b"not-a-macho")
    icd.write_text(
        json.dumps(
            {
                "file_format_version": "1.0.1",
                "ICD": {
                    "api_version": "1.4.368",
                    "library_path": "/abs/path/libvulkan_kosmickrisp.dylib",
                },
            }
        ),
        encoding="utf-8",
    )

    rewrite_kosmickrisp_icd(icd)
    assert (
        json.loads(icd.read_text(encoding="utf-8"))["ICD"]["library_path"]
        == KOSMICKRISP_ICD_LIBRARY_PATH
    )

    class FakeBuilder(Builder):
        def __init__(self, otool_output: str) -> None:
            super().__init__(environment={})
            self._otool_output = otool_output

        def capture(self, *command: object, **kwargs: object) -> str:
            return self._otool_output

    portable = FakeBuilder(
        "libvulkan_kosmickrisp.dylib:\n"
        "\t@rpath/libvulkan_kosmickrisp.dylib (compatibility version 0.0.0)\n"
        "\t/usr/lib/libz.1.dylib (compatibility version 1.0.0)\n"
        "\t/System/Library/Frameworks/Metal.framework/Versions/A/Metal (compatibility version 1.0.0)\n"
    )
    verify_kosmickrisp_install(portable, install, "26.5")

    non_portable = FakeBuilder(
        "libvulkan_kosmickrisp.dylib:\n"
        "\t/opt/homebrew/opt/spirv-tools/lib/libSPIRV-Tools.dylib (compatibility version 0.0.0)\n"
    )
    with pytest.raises(BuildError, match="non-system dependency"):
        verify_kosmickrisp_install(non_portable, install, "26.5")
