# SPDX-License-Identifier: MPL-2.0

"""Read-only structural and Mach-O validation for an Arknights MacOS Runtime candidate."""

import argparse
import filecmp
import json
import os
import re
import struct
import subprocess
from pathlib import Path
from typing import Any

from scripts.lib.console import error, success, warning
from scripts.lock.model import LOCK_PATH
from scripts.lock.parse import load_lock
from scripts.lock.sources import BUILD_ROOT

MINOS_PATTERN = re.compile(r"\bminos\s+([0-9]+(?:\.[0-9]+){1,2})")
LEGACY_PAYLOADS = (
    "Wine/lib/wine/i386-windows",
    "Wine/lib/wine/i386-unix",
    "Wine/lib/gstreamer-1.0",
    "DXMT/x32",
)
PE_MACHINE_X86_64 = 0x8664
PE_MACHINE_ARM64EC = 0xA641
PE_MACHINE_ARM64 = 0xAA64
PE_MACHINE_NAMES = {
    PE_MACHINE_X86_64: "x86-64",
    PE_MACHINE_ARM64EC: "ARM64EC",
    PE_MACHINE_ARM64: "AArch64",
}
ARM64_PE_MACHINES = (PE_MACHINE_ARM64EC, PE_MACHINE_ARM64)
PE32_PLUS_MAGIC = 0x20B
PE_SUBSYSTEM_WINDOWS_GUI = 2
PE_OPTIONAL_SUBSYSTEM_OFFSET = 68
PE_LOAD_CONFIG_DIRECTORY = 10
PE_DATA_DIRECTORY_OFFSET = 112
PE_CHPE_METADATA_OFFSET = 0xC8
MEDIA_LIBRARY_PATTERNS = ("libav*", "libsw*", "libx26[45]*", "libaom*", "libSvtAv1*")
METALFX_SWAPCHAIN_MARKER = b"DXMT_METALFX_SPATIAL_SWAPCHAIN"
METALFX_SWAPCHAIN_LIBRARY = "DXMT/x64/d3d11.dll"
NGX_LIBRARY = "DXMT/x64/nvngx.dll"
# The entry points Streamline's sl.dlss and NGX-direct programs resolve from nvngx.dll.
NGX_VULKAN_EXPORTS = (
    "NVSDK_NGX_VULKAN_Init",
    "NVSDK_NGX_VULKAN_Shutdown",
    "NVSDK_NGX_VULKAN_GetCapabilityParameters",
    "NVSDK_NGX_VULKAN_AllocateParameters",
    "NVSDK_NGX_VULKAN_CreateFeature",
    "NVSDK_NGX_VULKAN_EvaluateFeature",
    "NVSDK_NGX_VULKAN_ReleaseFeature",
    "NVSDK_NGX_VULKAN_RequiredExtensions",
    "NVSDK_NGX_VULKAN_GetFeatureRequirements",
)
STEPMINISTRATOR_BINARY = "stepministrator.exe"


class RuntimeValidationError(ValueError):
    """The candidate does not satisfy the locked archive contract."""


def validate_structure(root: Path, required_paths: list[str]) -> None:
    if not root.is_dir():
        raise RuntimeValidationError(f"runtime root is not a directory: {root}")
    resolved_root = root.resolve()
    for relative in required_paths:
        path = root / relative
        if not path.is_file():
            raise RuntimeValidationError(f"missing required file: {relative}")
        try:
            path.resolve(strict=True).relative_to(resolved_root)
        except ValueError as error:
            raise RuntimeValidationError(
                f"required path escapes runtime root: {relative}"
            ) from error

    for directory, directory_names, file_names in os.walk(root, followlinks=False):
        for name in (*directory_names, *file_names):
            path = Path(directory) / name
            if not path.is_symlink():
                continue
            try:
                path.resolve(strict=True).relative_to(resolved_root)
            except (FileNotFoundError, ValueError) as error:
                raise RuntimeValidationError(
                    f"symlink escapes runtime root or is broken: {path.relative_to(root)}"
                ) from error


def _version(value: str) -> tuple[int, ...]:
    return tuple(int(component) for component in value.split("."))


