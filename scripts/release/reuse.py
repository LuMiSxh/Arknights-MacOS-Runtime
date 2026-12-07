# SPDX-License-Identifier: MPL-2.0

"""Plan and fetch unchanged runtime lanes from the newest published release.

During a release build, each lane compares its deterministic `laneInputSha256` against
the newest eligible published release's `provenance.json`. When a lane's inputs match,
`fetch` downloads and verifies its archives and inventory against `SHA256SUMS` and
re-stamps its provenance fragment for the new release version.
"""

import argparse
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.build_common import ROOT
from scripts.lanes import (
    inventory_name,
    notices_name,
    provenance_name,
    release_tag,
    runtime_archive_name,
    source_archive_name,
)
from scripts.lib.artifact import (
    CHECKSUMS_NAME,
    ArtifactError,
    sha256,
    verify_listed,
)
from scripts.lib.console import error, info, success, warning
from scripts.release.fingerprint import lane_fingerprint
from scripts.release.licenses import third_party_notices
from scripts.release.provenance import write_fragment
from scripts.release.verify import ReleaseValidationError, normalize_version

RELEASE_LIMIT = 100
TARGET_ARCH = {
    "rosetta-x86_64": "x86_64",
    "native-arm64": "arm64",
}


class ReuseError(ValueError):
    """A prior release lane cannot be inspected or safely reused."""


@dataclass(frozen=True)
class LanePlan:
    build_x86_64: bool
    build_arm64: bool
    reuse_x86_64_from: str
    reuse_arm64_from: str
    release_tag: str

    def as_outputs(self) -> dict[str, str]:
        return {
            "x86_64": "true" if self.build_x86_64 else "false",
            "arm64": "true" if self.build_arm64 else "false",
            "reuse_x86_64_from": self.reuse_x86_64_from,
            "reuse_arm64_from": self.reuse_arm64_from,
            "release_tag": self.release_tag,
        }


