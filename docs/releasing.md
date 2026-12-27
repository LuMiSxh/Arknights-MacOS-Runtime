# Releasing

One workflow, **Runtime Build**, builds and publishes the runtime. You dispatch it by hand. Nothing publishes automatically. It releases both lanes under one tag and creates only a draft. [Testing](testing.md) lists the checks, and the [runtime format](runtime-format.md) defines the assets.

A build is promotable only after source and patch checks, a clean build, archive validation, the source archives and licenses, and the manual compatibility checks. The [redistribution inventory](legal/redistribution.md) lists the known source gaps.

## Lanes

| Lane | Target | Runner | Status |
| --- | --- | --- | --- |
| ARM64 | `native-arm64` | `macos-26` | Primary (macOS 26.5+) |
| x86_64 (Rosetta 2) | `rosetta-x86_64` | `xcode-27` | Maintenance-only (macOS 15 to 26.4). Reuse it unless a critical security or breakage fix changes its inputs. |

Both lanes share one tag, `vX.Y.Z`. The client repository stores the release asset `runtime.json`, which pins the archive URLs and SHA-256 values. There is no update feed or latest-release lookup, so a runtime update needs a new client version.

## Workflow inputs

| Input | Value |
| --- | --- |
| `version` | Bare SemVer, such as `1.0.0-rc1`. No `+x86`, `+arm`, or leading `v`. |
| `force_rebuild` | `false` (default) or `true`. Rebuilds both lanes even when a lane matches the last release. |

Every lane job has read-only permissions and uploads `runtime-<target>` for 3 days. Only the `publish` job has write permission.

## Release

1. Dispatch **Runtime Build** from the clean, protected default branch. A release always contains both lanes. Never create the tag first.
2. `prepare` checks that the tag and GitHub Release do not exist. It compares each lane's `laneInputSha256` against the newest eligible published release (stable or prerelease, never a draft).
3. A matching lane with `force_rebuild` `false` runs `reuse-<arch>`. That job downloads the prior archives, verifies them against `SHA256SUMS`, and re-stamps the provenance fragment with `reusedFrom`. Any other lane builds and runs its smoke job.
4. `smoke-x86_64` boots a prefix and creates a Direct3D 11 device on `macos-15` and `macos-26`. `smoke-arm64` boots a fresh prefix, checks the loader entitlement and `x18`, and runs on `macos-26`.
5. `deltas-x86_64` and `deltas-arm64` write the delta archives (see [Deltas](#deltas)).
6. `combine` runs after the clean-build, `releaseEligible`, checksum, provenance, notice, and corresponding-source gates pass. It writes `provenance.json`, `THIRD-PARTY-NOTICES.txt`, `runtime.json`, and `SHA256SUMS`. `recheck` then confirms again that the tag and release do not exist.
7. `publish` attests the assets, creates the tag, and creates one draft release at the built SHA. The release is non-latest and unpublished.
8. Inspect and test those exact assets. Never substitute a local rebuild. Publish the unchanged draft only after the source, notice, and manual compatibility review.
9. Update consumer pins only after publication.

A failed build creates no tag and no release. A version never gets reused after a tag or release exists. Corrections receive a new version. Consumers roll back by restoring the previous artifact URL and checksum.

## ARM64 setup

- The repository secret `ARM64_RUNTIME_CATALOG_URL` holds the catalog URL. The `release-arm64` environment scopes it to the `build-arm64` job. Restrict that environment to `main`, `release/*`, and `version-*`.
- `shared.toolchain.llvmMingw` in `runtime.lock.toml` pins llvm-mingw.
- The lane fetches the pinned catalog release, builds DXMT, repacks the tree, and applies the binary patches. See [the ARM64 lane](arm/README.md).
- The release gate requires `inheritedMachOAboveTarget` to be `0`. Check the validation report before you publish.
- The release notes and `provenance.json` credit [wine-build-new](https://github.com/riverfog7/wine-build-new). `provenance.json` records the catalog id, SHA-256, and size in the `wine.artifact` field of the `native-arm64` entry.
- The ARM64 source archive contains `wine-build-new`, `patches/dxmt`, `runtime.lock.toml`, and `docs/arm/README.md`.

## Deltas

A delta turns an installed runtime of an earlier release into the new one. The `deltas-x86_64` and `deltas-arm64` jobs write the delta archives.

1. The job takes the three newest published releases before the new one. Drafts and prereleases never serve as sources.
2. It downloads each source `runtime-<arch>.tar.xz` and checks it against `SHA256SUMS`.
3. It applies each delta again and compares the result with the new runtime tree. It removes a delta that does not match.
4. A failed source logs a warning and is skipped. The release still publishes its full archives.
5. The `combine` job then writes one `runtime.json` for both lanes, with the deltas that exist, and `SHA256SUMS`. `publish` needs `combine` to succeed.

To build deltas locally, run `just deltas <version> <directory>` with an authenticated `gh`. The directory must hold the combined release.

## Verify build provenance

`publish` attests every release asset against this repository, the workflow, and the built commit.

1. Download an asset, such as `runtime-x86_64.tar.xz`.
2. Run `gh attestation verify runtime-x86_64.tar.xz --repo LuMiSxh/Arknights-MacOS-Runtime`.
3. Trust the asset only when the command succeeds.

`provenance.json` merges one fragment per lane. Each fragment records the build commit, the resolved runtime lock (including `laneInputSha256`), the validation report, the Wine and DXMT repositories and commits, the archive hashes, and the build toolchain. The toolchain lists the Homebrew packages, Xcode, and macOS SDK of the build host. The build does not pin them.