def validate_64_bit_only(root: Path) -> None:
    """Reject the 32-bit Wine/DXMT payloads and the media stack dropped in 0.7.0."""

    for relative in LEGACY_PAYLOADS:
        if (root / relative).exists():
            raise RuntimeValidationError(f"legacy payload must be absent: {relative}")
    for pattern in MEDIA_LIBRARY_PATTERNS:
        for path in (root / "Wine/lib").glob(pattern):
            raise RuntimeValidationError(
                f"media library must be absent: {path.relative_to(root)}"
            )


def validate_link_references(path: Path, output: str) -> None:
    for line in output.splitlines()[1:]:
        reference = line.strip().split(" (", 1)[0]
        if not reference.startswith("/"):
            continue
        if reference.startswith(("/System/Library/", "/usr/lib/")):
            continue
        raise RuntimeValidationError(
            f"{path} has non-relocatable dependency: {reference}"
        )


def _runtime_architecture(required_paths: list[str]) -> str:
    """A lane is ARM64 when its interface names aarch64 Wine module directories."""

    if any("/aarch64-" in path for path in required_paths):
        return "aarch64"
    return "x86_64"


def _pe_section_offset(table: bytes, rva: int) -> int | None:
    """Map a virtual address to a file offset through the section table."""

    for start in range(0, len(table) - 39, 40):
        virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from(
            "<IIII", table, start + 8
        )
        span = max(virtual_size, raw_size)
        if virtual_address <= rva < virtual_address + span:
            return raw_offset + rva - virtual_address
    return None


def _pe_machine(path: Path) -> int:
    """Read the machine type from the PE header.

    An ARM64EC image keeps the x86-64 machine value and marks itself with CHPE
    metadata in the load configuration, so the pointer decides the architecture.
    """

    try:
        with path.open("rb") as file:
            dos = file.read(0x40)
            if len(dos) < 0x40 or dos[:2] != b"MZ":
                raise RuntimeValidationError(f"{path.name} is not a PE file")
            file.seek(int.from_bytes(dos[0x3C:0x40], "little"))
            header = file.read(24)
            if len(header) != 24 or header[:4] != b"PE\0\0":
                raise RuntimeValidationError(f"{path.name} has no PE header")
            machine = int.from_bytes(header[4:6], "little")
            sections = int.from_bytes(header[6:8], "little")
            optional = file.read(int.from_bytes(header[20:22], "little"))
            table = file.read(sections * 40)
            if machine != PE_MACHINE_X86_64:
                return machine
            if len(optional) < PE_DATA_DIRECTORY_OFFSET + 8 * (
                PE_LOAD_CONFIG_DIRECTORY + 1
            ):
                return machine
            if int.from_bytes(optional[:2], "little") != PE32_PLUS_MAGIC:
                return machine
            directory = PE_DATA_DIRECTORY_OFFSET + PE_LOAD_CONFIG_DIRECTORY * 8
            rva, size = struct.unpack_from("<II", optional, directory)
            if not rva or size < PE_CHPE_METADATA_OFFSET + 8:
                return machine
            offset = _pe_section_offset(table, rva)
            if offset is None:
                return machine
            file.seek(offset + PE_CHPE_METADATA_OFFSET)
            if int.from_bytes(file.read(8), "little"):
                return PE_MACHINE_ARM64EC
            return machine
    except OSError as error:
        raise RuntimeValidationError(f"cannot read PE header: {error}") from error


def _pe_optional_subsystem(path: Path) -> tuple[int, int]:
    """Read `(magic, subsystem)` from a PE optional header."""

    try:
        with path.open("rb") as file:
            dos = file.read(0x40)
            if len(dos) < 0x40 or dos[:2] != b"MZ":
                raise RuntimeValidationError(f"{path.name} is not a PE file")
            file.seek(int.from_bytes(dos[0x3C:0x40], "little"))
            header = file.read(24)
            if len(header) != 24 or header[:4] != b"PE\0\0":
                raise RuntimeValidationError(f"{path.name} has no PE header")
            optional = file.read(int.from_bytes(header[20:22], "little"))
    except OSError as error:
        raise RuntimeValidationError(f"cannot read PE header: {error}") from error
    if len(optional) < PE_OPTIONAL_SUBSYSTEM_OFFSET + 2:
        raise RuntimeValidationError(f"{path.name} has a truncated PE optional header")
    magic = int.from_bytes(optional[:2], "little")
    subsystem = int.from_bytes(
        optional[PE_OPTIONAL_SUBSYSTEM_OFFSET : PE_OPTIONAL_SUBSYSTEM_OFFSET + 2],
        "little",
    )
    return magic, subsystem


