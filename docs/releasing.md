# Releasing

Nothing publishes automatically. One workflow, **Runtime Build**, builds the runtime. You dispatch it by hand. The `candidate` channel builds disposable artifacts. The `release` channel publishes both lanes under one tag and creates only a draft.

A build is promotable only after source and patch checks, a clean build, archive validation, complete corresponding source and licenses, and the manual compatibility checks.

Before a release, move the upstream pins with `just pins update`. See [updating pins](updating-pins.md).

## Lanes

| Lane               | Target           | Runner     | Tag      |
| ------------------ | ---------------- | ---------- | -------- |
| x86_64 (Rosetta 2) | `rosetta-x86_64` | `xcode-27` | `vX.Y.Z` |
| ARM64              | `native-arm64`   | `macos-26` | `vX.Y.Z` |

The client pins the release archive URL and SHA-256 in its `runtime.json`. There is no runtime update feed, no latest-release lookup, and no feed signing key. A runtime update needs a new client version.

## Workflow inputs

| Input           | Value                                                                                       |
| --------------- | ------------------------------------------------------------------------------------------- |
| `version`       | Bare SemVer, such as `1.0.0-rc1`. Do not add `+x86`, `+arm`, or a leading `v`.              |
| `channel`       | `candidate` (default) or `release`.                                                         |
| `target`        | `both` (default), `rosetta-x86_64`, or `native-arm64`.                                      |
| `force_rebuild` | `false` (default) or `true`. Rebuilds both lanes even when a lane matches the last release. |

The workflow has these jobs:

| Job            | Runs when                             | Purpose                                                                                                             |
| -------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `prepare`      | Always                                | Validates the inputs, compares per-lane input fingerprints against the newest published release, and selects lanes. |
| `build-x86_64` | x86_64 lane must be built             | Builds the x86_64 lane on `xcode-27`.                                                                               |
| `reuse-x86_64` | x86_64 lane is unchanged in `release` | Downloads, checksum-verifies, and re-stamps the unchanged x86_64 lane from the previous published release.          |
| `smoke-x86_64` | `build-x86_64` ran                    | Boots a prefix and creates a Direct3D 11 device from the built runtime on `macos-15` and `macos-26`.                |
| `build-arm64`  | ARM64 lane must be built              | Builds the ARM64 lane on `macos-26` in the `release-arm64` environment.                                             |
| `reuse-arm64`  | ARM64 lane is unchanged in `release`  | Downloads, checksum-verifies, and re-stamps the unchanged ARM64 lane from the previous published release.           |
| `smoke-arm64`  | `build-arm64` ran                     | Boots a fresh prefix, verifies both signed loaders and bundled components, and checks `x18` on `macos-26`.          |
| `combine`      | `release` channel                     | Verifies the lane outputs and writes one `provenance.json` and one `THIRD-PARTY-NOTICES.txt`.                       |
| `deltas`       | `release` channel                     | Writes delta archives from recent releases. Best effort: a failure does not block `publish`.                        |
| `recheck`      | `release` channel                     | Checks again that the tag and release do not exist before `publish`.                                                |
| `publish`      | `release` channel                     | Attests the assets, creates the tag, and creates the draft release.                                                 |

Every lane job has read-only permissions and uploads its output as the artifact `runtime-<target>`. The artifact keeps for 3 days. The `release-arm64` environment and its secret reach only the `build-arm64` job.

## Candidate

1. Dispatch **Runtime Build** with `channel` set to `candidate`. Enter a prerelease version, such as `1.0.0-rc1`.
2. Set `target` to one lane to build only that lane. Set it to `both` to build both lanes.
3. Download the artifact `runtime-<target>` from the workflow run.

A candidate creates no tag and no release. The x86_64 lane runs from any branch.

## Release

1. Make sure the protected default branch is clean. Dispatch **Runtime Build** from the default branch. Set `channel` to `release` and `target` to `both`. A release of one lane is not possible. Do not create a tag first.
   Both lanes share one tag, `v1.0.0`. The asset names carry the architecture.
2. The `prepare` job checks that the tag and GitHub Release do not exist. It also compares each lane's `laneInputSha256` against the newest eligible published release's `provenance.json` (stable releases reuse only from stable releases; prereleases may reuse from stable releases or prereleases). When a lane matches and `force_rebuild` is `false`, its `reuse-<arch>` job downloads and verifies the prior lane's archives against `SHA256SUMS` and re-stamps the provenance fragment with `reusedFrom`. Otherwise, the lane builds and runs its smoke tests. A failed build creates no tag and no release.
3. After the clean-build, `releaseEligible`, checksum, provenance, notice, and corresponding-source gates pass, the `combine` job writes the release assets. The `publish` job downloads them. It is the only job with write permission. It re-checks the tag and release and attests the assets. It then creates the tag and one draft release at the built SHA, non-latest and unpublished.
4. Inspect and test those exact assets. Never substitute a local rebuild. Publish the unchanged draft only after the source, notice, and manual compatibility review.
5. The runtime archive, corresponding source archive, and lock form one immutable versioned contract. The lock carries the runtime features for each lane. Update consumer pins only after publication.
6. A failed retry cannot reuse a version after a tag or release exists. Corrections receive a new version. Consumers roll back by restoring the previous immutable artifact URL and checksum.

