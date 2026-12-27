# SPDX-License-Identifier: MPL-2.0

import json
import shutil
import tomllib
from pathlib import Path

import pytest

from scripts.lib.artifact import CHECKSUMS_NAME, sha256, write_checksums
from scripts.release.fingerprint import lane_fingerprint
from scripts.release.manifest import ManifestError, finalize
from scripts.release.reuse import (
    fetch_reused_lane,
    plan_lanes,
    select_candidate_release,
)
from scripts.tests.lock_fixture import lock_text, synthetic_lock


def _write_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    lock = synthetic_lock([])
    lock_path = root / "runtime.lock.toml"
    lock_path.write_text(lock_text(lock), encoding="utf-8")
    for relative, content in {
        "scripts/build_common.py": 'NIX_PACKAGES = ("freetype",)\n',
        "scripts/lanes/x86_64.py": "x86 = 1\n",
        "scripts/lanes/arm64_dxmt.py": "dxmt = 1\n",
        "LICENSES/Wine-LGPL-2.1.txt": "wine\n",
        "LICENSES/DXMT-LGPL-2.1.txt": "dxmt\n",
        "LICENSES/runtime/Apache-2.0.txt": "apache\n",
        "LICENSES/runtime/MIT.txt": "mit\n",
    }.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    index = {
        "nixpkgs": {"commit": lock["shared"]["nixpkgs"]["commit"]},
        "components": [
            {
                "name": "Wine",
                "version": "11.17",
                "spdx": "LGPL-2.1-or-later",
                "source": f"https://github.com/example/wine/commit/{'a' * 40}",
                "status": "verified",
                "files": ["Wine-LGPL-2.1.txt"],
                "targets": ["rosetta-x86_64", "native-arm64"],
            },
            {
                "name": "Wine (upstream)",
                "version": "11.18",
                "spdx": "LGPL-2.1-or-later",
                "source": f"https://github.com/example/wine/commit/{'2' * 40}",
                "status": "verified",
                "files": ["Wine-LGPL-2.1.txt"],
                "targets": ["native-arm64"],
            },
            {
                "name": "DXMT",
                "version": "0.80",
                "spdx": "LGPL-2.1-or-later",
                "source": f"https://github.com/example/dxmt/commit/{'b' * 40}",
                "status": "verified",
                "files": ["DXMT-LGPL-2.1.txt"],
                "targets": ["rosetta-x86_64", "native-arm64"],
            },
            {
                "name": "MoltenVK",
                "version": "1.2",
                "spdx": "Apache-2.0",
                "source": "https://github.com/example/moltenvk",
                "status": "verified",
                "files": ["runtime/Apache-2.0.txt"],
                "targets": ["rosetta-x86_64"],
            },
            {
                "name": "FEX",
                "version": "2610",
                "spdx": "MIT",
                "source": "https://github.com/example/fex",
                "status": "verified",
                "files": ["runtime/MIT.txt"],
                "targets": ["native-arm64"],
            },
            {
                "name": "freetype",
                "version": "2.13",
                "spdx": "MIT",
                "source": "https://example.org/freetype",
                "status": "verified",
                "files": ["runtime/MIT.txt"],
                "nixPackages": ["freetype"],
                "targets": ["rosetta-x86_64"],
            },
        ],
    }
    (root / "LICENSES" / "index.toml").write_text(lock_text(index), encoding="utf-8")
    return lock_path


