# Native ARM64 lane

The `native-arm64` lane ships a native ARM64 Wine runtime for macOS 26.5 or newer. It is the default lane there, and ACE compatibility is verified on it. The Wine payload is built outside this repository in [wine-build-new](https://github.com/riverfog7/wine-build-new). This repository builds DXMT, repacks the client tree, validates it, and creates the draft release. See [architecture](../architecture.md#lanes) for the lane overview and [releasing](../releasing.md#arm64-setup) for workflow setup.

Wine needs the custom `x18` register ABI that macOS 26.5 added ([wine-devel announcement](https://list.winehq.org/hyperkitty/list/wine-devel@list.winehq.org/thread/CKG5CEN2BE5VRXZ7O7NX4YUSBH3247WH/)). On `macos-15` Wine fails with `failed to map the shared user data`. The `smoke-arm64` job checks the ABI on `macos-26`.

## Catalog and pin

The lock pins one catalog release in `lanes.native-arm64.artifact` of [`runtime.lock.json`](../../runtime.lock.json). The build never writes the lock.

- The fetch reads the catalog URL from `ARM64_RUNTIME_CATALOG_URL`. It verifies the archive against the SHA-256 of the lock. The catalog digest and size are advisory.
- A missing pinned release, or an archive that differs from the lock, fails the fetch. The catalog sometimes rebuilds a release under the same id. Review the new archive, then run `just pins update --only wine-arm64` ([pin rules](../updating-pins.md#pin-rules)).
- The catalog and archive URLs never appear in output, assets, or provenance.
- `uv run --locked --no-dev -m scripts lock prepare --target native-arm64` refuses the full target. `--component dxmt` clones and patches DXMT.

## Shipped artifact

| Field | Value |
| --- | --- |
| Wine source | Upstream Wine, commit and version in `lanes.native-arm64.sources.wine` |
| Minimum macOS | 26.5 |
| Builder | [wine-build-new](https://github.com/riverfog7/wine-build-new) |

The external archive has this layout:

```text
wine/                       # lowercase
  bin/wine -> ../lib/wine/aarch64-unix/Arknights.app/...
  bin/wineserver
  lib/wine/aarch64-unix/
  lib/wine/aarch64-windows/
  lib/wine/i386-windows/
  share/licenses/           # Wine ARM64EC, FEX, DXMT, DXVK
```

`scripts/lanes/arm64_assemble.py` repacks it as `Libraries/Wine`, `Libraries/DXMT`, `Licenses/`, and `NOTICE.md`:

- It adds `Wine/bin/wine64` and `Wine/bin/Arknights`, which the external archive lacks.
- It renames the signed `wine.app` loader bundle to `Arknights.app`, so the Dock shows the game name. It repoints every symlink that named the old bundle.
- It replaces `winemetal.so`, `winemetal.dll`, and the builtin `d3d10core.dll`, `d3d11.dll`, and `dxgi.dll` with the locally built DXMT. The bundled `winemetal.so` targets a newer macOS SDK than the 26.5 floor.
- It stages the native-loader DXMT copies under `DXMT/x64/`, outside the signed bundle.
- It applies `artifact.binaryPatches` from the lock. Each patch checks the file hash before and after, and a mismatch fails the lane.

`provenance-arm64.json` records the build commit, the resolved `runtimeLock`, the validation report, the catalog id, SHA-256, and size under `wine.artifact`, and the pinned `dxmt` source. `just combine` merges it into `provenance.json`.

## DXMT

The release workflow builds DXMT from `lanes.native-arm64.sources.dxmt` with `MACOSX_DEPLOYMENT_TARGET=26.5`. It applies the DXMT patches that the lock lists for `native-arm64`. `scripts/lanes/arm64_dxmt.py` also builds a minimal Wine tree from `lanes.native-arm64.sources.wine` for the import libraries. That tree is a build dependency and never ships. The macOS driver `winemac.so` comes from the external tree.

## Entitlements and window chrome

The `Arknights.app` loader is Developer ID signed by team `QNY65H4MK6`, identifier `com.riverfog7.wine`, with a distribution profile.

> [!CAUTION]
> Never re-sign, relink, or replace the loader. Ad-hoc sign only wrapper-added unsigned files. The release workflow signs the locally built `winemetal.so`.

- The signature covers the bundle contents, not its folder name. Files outside the bundle do not invalidate it.
- `com.apple.developer.cross-architecture-support` enables the custom `x18` ABI on macOS 26.5 and newer, so the loader can use the low 4 GB layout without relocating the shared page. `com.apple.developer.cross-architecture-support-unmanaged` is the free-account variant.
- Apple grants these entitlements only to approved signing identities. A profile binds one team, one App ID, and the Macs in the profile.
- The window server selects the window design from the `LC_BUILD_VERSION` of the main executable, and the entitlement does not change it. The loader therefore shows the legacy window chrome.
- Never add a chrome bridge to the client. `UIDesignRequiresCompatibility=NO`, interposing `dyld_get_program_sdk_version`, and `_appearancePreferringSolarium` leave the frame unchanged.

## Patches and sources

- The [patch export](../../wine-build-new/README.md) holds the Wine and FEX patches for this lane.
- Patches ported from [MetalSharp-Wine](https://github.com/metalsharp/MetalSharp-Wine) keep the original commit message and source link. Its Wine changes are LGPL-2.1-or-later. Its build scripts and documentation are AGPL-3.0, so never copy them.
- No public signed loader exists. This repository cannot reproduce or redistribute a reference loader, and the workflow never re-signs the selected artifact.
