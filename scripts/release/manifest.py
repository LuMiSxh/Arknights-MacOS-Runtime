# SPDX-License-Identifier: MPL-2.0

"""Write the per-architecture runtime manifests and the release `SHA256SUMS`.

Run this last, after the deltas exist. A manifest tells the client everything it needs to
install one architecture: the archive, the deltas, the interface, the component versions,
and the provenance. `docs/runtime-format.md` documents the shape.
"""

import json
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
)

from scripts.lanes import manifest_name
from scripts.lib.artifact import ArtifactError, sha256, write_checksums
from scripts.lib.console import error, info, make_app, run_app, success
from scripts.lock.model import LOCK_PATH, Lock, LockError
from scripts.lock.parse import load_lock
from scripts.lock.serialize import interface_to_dict
from scripts.release.fingerprint import lane_fingerprint

SCHEMA_VERSION = 1
BUILD_REPOSITORY = "https://github.com/LuMiSxh/Arknights-MacOS-Runtime"
# The release notes are the release body, not an asset.
NOT_ASSETS = ("RELEASE-NOTES.md",)

SHA256_PATTERN = r"^[0-9a-f]{64}$"
type Sha256 = Annotated[StrictStr, Field(pattern=SHA256_PATTERN)]
type NonEmptyStr = Annotated[StrictStr, Field(min_length=1)]


class ManifestError(ValueError):
    """The release files cannot form a manifest."""


class ArchiveRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    name: NonEmptyStr
    sha256: Sha256
    size_bytes: Annotated[StrictInt, Field(ge=0, alias="sizeBytes")]


class DeltaRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    from_version: NonEmptyStr = Field(alias="from")
    name: NonEmptyStr
    sha256: Sha256
    size_bytes: Annotated[StrictInt, Field(ge=0, alias="sizeBytes")]