def _write_prior_release(
    release_dir: Path,
    repo_root: Path,
    *,
    x86_fp: str,
    arm_fp: str,
) -> None:
    release_dir.mkdir(parents=True, exist_ok=True)
    lock = tomllib.loads((repo_root / "runtime.lock.toml").read_text(encoding="utf-8"))
    runtimes = []
    for target, arch, fp in (
        ("rosetta-x86_64", "x86_64", x86_fp),
        ("native-arm64", "arm64", arm_fp),
    ):
        runtime = release_dir / f"runtime-{arch}.tar.xz"
        source = release_dir / f"source-{arch}.tar.xz"
        inventory = release_dir / f"inventory-{arch}.tsv"
        runtime.write_bytes(f"runtime-{arch}".encode())
        source.write_bytes(f"source-{arch}".encode())
        inventory.write_text("component\trole\tsource\n", encoding="utf-8")
        lane = lock["lanes"][target]
        runtimes.append(
            {
                "target": target,
                "arch": arch,
                "version": "1.0.4",
                "buildCommit": "7" * 40,
                "runtimeLock": {
                    "path": "runtime.lock.toml",
                    "sha256": "0" * 64,
                    "laneInputSha256": fp,
                },
                "wine": lane["sources"]["wine"],
                "dxmt": lane["sources"]["dxmt"],
                "runtimeArchive": {
                    "name": runtime.name,
                    "sha256": sha256(runtime),
                    "sizeBytes": runtime.stat().st_size,
                },
                "correspondingSourceArchive": {
                    "name": source.name,
                    "sha256": sha256(source),
                    "sizeBytes": source.stat().st_size,
                },
            }
        )
    (release_dir / "provenance.json").write_text(
        json.dumps({"schemaVersion": 2, "releaseTag": "v1.0.4", "runtimes": runtimes}),
        encoding="utf-8",
    )
    write_checksums(release_dir)


def test_lane_fingerprint_isolates_arm64_and_x86_64_changes(tmp_path):
    _write_repo(tmp_path)
    x86_before = lane_fingerprint(tmp_path, "rosetta-x86_64")
    arm_before = lane_fingerprint(tmp_path, "native-arm64")

    # Arm64-only change leaves x86_64 untouched.
    (tmp_path / "scripts/lanes/arm64_dxmt.py").write_text(
        "dxmt = 2\n", encoding="utf-8"
    )
    assert lane_fingerprint(tmp_path, "rosetta-x86_64") == x86_before
    assert lane_fingerprint(tmp_path, "native-arm64") != arm_before

    arm_after_arm_change = lane_fingerprint(tmp_path, "native-arm64")
    # Shared change invalidates both lanes.
    (tmp_path / "scripts/build_common.py").write_text(
        'NIX_PACKAGES = ("freetype",)\n# updated\n', encoding="utf-8"
    )
    assert lane_fingerprint(tmp_path, "rosetta-x86_64") != x86_before
    assert lane_fingerprint(tmp_path, "native-arm64") != arm_after_arm_change


