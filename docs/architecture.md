# Architecture

This repository builds the Wine and DXMT runtime that Arknights Client installs. This page describes the build model and the lock. [Releasing](releasing.md) covers promotion. [Runtime format](runtime-format.md) covers the archive.

## Builds

- A candidate build is an overlay build. It verifies and extracts the pinned base archive, rebuilds only the patched Wine and DXMT components from their pinned commits, and replaces the matching files. Unchanged base components keep their upstream provenance and deployment target.
- A release build is clean. It starts from an empty `Libraries/` directory, installs Wine and DXMT from fresh builds, and takes MoltenVK from the pinned base archive.
- Release validation requires a clean build of every component. Overlay candidates are never release-eligible.

```text
runtime.lock.toml -> verified source checkouts -> ordered patches
                  -> component builds -> overlay or clean tree
                  -> structural report -> artifact
```

Both lanes write archive schema 3. The archive has one top-level `Runtime/` directory, the installed root. Staging keeps `Libraries/Wine` and `Libraries/DXMT` until packaging. The [runtime format](runtime-format.md) defines the layout.

## Clean x86_64 build

- Wine uses `--enable-archs=x86_64`. The tree has no `lib/wine/i386-windows` and no `DXMT/x32`.
- Wine uses `--without-gstreamer --without-ffmpeg`. The x86_64 tree has no GStreamer plugins, FFmpeg, or codec libraries. The `native-arm64` tree has them. See the [redistribution inventory](legal/redistribution.md).
- The build derives the bundled library closure from the Mach-O references of the Wine unix modules.
- `bin/wine64`, `bin/wine`, and `bin/wineloader` are symlinks to `lib/wine/x86_64-unix/wine`. `Arknights` points at `wine64`.
- `validate_runtime.py --require-64-bit-only` rejects the removed payloads in clean builds.

## Lanes

| Lane | Wine | Minimum macOS |
| --- | --- | --- |
| `rosetta-x86_64` | WineCX under Rosetta 2, built here | 15.0 |
| `native-arm64` | Native ARM64 Wine with FEX for x86_64 programs and DXMT ARM64EC for Direct3D 10 and 11, built in [wine-build-new](https://github.com/riverfog7/wine-build-new) | 26.5 |

This repository builds DXMT for `native-arm64`, repacks the external tree, and validates it. The lane needs macOS 26.5 because earlier releases lack the custom `x18` register ABI. It is the default on macOS 26.5 and newer. `rosetta-x86_64` is maintenance-only for macOS 15 through 26.4. See [the ARM64 lane](arm/README.md).

## Runtime gates

Each patch parses only its own `LMISXH_AKMOCL_*` gate. The [Wine patch table](../patches/wine/README.md#gates) owns the gate rule and lists every gate. The launcher selects gates from the profile of the active client. The runtime never infers behavior from a publisher name.

## Runtime lock

`runtime.lock.toml` is the runtime lock. The package `scripts/lock/` loads and validates it. `just pins update` changes only the pin values, so comments and layout stay. `scripts/release/fingerprint.py` and `scripts/release/provenance.py` read the parsed document without the typed model, because they hash and record its values. A comment does not change a lane fingerprint. The file has four parts:

- `shared`: the llvm-mingw toolchain and the nixpkgs pin that every lane uses.
- `lanes`: one entry per lane, with its build mode, minimum macOS, pinned sources, and interface. A `build` lane pins a `base` archive. An `external` lane pins an `artifact`.
- `patches`: one entry per patch with its component, number, and the file path and SHA-256 for each lane that carries it.
- `export`: the inputs of the `wine-build-new/lock.json` export.

Interface paths are relative to the installed runtime root. `just pins export` regenerates the export, and `just check` fails when it is stale.