## ARM64 lane

The ARM64 lane ships an external Wine tree and builds DXMT, KosmicKrisp (Mesa), and `stepministrator.exe` in the workflow. The catalog URL is the only secret. Store it as the repository secret `ARM64_RUNTIME_CATALOG_URL`. The `release-arm64` environment scopes the `build-arm64` job; restrict it to `main`, `release/*`, and `version-*`. Candidates of this lane also use that environment, so dispatch them from an allowed branch.

`shared.toolchain.llvmMingw` in `runtime.lock.json` pins the llvm-mingw release URL and SHA-256. The repository variables `LLVM_MINGW_URL` and `LLVM_MINGW_SHA256` apply only when the lock has no pin. They are public build inputs, not secrets.

1. To use a newer catalog release, run `just pins update --only wine-arm64` and commit the lock. Then dispatch **Runtime Build** as described above.
2. The workflow fetches the release that the lock pins, verifies its SHA-256, and extracts it. A SHA-256 change under the same id fails the build until you re-pin. The catalog and archive URLs never appear in output, assets, or provenance.
3. `scripts/lanes/arm64_dxmt.py` builds DXMT from `lanes.native-arm64.sources.dxmt` for ARM64EC with `MACOSX_DEPLOYMENT_TARGET=26.5`. It needs the fetched Wine artifact, so the lane fetches Wine first.
4. `scripts/lanes/arm64_stepministrator.py` compiles `helpers/stepministrator/stepministrator.c` with `aarch64-w64-mingw32-clang` as a native AArch64 GUI PE32+ executable.
5. `scripts/lanes/arm64_mesa.py` builds Mesa KosmicKrisp in two stages: a cacheable host `mesa_clc` stage and a portable `libvulkan_kosmickrisp.dylib` target stage at `MACOSX_DEPLOYMENT_TARGET=26.5`.
6. `scripts/lanes/arm64_assemble.py` repacks the client tree as `Libraries/Wine`, `Libraries/DXMT`, `Licenses/`, and `NOTICE.md`. It renames the signed loader bundle to `Arknights.app` and duplicates it verbatim as `Arknights Endfield.app`. Both keep their Developer ID signature.
7. `just build native-arm64 0.9.0 release` validates the tree and runs the release gates. The gate requires `inheritedMachOAboveTarget` to be `0`. Check the validation report before you publish.
8. The release is normal, not a prerelease. Its notes name the selected catalog release.
9. The release assets are, for each lane, the runtime archive, the runtime manifest, the inventory, and the corresponding source archive. The runtime archive is `.tar.xz` with one `Runtime/` root (archive schema 3). Delta archives are described in [Deltas](#deltas). The release also has `provenance.json`, `THIRD-PARTY-NOTICES.txt`, and one `SHA256SUMS` for all assets. [The runtime format](runtime-format.md) lists the exact names. The ARM64 source archive contains `wine-build-new`, `patches/kosmickrisp`, `helpers`, `runtime.lock.json`, and `docs/arm/README.md`.
10. Inspect and test those exact assets. Publish the unchanged draft only after the source, notice, and manual compatibility review.

The release notes and `provenance.json` credit `https://github.com/riverfog7/wine-build-new`. The release notes name the selected catalog release. `provenance.json` records its id, SHA-256, and size under the `native-arm64` entry's `wine.artifact` field. The ARM runtime archive and corresponding source archive form one immutable versioned contract. The client pins the archive URL and SHA-256.

## Deltas

The `deltas` job writes delta archives for the `release` channel. A delta turns an installed runtime of an earlier release into the new one.

1. The job takes the three newest published releases before the new one. Drafts and prereleases never serve as sources.
2. It downloads each source runtime archive and checks it against `SHA256SUMS`. Releases before archive schema 3 use the old asset names and a `.sha256` file; the job falls back to those.
3. It applies each delta again and compares the result with the new runtime tree. A delta that does not match is removed.
4. A failed source logs a warning and is skipped. The release still publishes its full archives.
5. The same job then writes `runtime-<arch>.json` for each lane, with the deltas that exist, and `SHA256SUMS`. The `publish` job needs this job to succeed.

The asset names are `runtime-<arch>-from-<from>.delta.tar.xz`. The format is in [the runtime format](runtime-format.md). To build deltas locally, run `just deltas <version> <directory>` with an authenticated `gh`. The directory must hold the combined release.

## Verify build provenance

The `publish` job creates a build provenance attestation for every release asset. The attestation links each asset to this repository, the workflow, and the built commit.

1. Download a release asset, for example `runtime-x86_64.tar.xz`.
2. Install the GitHub CLI.
3. Run `gh attestation verify runtime-x86_64.tar.xz --repo LuMiSxh/Arknights-MacOS-Runtime`.
4. Trust the asset only if the command succeeds.

The `provenance.json` asset merges one fragment per lane. Each fragment records the build commit, the resolved runtime lock (including `laneInputSha256`), the validation report, the Wine, DXMT, and Mesa repository and commit, the archive hashes, and the build toolchain. The toolchain lists the Homebrew packages, Xcode, and macOS SDK of the build host. The build does not pin these tools.
