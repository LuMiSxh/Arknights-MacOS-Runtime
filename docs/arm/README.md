# Native ARM64 runtime

The ARM64 lane builds a native ARM64 Wine runtime for macOS 26.5 or newer. It is the default lane on macOS 26.5 and newer, and ACE compatibility is verified on it. The x86_64 lane runs Wine under Rosetta 2 and remains in maintenance-only mode for macOS 15 through 26.4. The Wine payload is built outside this repository; this repository builds DXMT, repacks the client tree, validates it, and creates a draft release.

Wine needs the custom `x18` register ABI that macOS 26.5 added (Brendan Shanks, CodeWeavers, wine-devel, 2026-08-07: [thread](https://list.winehq.org/hyperkitty/list/wine-devel@list.winehq.org/thread/CKG5CEN2BE5VRXZ7O7NX4YUSBH3247WH/)). Probe run 45790461426 ran runtime v1.0.2 on GitHub-hosted `macos-26` (26.7.2, VM): `wineboot --init` exited 0, `cmd /c ver` printed `Microsoft Windows 10.0.19045`, and the logs had no `custom x18 ABI not available`. On `macos-15` (15.8.2), Wine failed earlier with `failed to map the shared user data`. The `smoke-arm64` release job repeats this check.

## Catalog and pin generation

The **Runtime Build** workflow reads the catalog URL from the repository secret `ARM64_RUNTIME_CATALOG_URL`. It fetches exactly the release that `lanes.native-arm64.artifact` in [`runtime.lock.json`](../../runtime.lock.json) pins. The build never writes the lock.

- The fetch verifies the downloaded archive against the lock's SHA-256. The catalog's own digest and size are advisory.
- A missing pinned release, or an archive that differs from the lock, fails the fetch.
- The catalog sometimes rebuilds a release under the same id. In that case, review the new archive and run `just pins update --only wine-arm64`.
- To move to a newer catalog release, run the same command. It downloads the archive, hashes the bytes, and writes that id and SHA-256 to the lock. Add `--release ID` to pin a named release instead of the newest one. It needs `ARM64_RUNTIME_CATALOG_URL` in the environment.

The catalog and archive URLs never appear in output, assets, or provenance.

The lock declares `native-arm64` with `build: external`. `uv run --locked --no-dev -m scripts lock prepare --target native-arm64` refuses the full target, while `--component dxmt` clones and patches DXMT.

## Shipped artifact

`lanes.native-arm64.artifact` in [`runtime.lock.json`](../../runtime.lock.json) pins the catalog release and its SHA-256.

| Field         | Value                                                                  |
| ------------- | ---------------------------------------------------------------------- |
| Wine source   | Upstream Wine 11.22, commit `9f8c4ae4d35c7ff4153267aba9618c026f5f5583` |
| Minimum macOS | 26.5                                                                   |
| Builder       | [wine-build-new](https://github.com/riverfog7/wine-build-new)          |

The artifact layout is:

```text
wine/                       # lowercase
  bin/wine -> ../lib/wine/aarch64-unix/Arknights.app/...
  bin/wineserver
  lib/wine/aarch64-unix/
  lib/wine/aarch64-windows/
  lib/wine/i386-windows/
  share/licenses/           # Wine ARM64EC, FEX, DXMT, DXVK
```

`provenance-arm64.json` records the build commit, the resolved `runtimeLock`, and the validation report. It records the selected catalog id, SHA-256, and size under `wine.artifact`, plus the pinned `dxmt` source. `just combine` merges this fragment into `provenance.json`.

The external archive has no `wine64` or `Arknights` link. Newer catalog releases (`alpha-5` and later) bundle builtin DXMT and `winemetal.so`, but their `winemetal.so` targets a newer macOS SDK than our 26.5 floor. `scripts/lanes/arm64_assemble.py` adds `Wine/bin/wine64` and `Wine/bin/Arknights`, replaces `winemetal.so`, `winemetal.dll`, and the builtin `d3d10core.dll`, `d3d11.dll`, and `dxgi.dll` modules with our locally built macOS 26.5 DXMT build, and stages the native-loader copies under `DXMT/x64/` outside the signed `Arknights.app` bundle. The wrapper renames riverfog's `wine.app` to `Arknights.app`. macOS labels the game process in the Dock with the bundle folder name, so the rename shows the game name instead of `wine`. The wrapper also repoints every symlink that named the old bundle.

## DXMT

The release workflow builds DXMT from `lanes.native-arm64.sources.dxmt` at commit <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin --> with `MACOSX_DEPLOYMENT_TARGET=26.5`. It applies the DXMT patches that the lock lists for `native-arm64`. It also builds a minimal Wine tree from `lanes.native-arm64.sources.wine` for the import libraries. That build tree is a build dependency and is never shipped. The macOS driver `winemac.so` comes from the external tree.

## Entitlements and window chrome

The `Arknights.app` loader, renamed from `wine.app`, is Developer ID signed by team `QNY65H4MK6`, identifier `com.riverfog7.wine`, with `com.apple.developer.cross-architecture-support` and a distribution profile. Adding files outside the bundle does not invalidate that signature. The wrapper keeps the loader byte-identical. The signature covers the bundle contents, not its folder name. Do not re-sign, relink, or replace the loader. Ad-hoc sign only wrapper-added unsigned files; the release workflow signs the locally built `winemetal.so`.

| Entitlement                                                | Effect                                                                                                                                                         |
| ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `com.apple.developer.cross-architecture-support`           | Cross-architecture support, including the custom `x18` ABI on macOS 26.5 and newer. The loader can use the low 4 GB layout without relocating the shared page. |
| `com.apple.developer.cross-architecture-support-unmanaged` | The free-account variant of the same capability.                                                                                                               |

Apple grants these entitlements only to approved signing identities. A profile binds one team, one App ID, and the Macs in the profile.

The window server selects the window design from the main executable's `LC_BUILD_VERSION`. The external loader keeps its signed build metadata. The loader's `com.apple.developer.cross-architecture-support` entitlement does not change the window design, so expect the legacy window chrome. In-process workarounds do not change the real frame: `UIDesignRequiresCompatibility=NO`, interposing `dyld_get_program_sdk_version`, and `_appearancePreferringSolarium` all leave the frame unchanged. The client has no chrome bridge. Do not add one.

## Patch export

The Arknights patches for the signed runtime live in [`wine-build-new/`](../../wine-build-new/). That export has its own layout, gate table, canonical copies, and workspace audit. Its [README](../../wine-build-new/README.md) and [provenance](../../wine-build-new/provenance.md) are the only copies. The export applies fifteen Wine patches and one paired FEX patch after the workspace's Wine 11.22 queue.

## Consumer contract

The client pins the archive URL and SHA-256 in its `runtime.json`. It decodes the embedded `RUNTIME.json`, reads `features`, and treats a missing feature as `false`. It selects the lane from `architecture`; `nativeArm64` and `aceCompat` are gone.

## Reference capture and sources

The component set comes from a read-only capture of the Yaagl ZZZ launcher on 2026-11-04. The capture identifies the sources and the shape of a working runtime. It is not a build input.

| Item                          | Value                                        |
| ----------------------------- | -------------------------------------------- |
| Capture date                  | 2026-11-04                                   |
| Host                          | Apple M4, macOS 27.2                         |
| Application support directory | `~/Library/Application Support/Yaagl ZZZ OS` |
| Installed Wine                | Wine 11.18, native ARM64                     |
| Installed DXMT                | ARM64EC build from the upstream DXMT CI      |
| Reference release             | `wine-11-18-arm64-v2`, 122178776 bytes       |

| Component             | Repository                                      | Reference                                         | Notes                                       |
| --------------------- | ----------------------------------------------- | ------------------------------------------------- | ------------------------------------------- |
| Upstream Wine 11.18   | `https://gitlab.winehq.org/wine/wine`           | Commit `7b3fff76fa5178f6ce0141b2c776afa2a822f101` | Shipped Wine payload.                       |
| FEX 2610              | `https://github.com/FEX-Emu/FEX`                | Commit `14c92681f4d62cf84d901460e0358de09c8847a7` | Reference only. The lane now pins FEX-2611. |
| DXMT                  | `https://github.com/3Shain/dxmt`                | Commit `647b0020ba5764e5593b12407afd76964fa11e20` | Built in the release workflow.              |
| Patch export          | `https://github.com/riverfog7/wine-build-new`   | Directory `patches/`                              | ARM64 changes that the external build uses. |
| Entitlement-free Wine | `https://github.com/metalsharp/MetalSharp-Wine` | Branch `main`                                     | Reference for the address-space work.       |

The reference loader carries `com.apple.developer.cross-architecture-support`; its signature belongs to the team that owns the profile and cannot be transplanted. Do not copy the reference loader into an artifact. The installed reference tree is patched and is not a build input.

## Limits and licenses

| Limit                              | Effect                                                              |
| ---------------------------------- | ------------------------------------------------------------------- |
| No public signed loader            | This repository cannot reproduce or redistribute the reference app. |
| The installed reference is patched | The reference tree is not a clean build.                            |
| The signed loader is external      | The workflow verifies the selected artifact and never re-signs it.  |

| Component                                  | License                                    |
| ------------------------------------------ | ------------------------------------------ |
| Wine and WineCX                            | LGPL-2.1-or-later                          |
| FEX                                        | MIT                                        |
| DXMT at the current pin                    | LGPL-2.1-or-later                          |
| MetalSharp Wine changes                    | LGPL-2.1-or-later, as stated by its README |
| MetalSharp build scripts and documentation | AGPL-3.0                                   |

Port only the Wine changes from MetalSharp-Wine and keep the original commit message and source link in each patch. Do not copy the build scripts, documentation, or packaging.
