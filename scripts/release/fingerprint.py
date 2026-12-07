# SPDX-License-Identifier: MPL-2.0

"""Deterministic per-lane input fingerprint for skipping unchanged lane builds.

Each runtime lane computes a SHA-256 over the exact slice of `runtime.lock.json`,
license metadata, and repository source/build files that affect that lane's output.
A change confined to one lane (for example a KosmicKrisp patch or `native-arm64`
assembly script) leaves the other lane's fingerprint unchanged so a release can reuse
the unchanged lane's verified artifacts from the previous published release.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.lib.artifact import sha256
from scripts.release.licenses import EXTERNAL_NOTICE_FILES

FINGERPRINT_SCHEMA_VERSION = 1

SHARED_FILES: tuple[str, ...] = (
    "scripts/build.py",
    "scripts/build_common.py",
    "scripts/validate_runtime.py",
    "scripts/lanes/__init__.py",
    "scripts/lanes/dxmt.py",
    "scripts/lanes/inventory.py",
    "scripts/lanes/package.py",
    "scripts/lib/artifact.py",
    "scripts/release/fingerprint.py",
    "scripts/release/licenses.py",
    "scripts/release/provenance.py",
    "scripts/release/verify.py",
)

LANE_FILES: dict[str, tuple[str, ...]] = {
    "rosetta-x86_64": ("scripts/lanes/x86_64.py",),
    "native-arm64": (
        "scripts/lanes/arm64.py",
        "scripts/lanes/arm64_assemble.py",
        "scripts/lanes/arm64_dxmt.py",
        "scripts/lanes/arm64_external.py",
        "scripts/lanes/arm64_mesa.py",
        "scripts/lanes/arm64_stepministrator.py",
        "pyproject.toml",
        "uv.lock",
        "docs/arm/README.md",
    ),
}

LANE_DIRECTORIES: dict[str, tuple[str, ...]] = {
    "rosetta-x86_64": (),
    "native-arm64": (
        "helpers/stepministrator",
        "wine-build-new",
    ),
}

LANE_SHARED_LOCK_KEYS: dict[str, tuple[str, ...]] = {
    "rosetta-x86_64": ("nixpkgs",),
    "native-arm64": ("toolchain",),
}


def _file_digest(root: Path, relative: str) -> str:
    path = root / relative
    if path.is_file() and not path.is_symlink():
        return sha256(path)
    return "<missing>"


def _directory_digests(root: Path, relative: str) -> dict[str, str]:
    directory = root / relative
    if not directory.is_dir():
        return {}
    digests: dict[str, str] = {}
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        digests[path.relative_to(root).as_posix()] = sha256(path)
    return digests


def _license_slice(root: Path, target: str) -> dict[str, Any]:
    licenses_root = root / "LICENSES"
    index_path = licenses_root / "index.json"
    if not index_path.is_file():
        return {}
    index = json.loads(index_path.read_text(encoding="utf-8"))
    components = [
        component
        for component in index.get("components", [])
        if isinstance(component, dict) and target in component.get("targets", [target])
    ]
    referenced: set[str] = set()
    for component in components:
        for relative in component.get("files", []):
            if isinstance(relative, str):
                referenced.add(relative)
        notice = component.get("notice")
        if isinstance(notice, str):
            referenced.add(notice)
    if target == "native-arm64":
        referenced.update(EXTERNAL_NOTICE_FILES)
    result: dict[str, Any] = {
        "components": components,
        "files": {
            relative: _file_digest(licenses_root, relative)
            for relative in sorted(referenced)
        },
    }
    if target == "rosetta-x86_64" and "nixpkgs" in index:
        result["nixpkgs"] = index["nixpkgs"]
    return result


def lane_fingerprint_inputs(repository_root: Path, target: str) -> dict[str, Any]:
    """Return the canonical JSON-serializable structure hashed for `target`."""

    if target not in LANE_FILES:
        raise ValueError(f"unknown runtime target for fingerprint: {target}")
    lock_path = repository_root / "runtime.lock.json"
    document = json.loads(lock_path.read_text(encoding="utf-8"))
    if target not in document.get("lanes", {}):
        raise ValueError(f"target {target!r} is missing from {lock_path}")

    shared_section = document.get("shared") or {}
    shared_lock = {
        key: shared_section[key]
        for key in LANE_SHARED_LOCK_KEYS[target]
        if key in shared_section
    }
    lane_patches = [
        {
            "id": patch["id"],
            "component": patch["component"],
            "number": patch["number"],
            "file": patch["files"][target],
        }
        for patch in document.get("patches", [])
        if target in patch.get("files", {})
    ]

    files: dict[str, str] = {}
    for relative in (*SHARED_FILES, *LANE_FILES[target]):
        files[relative] = _file_digest(repository_root, relative)
    for directory in LANE_DIRECTORIES[target]:
        files.update(_directory_digests(repository_root, directory))

    return {
        "schemaVersion": FINGERPRINT_SCHEMA_VERSION,
        "target": target,
        "lane": document["lanes"][target],
        "sharedLock": shared_lock,
        "patches": lane_patches,
        "licenses": _license_slice(repository_root, target),
        "files": files,
    }


def lane_fingerprint(repository_root: Path, target: str) -> str:
    """Return the SHA-256 hex digest of all repository inputs that affect `target`."""

    payload = json.dumps(
        lane_fingerprint_inputs(repository_root, target),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
