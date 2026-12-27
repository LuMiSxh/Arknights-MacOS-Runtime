# SPDX-License-Identifier: MPL-2.0

"""Write the runtime manifest `runtime.json` and the release `SHA256SUMS`.

Run this last, after the deltas exist. The manifest tells the client what to download for
each lane: the archive, the deltas, and the component versions. `docs/runtime-format.md`
is the contract.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    ValidationError,
)

from scripts.lanes import (
    MANIFEST_NAME,
    REQUIRED_TARGETS,
    delta_archive_name,
    release_tag,
)
from scripts.lib.artifact import ArtifactError, sha256, write_checksums
from scripts.lib.console import error, info, make_app, run_app, success
from scripts.lock.model import LOCK_PATH, Lock, LockError
from scripts.lock.parse import load_lock
from scripts.release.fingerprint import lane_fingerprint
from scripts.release.verify import ReleaseValidationError, normalize_version

SCHEMA_VERSION = 5
BUILD_REPOSITORY = "https://github.com/LuMiSxh/Arknights-MacOS-Runtime"
# The release notes are the release body, not an asset.
NOT_ASSETS = ("RELEASE-NOTES.md",)

type NonEmptyStr = Annotated[StrictStr, Field(min_length=1)]
type Sha256 = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
type Commit = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{40}$")]
type HttpsUrl = Annotated[StrictStr, Field(pattern=r"^https://\S+$")]


class ManifestError(ValueError):
    """The release files cannot form a manifest."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class ArchiveRecord(_Record):
    url: HttpsUrl
    sha256: Sha256
    size_bytes: Annotated[StrictInt, Field(gt=0, alias="sizeBytes")]


class DeltaRecord(_Record):
    from_version: NonEmptyStr = Field(alias="from")
    url: HttpsUrl
    sha256: Sha256
    size_bytes: Annotated[StrictInt, Field(gt=0, alias="sizeBytes")]


class ComponentRecord(_Record):
    version: NonEmptyStr
    repository: HttpsUrl
    commit: Commit


class Components(_Record):
    wine: ComponentRecord
    dxmt: ComponentRecord


class RosettaComponents(Components):
    moltenvk: ComponentRecord


class LaneRecord[C: Components](_Record):
    minimum_macos: Annotated[
        StrictStr, Field(pattern=r"^[0-9]+\.[0-9]+$", alias="minimumMacOS")
    ]
    archive: ArchiveRecord
    deltas: list[DeltaRecord]
    components: C


class LaneRecords(_Record):
    x86_64: LaneRecord[RosettaComponents]
    arm64: LaneRecord[Components]


class RuntimeReleaseManifest(_Record):
    """Validated wire contract of `runtime.json`."""

    schema_version: Literal[5] = Field(alias="schemaVersion")
    version: NonEmptyStr
    lanes: LaneRecords


def asset_url(version: str, name: str) -> str:
    """Return the download URL of one asset of the release `version`."""
    return f"{BUILD_REPOSITORY}/releases/download/{release_tag(version)}/{name}"


def delta_records(dist: Path, arch: str, version: str) -> list[dict[str, Any]]:
    """Return one record per delta archive of `arch` in `dist`, sorted by file name."""
    prefix, suffix = delta_archive_name(arch, "*").split("*")
    return [
        {
            "from": path.name.removeprefix(prefix).removesuffix(suffix),
            "url": asset_url(version, path.name),
            "sha256": sha256(path),
            "sizeBytes": path.stat().st_size,
        }
        for path in sorted(dist.glob(delta_archive_name(arch, "*")))
    ]


def _component(pin: Mapping[str, Any]) -> dict[str, Any]:
    """Return the manifest keys that `pin` has; validation reports the missing ones."""
    record = {
        key: pin[key] for key in ("version", "repository", "commit") if key in pin
    }
    if isinstance(record.get("repository"), str):
        record["repository"] = record["repository"].removesuffix(".git")
    return record


def _lane_record(
    fragment: Mapping[str, Any], deltas: list[dict[str, Any]], lock: Lock
) -> dict[str, Any]:
    lane = lock.lane(fragment["target"])
    archive = fragment["runtimeArchive"]
    components = {name: _component(fragment[name]) for name in ("wine", "dxmt")}
    if lane.base is not None:
        moltenvk = lane.base.provenance["moltenvk"]
        components["moltenvk"] = _component(
            {
                "version": moltenvk.version,
                "repository": moltenvk.repository,
                "commit": moltenvk.commit,
            }
        )
    return {
        "minimumMacOS": lane.minimum_macos,
        "archive": {
            "url": asset_url(fragment["version"], archive["name"]),
            "sha256": archive["sha256"],
            "sizeBytes": archive["sizeBytes"],
        },
        "deltas": deltas,
        "components": components,
    }


def build_manifest(
    fragments: Sequence[Mapping[str, Any]], dist: Path, lock: Lock
) -> dict[str, Any]:
    """Return the validated manifest of the release that `fragments` describe."""
    targets = sorted(fragment["target"] for fragment in fragments)
    if targets != sorted(REQUIRED_TARGETS):
        raise ManifestError(
            f"the manifest needs one fragment per lane {sorted(REQUIRED_TARGETS)}, "
            f"got {targets}"
        )
    versions = {fragment["version"] for fragment in fragments}
    if len(versions) != 1:
        raise ManifestError(f"the lanes disagree on the version: {sorted(versions)}")
    version = normalize_version(versions.pop())
    raw = {
        "schemaVersion": SCHEMA_VERSION,
        "version": version,
        "lanes": {
            fragment["arch"]: _lane_record(
                fragment, delta_records(dist, fragment["arch"], version), lock
            )
            for fragment in fragments
        },
    }
    try:
        validated = RuntimeReleaseManifest.model_validate(raw)
    except ValidationError as problem:
        raise ManifestError(f"invalid manifest: {problem}") from problem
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


def write_manifest(dist: Path, lock_path: Path = LOCK_PATH) -> Path:
    """Write `runtime.json` for the lanes that `provenance.json` lists."""
    try:
        provenance = json.loads((dist / "provenance.json").read_text(encoding="utf-8"))
        lock = load_lock(lock_path)
    except (OSError, ValueError) as problem:
        raise ManifestError(f"cannot read the release inputs: {problem}") from problem
    fragments = provenance["runtimes"]
    for fragment in fragments:
        _check_fragment_lock(fragment, lock_path)
    manifest = build_manifest(fragments, dist, lock)
    path = dist / MANIFEST_NAME
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def finalize(dist: Path, lock_path: Path = LOCK_PATH) -> Path:
    """Write the manifest, then `SHA256SUMS` over every asset in `dist`."""
    manifest = write_manifest(dist, lock_path)
    write_checksums(dist, exclude=NOT_ASSETS)
    return manifest


app = make_app(__doc__)


@app.command()
def cmd_manifest(
    dist: Annotated[Path, typer.Option("--dist", help="Combined release directory.")],
) -> None:
    try:
        manifest = finalize(dist)
    except (
        ManifestError,
        ReleaseValidationError,
        LockError,
        ArtifactError,
        OSError,
    ) as problem:
        error(str(problem))
        raise typer.Exit(1) from problem
    info(f"wrote {manifest.name}")
    success("wrote SHA256SUMS")


def main(argv: list[str] | None = None) -> int:
    return run_app(app, argv, prog_name="-m scripts release manifest")