def test_lane_fingerprint_ignores_comments_in_the_lock(tmp_path):
    lock_path = _write_repo(tmp_path)
    x86_before = lane_fingerprint(tmp_path, "rosetta-x86_64")
    arm_before = lane_fingerprint(tmp_path, "native-arm64")

    lock_path.write_text(
        "# Held until the next release.\n" + lock_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    assert lane_fingerprint(tmp_path, "rosetta-x86_64") == x86_before
    assert lane_fingerprint(tmp_path, "native-arm64") == arm_before


def test_select_candidate_release_allows_published_prereleases_and_skips_drafts():
    releases = [
        {
            "tagName": "v1.0.5-rc1",
            "isDraft": False,
            "isPrerelease": True,
            "publishedAt": "2026-12-07T10:00:00Z",
        },
        {
            "tagName": "v1.0.4",
            "isDraft": False,
            "isPrerelease": False,
            "publishedAt": "2026-12-01T10:00:00Z",
        },
        {
            "tagName": "v1.0.6",
            "isDraft": True,
            "isPrerelease": False,
            "publishedAt": "2026-12-08T10:00:00Z",
        },
    ]

    assert select_candidate_release(releases, "1.0.5") == "v1.0.5-rc1"
    assert select_candidate_release(releases, "1.0.5-rc2") == "v1.0.5-rc1"
    assert select_candidate_release(releases, "1.0.5-rc1") == "v1.0.4"


def test_plan_lanes_reuses_unchanged_lane_and_respects_force_rebuild(tmp_path):
    repo = tmp_path / "repo"
    _write_repo(repo)
    prior = tmp_path / "prior-v1.0.4"
    x86_fp = lane_fingerprint(repo, "rosetta-x86_64")
    _write_prior_release(prior, repo, x86_fp=x86_fp, arm_fp="stale" + "0" * 59)

    releases = [
        {
            "tagName": "v1.0.4",
            "isDraft": False,
            "isPrerelease": False,
            "publishedAt": "2026-12-01T10:00:00Z",
        }
    ]

    def fake_download(tag: str, patterns: list[str], destination: Path) -> None:
        assert tag == "v1.0.4"
        for name in patterns:
            shutil.copy2(prior / name, destination / name)

    plan = plan_lanes(
        repository_root=repo,
        version="1.0.5",
        get_releases=lambda: releases,
        download=fake_download,
    )
    assert plan.build_x86_64 is False
    assert plan.reuse_x86_64_from == "v1.0.4"
    assert plan.build_arm64 is True
    assert plan.reuse_arm64_from == ""

    forced = plan_lanes(
        repository_root=repo,
        version="1.0.5",
        force_rebuild=True,
        get_releases=lambda: releases,
        download=fake_download,
    )
    assert forced.build_x86_64 is True
    assert forced.reuse_x86_64_from == ""
    assert forced.build_arm64 is True


def test_fetch_reused_lane_verifies_checksums_and_allows_manifest_finalize(tmp_path):
    repo = tmp_path / "repo"
    lock_path = _write_repo(repo)
    prior = tmp_path / "prior-v1.0.4"
    x86_fp = lane_fingerprint(repo, "rosetta-x86_64")
    arm_fp = lane_fingerprint(repo, "native-arm64")
    _write_prior_release(prior, repo, x86_fp=x86_fp, arm_fp=arm_fp)

    def fake_download(tag: str, patterns: list[str], destination: Path) -> None:
        for name in patterns:
            shutil.copy2(prior / name, destination / name)

    fragments = []
    for target in ("rosetta-x86_64", "native-arm64"):
        fragment_path = fetch_reused_lane(
            repository_root=repo,
            from_tag="v1.0.4",
            target=target,
            version="1.0.5",
            output=tmp_path / target,
            download=fake_download,
        )
        fragments.append(json.loads(fragment_path.read_text(encoding="utf-8")))
    out = tmp_path / "rosetta-x86_64"
    fragment = fragments[0]
    assert fragment["version"] == "1.0.5"
    assert fragment["reusedFrom"] == "v1.0.4"
    assert (out / "THIRD-PARTY-NOTICES-x86_64.txt").is_file()

    # Manifest finalize accepts reused fragment whose laneInputSha256 matches even
    # though runtimeLock.sha256 came from the prior release.
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "provenance.json").write_text(
        json.dumps({"runtimes": fragments}), encoding="utf-8"
    )
    finalize(dist, lock_path)
    manifest = json.loads((dist / "runtime.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.0.5"

    # Mutating x86_64 inputs makes manifest finalize reject the reused fragment.
    (repo / "scripts/lanes/x86_64.py").write_text("x86 = 2\n", encoding="utf-8")
    with pytest.raises(ManifestError, match="fingerprint"):
        finalize(dist, lock_path)


def test_fetch_reused_lane_rejects_tampered_archive(tmp_path):
    repo = tmp_path / "repo"
    _write_repo(repo)
    prior = tmp_path / "prior-v1.0.4"
    x86_fp = lane_fingerprint(repo, "rosetta-x86_64")
    _write_prior_release(prior, repo, x86_fp=x86_fp, arm_fp="0" * 64)
    (prior / "runtime-x86_64.tar.xz").write_bytes(b"tampered")

    def fake_download(tag: str, patterns: list[str], destination: Path) -> None:
        for name in patterns:
            shutil.copy2(prior / name, destination / name)

    with pytest.raises(Exception, match=CHECKSUMS_NAME):
        fetch_reused_lane(
            repository_root=repo,
            from_tag="v1.0.4",
            target="rosetta-x86_64",
            version="1.0.5",
            output=tmp_path / "out",
            download=fake_download,
        )


@pytest.mark.parametrize(
    "relative",
    [
        "scripts/lock/model.py",
        "scripts/lock/parse.py",
        "scripts/lock/patches.py",
        "scripts/lock/sources.py",
    ],
)
def test_lane_fingerprint_covers_the_lock_readers(tmp_path, relative):
    _write_repo(tmp_path)
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("reader = 1\n", encoding="utf-8")
    x86_before = lane_fingerprint(tmp_path, "rosetta-x86_64")
    arm_before = lane_fingerprint(tmp_path, "native-arm64")

    path.write_text("reader = 2\n", encoding="utf-8")

    assert lane_fingerprint(tmp_path, "rosetta-x86_64") != x86_before
    assert lane_fingerprint(tmp_path, "native-arm64") != arm_before
