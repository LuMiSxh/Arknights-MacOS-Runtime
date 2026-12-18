<div align="center">

<img src="https://raw.githubusercontent.com/LuMiSxh/Arknights-MacOS-Client/main/Resources/AppIcon.png" width="112" height="112" alt="Arknights Client app icon" />

# Arknights macOS Runtime

**Patch-gated WineCX and DXMT builds for [Arknights Client](https://github.com/LuMiSxh/Arknights-MacOS-Client).**

[![Release](https://img.shields.io/github/v/release/LuMiSxh/Arknights-MacOS-Runtime?style=flat-square&labelColor=23252a&color=477acc)](https://github.com/LuMiSxh/Arknights-MacOS-Runtime/releases)
[![macOS 15+](https://img.shields.io/badge/macOS-15%2B-477acc?style=flat-square&labelColor=23252a)](#baseline)
[![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-required-477acc?style=flat-square&labelColor=23252a)](#baseline)
[![MPL-2.0 license](https://img.shields.io/badge/license-MPL--2.0-477acc?style=flat-square&labelColor=23252a)](LICENSE)

</div>

This repository owns the WineCX, DXMT, dependency, and patch inputs of the runtime that [Arknights Client](https://github.com/LuMiSxh/Arknights-MacOS-Client) downloads. It builds the x86_64 runtime and republishes the external native ARM64 runtime.

> [!NOTE]
> This repository is not a launcher or game distribution. It contains no Arknights game files.

## Baseline

- The `rosetta-x86_64` lane uses dappermint runtime <!-- pin:base.version -->4.7.3<!-- /pin --> with WineCX <!-- pin:wine.version -->11.17<!-- /pin -->. It builds Wine and DXMT from patched source and takes MoltenVK from the pinned base archive.
- The `native-arm64` lane ships an external Wine tree from [wine-build-new](https://github.com/riverfog7/wine-build-new) and builds DXMT for ARM64EC. It requires macOS 26.5 or newer.
- Commits or SHA-256 hashes pin every input. The release provenance records the unpinned macOS host tools.
- [`runtime.lock.json`](runtime.lock.json) is the source of truth for pins, patch order, and deployment targets.

## Build

Requirements: macOS 15+, Xcode command-line tools, Git, uv, Just, Nix with `x86_64-darwin` support, Rosetta 2, and Homebrew `ccache`, `mingw-w64`, Meson, and Ninja.

```sh
just check
just prepare
just build
just verify
```

- `just prepare [lane]` clones the pinned sources and applies every patch in lock order.
- `just build [lane] [version]` builds a candidate runtime. `just build rosetta-x86_64 VERSION release` builds the clean release artifact.
- `just combine` merges the lane outputs into `.build/release/`.
- Outputs stay below `.build/`. No command installs Wine, creates a prefix, or launches a game.

The `native-arm64` lane also needs macOS 26+, Homebrew `llvm@15`, Meson, Ninja, Bison, Flex, and pkg-config. Run `just build native-arm64 VERSION release`. See [the ARM64 lane](docs/arm/README.md).

## Documentation

- [Architecture](docs/architecture.md): build model and lock.
- [Patches](patches/wine/README.md): patch table, numbering, and gates. The [DXMT patches](patches/dxmt/README.md) have their own table.
- [Patch registry](docs/patch-registry.md): behavior, checks, and removal conditions of each patch.
- [Native ARM64 lane](docs/arm/README.md) and [ARM64 patch export](wine-build-new/README.md).
- [Runtime format](docs/runtime-format.md): archive, manifest, and delta contract with the client.
- [Releasing](docs/releasing.md), [updating pins](docs/updating-pins.md), and [testing](docs/testing.md).
- [Redistribution](docs/legal/redistribution.md): component and license inventory.

## Reporting problems

Use the Runtime problem template in the [Arknights Client issue tracker](https://github.com/LuMiSxh/Arknights-MacOS-Client/issues/new?template=runtime-problem.yml). Include the client and runtime versions, Mac and macOS version, region, Wine-prefix history, runtime settings, and reproduction steps. Attach logs only on request.

## License

Original build tooling and documentation use the [Mozilla Public License 2.0](LICENSE). Modified Wine source keeps [LGPL-2.1-or-later](LICENSES/Wine-LGPL-2.1.txt). [`LICENSES/`](LICENSES/) holds the texts and notices of every shipped component. [Redistribution](docs/legal/redistribution.md) lists the licenses per component and explains how to validate the index.