def validate_required_architectures(root: Path, required_paths: list[str]) -> int:
    architecture = _runtime_architecture(required_paths)
    checked = 0
    for relative in required_paths:
        path = root / relative
        kind = subprocess.run(
            ["file", "-b", str(path)], capture_output=True, check=True, text=True
        ).stdout.strip()
        is_pe = relative.startswith("DXMT/") or any(
            f"/{module}-windows/" in relative for module in ("x86_64", "aarch64")
        )
        if is_pe and architecture == "aarch64":
            machine = _pe_machine(path)
            if path.name == STEPMINISTRATOR_BINARY:
                if machine != PE_MACHINE_ARM64:
                    raise RuntimeValidationError(
                        f"{relative} must be native AArch64 PE, got "
                        f"{PE_MACHINE_NAMES.get(machine, hex(machine))}"
                    )
                magic, subsystem = _pe_optional_subsystem(path)
                if magic != PE32_PLUS_MAGIC or subsystem != PE_SUBSYSTEM_WINDOWS_GUI:
                    raise RuntimeValidationError(
                        f"{relative} must be a PE32+ Windows GUI executable "
                        f"(magic=0x{magic:04X}, subsystem={subsystem})"
                    )
            elif machine not in ARM64_PE_MACHINES:
                raise RuntimeValidationError(
                    f"{relative} has unexpected PE architecture: "
                    f"{PE_MACHINE_NAMES.get(machine, hex(machine))}"
                )
        else:
            expected = (
                ("PE32+ executable", "x86-64")
                if is_pe
                else ("Mach-O", "arm64" if architecture == "aarch64" else "x86_64")
            )
            if not all(fragment in kind for fragment in expected):
                raise RuntimeValidationError(
                    f"{relative} has unexpected architecture: {kind}"
                )
        if relative.startswith("DXMT/") and path.name in (
            "d3d10core.dll",
            "d3d11.dll",
            "dxgi.dll",
            "nvngx.dll",
        ):
            # Wine's DOS-stub marker overrides native-first DLL loading. The
            # build recipe clears it for these payloads, but keeps winemetal builtin.
            with path.open("rb") as file:
                file.seek(64)
                marker = file.read(32)
            if marker.startswith((b"Wine builtin DLL\0", b"Wine placeholder DLL\0")):
                raise RuntimeValidationError(
                    f"{relative}: native DXMT payload retains a Wine loader marker; "
                    "apply the build recipe's DOS-stub preparation"
                )
        checked += 1
    return checked


def validate_metalfx_support(root: Path, features: dict[str, Any]) -> None:
    """Require the upstream DXMT MetalFX spatial swapchain switch when enabled."""
    if not features.get("metalFXSpatialUpscaling"):
        return
    payload = root / METALFX_SWAPCHAIN_LIBRARY
    try:
        if METALFX_SWAPCHAIN_MARKER not in payload.read_bytes():
            raise RuntimeValidationError(
                f"{METALFX_SWAPCHAIN_LIBRARY} lacks the MetalFX swapchain switch"
            )
    except OSError as error:
        raise RuntimeValidationError(
            f"cannot read the MetalFX swapchain library: {error}"
        ) from error