def _gh(*arguments: str) -> str:
    result = subprocess.run(
        ["gh", *arguments], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise ReuseError(f"gh failed: {result.stderr.strip()}")
    return result.stdout


def list_releases() -> list[dict[str, Any]]:
    """Return repository releases as reported by `gh release list`."""

    return json.loads(
        _gh(
            "release",
            "list",
            "--limit",
            str(RELEASE_LIMIT),
            "--json",
            "tagName,isDraft,isPrerelease,publishedAt",
        )
    )


def download_release_assets(
    tag: str, patterns: Sequence[str], destination: Path
) -> None:
    """Download exact release assets from `tag` into `destination`."""

    destination.mkdir(parents=True, exist_ok=True)
    command = ["release", "download", tag, "--dir", str(destination), "--clobber"]
    for pattern in patterns:
        command.extend(["--pattern", pattern])
    _gh(*command)


def select_candidate_release(
    releases: Sequence[Mapping[str, Any]],
    current_version: str,
) -> str | None:
    """Return the tag of the newest published release eligible as a reuse source.

    Stable releases reuse only from stable published releases. Prereleases may reuse
    from either published prereleases or stable releases. Drafts are never eligible.
    """

    current = release_tag(current_version)
    allow_prerelease = "-" in current_version
    candidates = [
        release
        for release in releases
        if release.get("publishedAt")
        and not release.get("isDraft")
        and (allow_prerelease or not release.get("isPrerelease"))
        and release.get("tagName") != current
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda release: datetime.fromisoformat(release["publishedAt"]),
        reverse=True,
    )
    return str(candidates[0]["tagName"])


def _fetch_verified_provenance(
    tag: str,
    download: Callable[[str, Sequence[str], Path], None],
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="reuse-plan-") as temporary:
        staging = Path(temporary)
        download(tag, (CHECKSUMS_NAME, "provenance.json"), staging)
        checksums = staging / CHECKSUMS_NAME
        provenance_path = staging / "provenance.json"
        if not checksums.is_file() or not provenance_path.is_file():
            raise ReuseError(f"{tag} is missing {CHECKSUMS_NAME} or provenance.json")
        verify_listed(provenance_path, checksums)
        document = json.loads(provenance_path.read_text(encoding="utf-8"))
        if not isinstance(document, dict) or not isinstance(
            document.get("runtimes"), list
        ):
            raise ReuseError(f"{tag} provenance.json has no runtimes list")
        return document


def _fragment_for_target(
    provenance: Mapping[str, Any], target: str
) -> dict[str, Any] | None:
    for entry in provenance.get("runtimes", []):
        if isinstance(entry, dict) and entry.get("target") == target:
            return entry
    return None


def plan_lanes(
    *,
    repository_root: Path,
    version: str,
    channel: str,
    target: str,
    force_rebuild: bool = False,
    get_releases: Callable[[], Sequence[Mapping[str, Any]]] = list_releases,
    download: Callable[[str, Sequence[str], Path], None] = download_release_assets,
) -> LanePlan:
    """Decide which lanes to build and which unchanged lanes to reuse."""

    if normalize_version(version) != version:
        raise ReuseError(f"version must be bare SemVer: {version!r}")
    if channel == "release" and target != "both":
        raise ReuseError("a release requires target=both")
    want_x86_64 = target in ("both", "rosetta-x86_64")
    want_arm64 = target in ("both", "native-arm64")
    tag = release_tag(version)

    if channel != "release" or force_rebuild:
        return LanePlan(
            build_x86_64=want_x86_64,
            build_arm64=want_arm64,
            reuse_x86_64_from="",
            reuse_arm64_from="",
            release_tag=tag,
        )

    prior_tag: str | None = None
    provenance: dict[str, Any] | None = None
    try:
        prior_tag = select_candidate_release(get_releases(), version)
        if prior_tag is not None:
            provenance = _fetch_verified_provenance(prior_tag, download)
    except (ReuseError, ArtifactError, OSError, ValueError) as problem:
        warning(f"lane reuse lookup failed ({problem}); rebuilding all lanes")
        prior_tag = None
        provenance = None

    def match_lane(lane_name: str, wanted: bool) -> tuple[bool, str]:
        if not wanted:
            return False, ""
        if prior_tag is None or provenance is None:
            return True, ""
        fragment = _fragment_for_target(provenance, lane_name)
        if fragment is None:
            return True, ""
        recorded = (fragment.get("runtimeLock") or {}).get("laneInputSha256")
        if not isinstance(recorded, str) or not recorded:
            return True, ""
        expected = lane_fingerprint(repository_root, lane_name)
        if recorded == expected:
            return False, prior_tag
        return True, ""

    build_x86_64, reuse_x86_64_from = match_lane("rosetta-x86_64", want_x86_64)
    build_arm64, reuse_arm64_from = match_lane("native-arm64", want_arm64)
    return LanePlan(
        build_x86_64=build_x86_64,
        build_arm64=build_arm64,
        reuse_x86_64_from=reuse_x86_64_from,
        reuse_arm64_from=reuse_arm64_from,
        release_tag=tag,
    )


def _verify_archive_record(path: Path, record: Any, label: str) -> None:
    if not isinstance(record, dict):
        raise ReuseError(f"fragment is missing {label}")
    if record.get("name") != path.name:
        raise ReuseError(
            f"{label} names {record.get('name')!r}, expected {path.name!r}"
        )
    if sha256(path) != record.get("sha256"):
        raise ReuseError(f"{path.name} SHA-256 does not match provenance")
    if path.stat().st_size != record.get("sizeBytes"):
        raise ReuseError(f"{path.name} size does not match provenance")


def fetch_reused_lane(
    *,
    repository_root: Path,
    from_tag: str,
    target: str,
    version: str,
    output: Path,
    download: Callable[[str, Sequence[str], Path], None] = download_release_assets,
) -> Path:
    """Download, verify, and re-stamp one unchanged lane from `from_tag`."""

    if target not in TARGET_ARCH:
        raise ReuseError(f"unknown target: {target!r}")
    if normalize_version(version) != version:
        raise ReuseError(f"version must be bare SemVer: {version!r}")
    arch = TARGET_ARCH[target]
    runtime_name = runtime_archive_name(arch)
    source_name = source_archive_name(arch)
    inv_name = inventory_name(arch)
    assets = (CHECKSUMS_NAME, "provenance.json", runtime_name, source_name, inv_name)

    with tempfile.TemporaryDirectory(prefix=f"reuse-{arch}-") as temporary:
        staging = Path(temporary)
        download(from_tag, assets, staging)
        checksums = staging / CHECKSUMS_NAME
        if not checksums.is_file():
            raise ReuseError(f"{from_tag} is missing {CHECKSUMS_NAME}")
        for filename in assets[1:]:
            path = staging / filename
            if not path.is_file():
                raise ReuseError(f"{from_tag} is missing {filename}")
            verify_listed(path, checksums)

        provenance = json.loads(
            (staging / "provenance.json").read_text(encoding="utf-8")
        )
        fragment = _fragment_for_target(provenance, target)
        if fragment is None:
            raise ReuseError(f"{from_tag} provenance has no entry for {target}")
        expected_fingerprint = lane_fingerprint(repository_root, target)
        recorded_fingerprint = (fragment.get("runtimeLock") or {}).get(
            "laneInputSha256"
        )
        if recorded_fingerprint != expected_fingerprint:
            raise ReuseError(
                f"{from_tag} {target} fingerprint {recorded_fingerprint!r} does not "
                f"match current inputs {expected_fingerprint!r}"
            )
        _verify_archive_record(
            staging / runtime_name, fragment.get("runtimeArchive"), "runtimeArchive"
        )
        _verify_archive_record(
            staging / source_name,
            fragment.get("correspondingSourceArchive"),
            "correspondingSourceArchive",
        )

        output.mkdir(parents=True, exist_ok=True)
        for filename in (runtime_name, source_name, inv_name):
            shutil.copy2(staging / filename, output / filename)

        notices = third_party_notices(repository_root, output / inv_name, target)
        (output / notices_name(arch)).write_text(notices, encoding="utf-8")

        restamped = dict(fragment)
        restamped["version"] = version
        restamped["reusedFrom"] = from_tag
        return write_fragment(output / provenance_name(arch), restamped)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="-m scripts release reuse", description=__doc__
    )
    commands = parser.add_subparsers(dest="command", required=True)

    plan_command = commands.add_parser(
        "plan", help="decide which lanes to build and which to reuse"
    )
    plan_command.add_argument("--version", required=True)
    plan_command.add_argument(
        "--channel", choices=("candidate", "release"), required=True
    )
    plan_command.add_argument(
        "--target", choices=("both", "rosetta-x86_64", "native-arm64"), required=True
    )
    plan_command.add_argument("--force-rebuild", action="store_true")
    plan_command.add_argument("--github-output", type=Path)

    fetch_command = commands.add_parser(
        "fetch", help="download and verify an unchanged lane from a prior release"
    )
    fetch_command.add_argument("--from-tag", required=True)
    fetch_command.add_argument("--target", choices=tuple(TARGET_ARCH), required=True)
    fetch_command.add_argument("--version", required=True)
    fetch_command.add_argument("--output", type=Path, required=True)

    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "plan":
            plan = plan_lanes(
                repository_root=ROOT,
                version=arguments.version,
                channel=arguments.channel,
                target=arguments.target,
                force_rebuild=arguments.force_rebuild,
            )
            outputs = plan.as_outputs()
            if arguments.github_output is not None:
                with arguments.github_output.open("a", encoding="utf-8") as handle:
                    for key, value in outputs.items():
                        handle.write(f"{key}={value}\n")
            print(json.dumps(outputs, indent=2))
            return 0

        fragment_path = fetch_reused_lane(
            repository_root=ROOT,
            from_tag=arguments.from_tag,
            target=arguments.target,
            version=arguments.version,
            output=arguments.output,
        )
        info(f"reused {arguments.target} from {arguments.from_tag}")
        success(f"wrote {fragment_path}")
        return 0
    except (
        ReuseError,
        ReleaseValidationError,
        ArtifactError,
        OSError,
        ValueError,
    ) as problem:
        error(str(problem))
        return 1