class LauncherInterface(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: NonEmptyStr
    target: NonEmptyStr


class DxmtInterface(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    payload_directory: NonEmptyStr = Field(alias="payloadDirectory")
    destinations: dict[NonEmptyStr, NonEmptyStr]
    libraries: list[NonEmptyStr]


class RuntimeFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    hardware_cursor: StrictBool = Field(alias="hardwareCursor")
    metalfx_spatial_upscaling: StrictBool = Field(alias="metalFXSpatialUpscaling")
    native_fullscreen_space: StrictBool = Field(alias="nativeFullscreenSpace")


class RuntimeInterface(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    executables: list[NonEmptyStr]
    required_files: list[NonEmptyStr] = Field(alias="requiredFiles")
    mac_driver: NonEmptyStr = Field(alias="macDriver")
    launcher: LauncherInterface
    dxmt: DxmtInterface
    features: RuntimeFeatures


class RuntimeReleaseManifest(BaseModel):
    """Validated wire contract of `runtime-<arch>.json`."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    schema_version: Literal[1] = Field(alias="schemaVersion")
    arch: Literal["x86_64", "arm64"]
    version: NonEmptyStr
    minimum_macos: NonEmptyStr = Field(alias="minimumMacOS")
    archive: ArchiveRecord
    deltas: list[DeltaRecord]
    interface: RuntimeInterface
    components: dict[NonEmptyStr, NonEmptyStr]
    provenance: dict[NonEmptyStr, NonEmptyStr]


def _repository(url: str) -> str:
    return url.removesuffix(".git")


def delta_records(dist: Path, arch: str) -> list[dict[str, Any]]:
    """Return one record per delta archive of `arch` in `dist`, sorted by source version."""
    prefix, suffix = f"runtime-{arch}-from-", ".delta.tar.xz"
    records = []
    for path in sorted(dist.glob(f"{prefix}*{suffix}")):
        records.append(
            {
                "from": path.name.removeprefix(prefix).removesuffix(suffix),
                "name": path.name,
                "sha256": sha256(path),
                "sizeBytes": path.stat().st_size,
            }
        )
    return records


def _provenance(fragment: dict[str, Any], lock: Lock) -> dict[str, str]:
    """Return the flat provenance keys that the client stores per lane."""
    lane = lock.lane(fragment["target"])
    provenance = {
        "buildRepository": BUILD_REPOSITORY,
        "buildCommit": fragment["buildCommit"],
    }
    external = fragment["wine"].get("externalBuild")
    if external is not None:
        provenance["externalBuildRepository"] = external["repository"]
        provenance["externalBuildCommit"] = external["commit"]
    for name in ("wine", "dxmt"):
        provenance[f"{name}Repository"] = _repository(fragment[name]["repository"])
        provenance[f"{name}Commit"] = fragment[name]["commit"]
    if lane.base is not None:
        moltenvk = lane.base.provenance["moltenvk"]
        provenance["moltenvkRepository"] = _repository(moltenvk.repository)
        provenance["moltenvkCommit"] = moltenvk.commit
        provenance["nixpkgsRepository"] = _repository(lock.nixpkgs.repository)
        provenance["nixpkgsCommit"] = lock.nixpkgs.commit
        provenance["baseRecipeRepository"] = _repository(lane.base.recipe.repository)
        provenance["baseRecipeCommit"] = lane.base.recipe.commit
        provenance["baseArchiveUrl"] = lane.base.download.url
        provenance["baseArchiveSha256"] = lane.base.download.sha256
    return provenance


def build_manifest(
    fragment: dict[str, Any],
    deltas: list[dict[str, Any]],
    lock: Lock,
) -> dict[str, Any]:
    """Return the validated manifest of one lane from its provenance fragment and lock."""
    target = fragment["target"]
    lane = lock.lane(target)
    components = {
        name: fragment[name]["version"]
        for name in ("wine", "dxmt")
        if fragment[name].get("version")
    }
    raw = {
        "schemaVersion": SCHEMA_VERSION,
        "arch": fragment["arch"],
        "version": fragment["version"],
        "minimumMacOS": lane.minimum_macos,
        "archive": {
            key: fragment["runtimeArchive"][key]
            for key in ("name", "sha256", "sizeBytes")
        },
        "deltas": deltas,
        "interface": interface_to_dict(lane.interface),
        "components": components,
        "provenance": _provenance(fragment, lock),
    }
    try:
        validated = RuntimeReleaseManifest.model_validate(raw)
    except ValidationError as problem:
        raise ManifestError(f"invalid manifest for {target}: {problem}") from problem
    return validated.model_dump(by_alias=True)


def _check_fragment_lock(fragment: dict[str, Any], lock_path: Path) -> None:
    """Verify that `fragment` matches the current lock (or lane fingerprint when reused)."""
    target = fragment["target"]
    runtime_lock = fragment["runtimeLock"]
    if fragment.get("reusedFrom"):
        recorded_fingerprint = runtime_lock.get("laneInputSha256")
        expected_fingerprint = lane_fingerprint(lock_path.parent, target)
        if not recorded_fingerprint or recorded_fingerprint != expected_fingerprint:
            raise ManifestError(
                f"reused {target} lane fingerprint does not match the current repository inputs"
            )
        return
    if runtime_lock["sha256"] != sha256(lock_path):
        raise ManifestError(
            f"{lock_path.name} differs from the lock that built {target}"
        )


def write_manifests(dist: Path, lock_path: Path = LOCK_PATH) -> list[Path]:
    """Write `runtime-<arch>.json` for every runtime that `provenance.json` lists."""
    try:
        provenance = json.loads((dist / "provenance.json").read_text(encoding="utf-8"))
        lock = load_lock(lock_path)
    except (OSError, ValueError) as problem:
        raise ManifestError(f"cannot read the release inputs: {problem}") from problem
    paths = []
    for fragment in provenance["runtimes"]:
        _check_fragment_lock(fragment, lock_path)
        arch = fragment["arch"]
        manifest = build_manifest(fragment, delta_records(dist, arch), lock)
        path = dist / manifest_name(arch)
        path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def finalize(dist: Path, lock_path: Path = LOCK_PATH) -> list[Path]:
    """Write the manifests, then `SHA256SUMS` over every asset in `dist`."""
    manifests = write_manifests(dist, lock_path)
    write_checksums(dist, exclude=NOT_ASSETS)
    return manifests


app = make_app(__doc__)


@app.command()
def cmd_manifest(
    dist: Annotated[Path, typer.Option("--dist", help="Combined release directory.")],
) -> None:
    try:
        manifests = finalize(dist)
    except (ManifestError, LockError, ArtifactError, OSError) as problem:
        error(str(problem))
        raise typer.Exit(1) from problem
    for path in manifests:
        info(f"wrote {path.name}")
    success("wrote SHA256SUMS")


def main(argv: list[str] | None = None) -> int:
    return run_app(app, argv, prog_name="-m scripts release manifest")