def validate_ngx_vulkan_exports(root: Path, required_paths: list[str]) -> None:
    """Require the NGX Vulkan entry points in `nvngx.dll` when the lane ships it."""
    if NGX_LIBRARY not in required_paths:
        return
    try:
        payload = root / NGX_LIBRARY
        data = payload.read_bytes()
    except OSError as caught_error:
        raise RuntimeValidationError(
            f"cannot read the NGX library: {caught_error}"
        ) from caught_error
    # Export names sit in the export directory as NUL-terminated strings.
    missing = [
        name for name in NGX_VULKAN_EXPORTS if f"\0{name}\0".encode() not in data
    ]
    if missing:
        raise RuntimeValidationError(
            f"{NGX_LIBRARY} lacks the NGX Vulkan exports: {', '.join(missing)}"
        )


def validate_macho_targets(
    root: Path,
    maximum: str,
    baseline_root: Path | None = None,
    warn_newer: bool = False,
) -> tuple[int, int]:
    checked = 0
    inherited = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        kind = subprocess.run(
            ["file", "-b", str(path)], capture_output=True, check=True, text=True
        ).stdout
        if "Mach-O" not in kind:
            continue
        checked += 1
        links = subprocess.run(
            ["otool", "-L", str(path)], capture_output=True, check=True, text=True
        ).stdout
        validate_link_references(path.relative_to(root), links)
        output = subprocess.run(
            ["vtool", "-show-build", str(path)],
            capture_output=True,
            check=True,
            text=True,
        ).stdout
        versions = MINOS_PATTERN.findall(output)
        if not versions:
            raise RuntimeValidationError(
                f"Mach-O has no readable minimum target: {path.relative_to(root)}"
            )
        for minimum in versions:
            if _version(minimum) > _version(maximum):
                baseline = (
                    baseline_root / path.relative_to(root) if baseline_root else None
                )
                if (
                    baseline
                    and baseline.is_file()
                    and filecmp.cmp(path, baseline, shallow=False)
                ):
                    inherited += 1
                    continue
                message = f"{path.relative_to(root)} requires macOS {minimum}, newer than {maximum}"
                if warn_newer:
                    warning(message)
                    continue
                raise RuntimeValidationError(message)
    return checked, inherited


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--target")
    parser.add_argument(
        "--report", type=Path, help="write the JSON validation report to this path"
    )
    parser.add_argument(
        "--require-64-bit-only",
        action="store_true",
        help="reject i386, DXMT x32, GStreamer, and FFmpeg payloads (clean builds)",
    )
    arguments = parser.parse_args(argv)
    lane = load_lock(LOCK_PATH).lane(arguments.target)
    if arguments.require_64_bit_only and lane.build == "external":
        error(
            "external targets keep the i386 WoW64 payload; "
            "do not pass --require-64-bit-only"
        )
        return 1
    required_paths = list(lane.interface.staged_paths())
    try:
        validate_structure(arguments.runtime, required_paths)
        if arguments.require_64_bit_only:
            validate_64_bit_only(arguments.runtime)
        architecture_count = validate_required_architectures(
            arguments.runtime, required_paths
        )
        validate_metalfx_support(arguments.runtime, lane.interface.features)
        validate_ngx_vulkan_exports(arguments.runtime, required_paths)
        # The external ARM64 Wine tree is built upstream and sometimes ships binaries
        # with a newer minimum macOS; report them without blocking the release.
        macho_count, inherited_count = validate_macho_targets(
            arguments.runtime,
            lane.minimum_macos,
            arguments.baseline,
            warn_newer=lane.build == "external",
        )
    except (
        RuntimeValidationError,
        OSError,
        subprocess.CalledProcessError,
    ) as caught_error:
        error(str(caught_error))
        return 1
    report = arguments.report or (
        BUILD_ROOT / "reports" / f"{arguments.runtime.parent.name}-validation.json"
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        json.dumps(
            {
                "runtime": str(arguments.runtime.resolve()),
                "target": lane.name,
                "deploymentTarget": lane.minimum_macos,
                "minimumMacOS": lane.minimum_macos,
                "requiredArchitecturesChecked": architecture_count,
                "machoFilesChecked": macho_count,
                "inheritedMachOAboveTarget": inherited_count,
                "releaseEligible": inherited_count == 0,
                "status": "valid" if inherited_count == 0 else "valid-canary",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    success(f"Validated {macho_count} Mach-O files")
    print(report)
    return 0
