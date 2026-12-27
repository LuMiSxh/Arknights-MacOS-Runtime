# SPDX-License-Identifier: MPL-2.0

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from scripts.release.manifest import ManifestError, RuntimeReleaseManifest, finalize
from scripts.tests.lock_fixture import lock_text, synthetic_lock

VERSION = "1.0.2"
DELTA = "runtime-arm64-from-1.0.1.delta.tar.xz"
DOWNLOAD = "https://github.com/LuMiSxh/Arknights-MacOS-Runtime/releases/download/v1.0.2"
LANES = (("rosetta-x86_64", "x86_64"), ("native-arm64", "arm64"))


def _fragment(target: str, arch: str, lock_sha256: str) -> dict[str, Any]:
    sources = synthetic_lock([])["lanes"][target]["sources"]
    return {
        "target": target,
        "arch": arch,
        "version": VERSION,
        "runtimeLock": {"sha256": lock_sha256},
        "wine": dict(sources["wine"]),
        "dxmt": dict(sources["dxmt"]),
        "runtimeArchive": {
            "name": f"runtime-{arch}.tar.xz",
            "sha256": ("a" if arch == "x86_64" else "b") * 64,
            "sizeBytes": 58388328,
        },
    }


def _release(root: Path) -> tuple[Path, Path, list[dict[str, Any]]]:
    lock_path = root / "runtime.lock.toml"
    lock_path.write_text(lock_text(synthetic_lock([])), encoding="utf-8")
    dist = root / "dist"
    dist.mkdir()
    (dist / "RELEASE-NOTES.md").write_text("notes")
    (dist / DELTA).write_bytes(b"delta")
    digest = hashlib.sha256(lock_path.read_bytes()).hexdigest()
    fragments = [_fragment(target, arch, digest) for target, arch in LANES]
    return dist, lock_path, fragments


def _finalize(dist: Path, lock_path: Path, fragments: list[dict[str, Any]]) -> Path:
    (dist / "provenance.json").write_text(json.dumps({"runtimes": fragments}))
    return finalize(dist, lock_path)


def _component(name: str, digit: str, version: str) -> dict[str, str]:
    return {
        "version": version,
        "repository": f"https://github.com/example/{name}",
        "commit": digit * 40,
    }


EXPECTED = {
    "schemaVersion": 5,
    "version": VERSION,
    "lanes": {
        "x86_64": {
            "minimumMacOS": "15.0",
            "archive": {
                "url": f"{DOWNLOAD}/runtime-x86_64.tar.xz",
                "sha256": "a" * 64,
                "sizeBytes": 58388328,
            },
            "deltas": [],
            "components": {
                "wine": _component("wine", "a", "11.17"),
                "dxmt": _component("dxmt", "b", "0.80"),
                "moltenvk": _component("moltenvk", "e", "1.4.2"),
            },
        },
        "arm64": {
            "minimumMacOS": "26.5",
            "archive": {
                "url": f"{DOWNLOAD}/runtime-arm64.tar.xz",
                "sha256": "b" * 64,
                "sizeBytes": 58388328,
            },
            "deltas": [
                {
                    "from": "1.0.1",
                    "url": f"{DOWNLOAD}/{DELTA}",
                    "sha256": "4f4a9410ffcdf895c4adb880659e9b5c0dd1f23a30790684340b3eaacb045398",
                    "sizeBytes": 5,
                }
            ],
            "components": {
                "wine": _component("wine", "2", "11.18"),
                "dxmt": _component("dxmt", "4", "0.80"),
            },
        },
    },
}


def test_finalize_writes_one_manifest_in_contract_order(tmp_path):
    path = _finalize(*_release(tmp_path))

    assert path == tmp_path / "dist" / "runtime.json"
    assert path.read_text(encoding="utf-8") == json.dumps(EXPECTED, indent=2) + "\n"


def test_sha256sums_lists_the_manifest_but_not_the_release_notes(tmp_path):
    path = _finalize(*_release(tmp_path))

    sums = (path.parent / "SHA256SUMS").read_text().splitlines()
    assert [line.split("  ")[1] for line in sums] == [
        "provenance.json",
        DELTA,
        "runtime.json",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda fragments: fragments.pop(), "one fragment per lane"),
        (lambda fragments: fragments[1].update(version="1.0.3"), "disagree"),
        (lambda fragments: fragments[0]["wine"].pop("version"), "wine.version"),
        (lambda fragments: fragments[0]["dxmt"].pop("repository"), "dxmt.repository"),
        (lambda fragments: fragments[1]["wine"].pop("commit"), "wine.commit"),
    ],
)
def test_finalize_rejects_an_incomplete_release(tmp_path, change, message):
    dist, lock_path, fragments = _release(tmp_path)
    change(fragments)

    with pytest.raises(ManifestError, match=message):
        _finalize(dist, lock_path, fragments)
    assert not (dist / "runtime.json").exists()


@pytest.mark.parametrize(
    "change",
    [
        lambda manifest: manifest.update(interface={}),
        lambda manifest: manifest["lanes"]["arm64"]["archive"].update(sha256="no"),
        lambda manifest: manifest["lanes"]["x86_64"]["components"].pop("moltenvk"),
    ],
)
def test_manifest_schema_rejects_unknown_missing_and_invalid_values(change):
    manifest = json.loads(json.dumps(EXPECTED))
    change(manifest)

    with pytest.raises(ValidationError):
        RuntimeReleaseManifest.model_validate(manifest)
