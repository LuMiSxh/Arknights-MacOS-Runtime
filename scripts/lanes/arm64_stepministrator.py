# SPDX-License-Identifier: MPL-2.0

"""Build the ARM64 Windows `stepministrator.exe` launch helper.

`stepministrator.exe` starts Arknights: Endfield under a suspended `Games.exe` parent
process. Under the native-arm64 Wine runtime it must be a native AArch64 (`0xAA64`)
GUI-subsystem PE32+ executable: x86-64 builds stall under FEX and console-subsystem
builds stall inside `imm32`.
"""

import shutil
from pathlib import Path

from scripts.build_common import ROOT, Builder, BuildError

STEPMINISTRATOR_SOURCE = ROOT / "helpers" / "stepministrator" / "stepministrator.c"
STEPMINISTRATOR_BINARY = "stepministrator.exe"
STEPMINISTRATOR_COMPILER = "aarch64-w64-mingw32-clang"
STEPMINISTRATOR_FLAGS = (
    "-municode",
    "-mwindows",
    "-O2",
    "-s",
    "-static",
    "-Wall",
    "-Wextra",
    "-Werror",
)

PE_MACHINE_ARM64 = 0xAA64
PE32_PLUS_MAGIC = 0x020B
PE_SUBSYSTEM_WINDOWS_GUI = 2
PE_OPTIONAL_SUBSYSTEM_OFFSET = 68


def verify_stepministrator_pe(path: Path) -> None:
    """Require a native AArch64 GUI PE32+ executable."""

    if not path.is_file():
        raise BuildError(f"stepministrator binary is missing: {path}")
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise BuildError(f"{path.name} is not a PE file")
    pe_offset = int.from_bytes(data[0x3C:0x40], "little")
    if pe_offset + 24 > len(data) or data[pe_offset : pe_offset + 4] != b"PE\0\0":
        raise BuildError(f"{path.name} has no PE header")
    machine = int.from_bytes(data[pe_offset + 4 : pe_offset + 6], "little")
    if machine != PE_MACHINE_ARM64:
        raise BuildError(
            f"{path.name} must target AArch64 (0x{PE_MACHINE_ARM64:04X}), "
            f"got 0x{machine:04X}"
        )
    optional_size = int.from_bytes(data[pe_offset + 20 : pe_offset + 22], "little")
    optional_offset = pe_offset + 24
    if (
        optional_size < PE_OPTIONAL_SUBSYSTEM_OFFSET + 2
        or optional_offset + optional_size > len(data)
    ):
        raise BuildError(f"{path.name} has a truncated PE optional header")
    magic = int.from_bytes(data[optional_offset : optional_offset + 2], "little")
    if magic != PE32_PLUS_MAGIC:
        raise BuildError(f"{path.name} must be PE32+, got 0x{magic:04X}")
    subsystem = int.from_bytes(
        data[
            optional_offset + PE_OPTIONAL_SUBSYSTEM_OFFSET : optional_offset
            + PE_OPTIONAL_SUBSYSTEM_OFFSET
            + 2
        ],
        "little",
    )
    if subsystem != PE_SUBSYSTEM_WINDOWS_GUI:
        raise BuildError(
            f"{path.name} must use the Windows GUI subsystem "
            f"({PE_SUBSYSTEM_WINDOWS_GUI}), got {subsystem}"
        )


def build_stepministrator(
    builder: Builder,
    root: Path,
    *,
    source: Path = STEPMINISTRATOR_SOURCE,
) -> Path:
    """Compile `stepministrator.exe` under `root` and return its path."""

    if not source.is_file():
        raise BuildError(f"stepministrator source is missing: {source}")
    if (
        shutil.which(STEPMINISTRATOR_COMPILER, path=builder.environment.get("PATH"))
        is None
    ):
        raise BuildError(f"{STEPMINISTRATOR_COMPILER} is missing; set LLVM_MINGW_ROOT")
    build_dir = root / "stepministrator"
    build_dir.mkdir(parents=True, exist_ok=True)
    output = build_dir / STEPMINISTRATOR_BINARY
    environment = builder.without_host_build_variables()
    builder.run(
        STEPMINISTRATOR_COMPILER,
        *STEPMINISTRATOR_FLAGS,
        "-o",
        output,
        source,
        environment=environment,
    )
    verify_stepministrator_pe(output)
    return output
