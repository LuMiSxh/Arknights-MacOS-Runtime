# SPDX-License-Identifier: MPL-2.0

"""Serialize a typed `Lock` back into canonical `runtime.lock.json` text."""

import json
from typing import Any

from scripts.lock.model import (
    Artifact,
    Base,
    BinaryPatch,
    Download,
    Interface,
    Lane,
    Lock,
    Patch,
    Source,
    WineBuildNewExport,
)
from scripts.lock.parse import SCHEMA_VERSION, parse_lock


def _source_dict(source: Source) -> dict[str, Any]:
    data: dict[str, Any] = {
        "repository": source.repository,
        "commit": source.commit,
    }
    if source.version is not None:
        data["version"] = source.version
    return data


def _download_dict(download: Download) -> dict[str, str]:
    return {
        "url": download.url,
        "sha256": download.sha256,
    }


def _base_dict(base: Base) -> dict[str, Any]:
    return {
        **_download_dict(base.download),
        "recipe": _source_dict(base.recipe),
        "provenance": {
            name: _source_dict(source) for name, source in base.provenance.items()
        },
    }


def _binary_patch_dict(patch: BinaryPatch) -> dict[str, Any]:
    return {
        "id": patch.id,
        "path": patch.path,
        "offset": patch.offset,
        "before": patch.before.hex(),
        "after": patch.after.hex(),
        "sha256Before": patch.sha256_before,
        "sha256After": patch.sha256_after,
        "source": patch.source,
    }


def _artifact_dict(artifact: Artifact) -> dict[str, Any]:
    data: dict[str, Any] = {
        "catalog": artifact.catalog,
        "release": artifact.release,
        "sha256": artifact.sha256,
    }
    if artifact.binary_patches:
        data["binaryPatches"] = [
            _binary_patch_dict(patch) for patch in artifact.binary_patches
        ]
    return data


def interface_to_dict(interface: Interface) -> dict[str, Any]:
    """Return the JSON object for one lane's `interface` section."""
    return {
        "executables": list(interface.executables),
        "requiredFiles": list(interface.required_files),
        "macDriver": interface.mac_driver,
        "launcher": {
            "path": interface.launcher.path,
            "target": interface.launcher.target,
        },
        "dxmt": {
            "payloadDirectory": interface.dxmt.directory,
            "destinations": dict(interface.dxmt.destinations),
            "libraries": list(interface.dxmt.libraries),
        },
        "features": dict(interface.features),
    }


def _lane_dict(lane: Lane) -> dict[str, Any]:
    data: dict[str, Any] = {
        "arch": lane.arch,
        "build": lane.build,
        "minimumMacOS": lane.minimum_macos,
        "sources": {
            name: _source_dict(source) for name, source in lane.sources.items()
        },
    }
    if lane.base is not None:
        data["base"] = _base_dict(lane.base)
    if lane.artifact is not None:
        data["artifact"] = _artifact_dict(lane.artifact)
    data["interface"] = interface_to_dict(lane.interface)
    return data


def _patch_dict(patch: Patch) -> dict[str, Any]:
    return {
        "number": patch.number,
        "id": patch.id,
        "component": patch.component,
        "gate": patch.gate,
        "default": patch.default,
        "files": {
            lane: {"path": file.path, "sha256": file.sha256}
            for lane, file in patch.files.items()
        },
    }


def _export_dict(export: WineBuildNewExport) -> dict[str, Any]:
    return {
        "wine-build-new": {
            "lane": export.lane,
            "wineBase": export.wine_base,
            "queueBefore": export.queue_before,
            "firstOrder": export.first_order,
            "optionalPatches": sorted(export.optional_patches),
        }
    }


def lock_to_dict(lock: Lock) -> dict[str, Any]:
    """Convert a typed `Lock` to the canonical schema-4 dictionary."""
    return {
        "schemaVersion": SCHEMA_VERSION,
        "shared": {
            "toolchain": {
                "llvmMingw": (
                    None if lock.llvm_mingw is None else _download_dict(lock.llvm_mingw)
                )
            },
            "nixpkgs": _source_dict(lock.nixpkgs),
        },
        "lanes": {name: _lane_dict(lane) for name, lane in lock.lanes.items()},
        "patches": [_patch_dict(patch) for patch in lock.patches],
        "export": _export_dict(lock.export),
    }


def serialize_lock(lock: Lock) -> str:
    """Validate and serialize `lock` as canonical `runtime.lock.json` text."""
    document = lock_to_dict(lock)
    parse_lock(document, verify_files=False)
    return json.dumps(document, indent=2) + "\n"
