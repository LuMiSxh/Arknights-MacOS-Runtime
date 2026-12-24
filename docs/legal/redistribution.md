# Runtime redistribution inventory

This page lists each component in the runtime archive with its source, license evidence, and source obligation. The [patch registry](../patch-registry.md) covers patch provenance.

The clean x86_64 build starts with an empty `Libraries/` directory. It installs 64-bit Wine (without GStreamer or FFmpeg) and DXMT from the pinned patched sources, copies MoltenVK from the SHA-256-pinned base archive, and copies a library closure from the pinned nixpkgs revision. The `native-arm64` lane installs Wine, FEX, and DXMT from pinned sources and does not use the base archive. Neither lane ships DXVK, Wine Mono, Wine Gecko, GStreamer plugins, FFmpeg or codec libraries, 32-bit payloads, or the product metadata of the base runtime.

## Components

- WineCX / Wine: Windows compatibility runtime.
    - Source: <!-- pin:wine.link -->[`dappermint/winecx@a54b824`](https://github.com/dappermint/winecx/tree/a54b8240683e92bf4c15cb1ba6bf92a9539bd768)<!-- /pin -->
    - License: `LGPL-2.1-or-later`; [`LICENSES/Wine-LGPL-2.1.txt`](../../LICENSES/Wine-LGPL-2.1.txt)
    - Source for `native-arm64`: <!-- pin:wine-arm64.link -->[`wine/wine@9f8c4ae`](https://gitlab.winehq.org/wine/wine/-/tree/9f8c4ae4d35c7ff4153267aba9618c026f5f5583)<!-- /pin -->, version <!-- pin:wine-arm64.version -->11.22<!-- /pin -->, with the patches of this project and of the external build.
    - Obligation: ship complete corresponding source for the modified build and the LGPL materials.
- DXMT: D3D10 and D3D11 over Metal, plus the WineMetal bridge. Both lanes pin one commit.
    - Source: <!-- pin:dxmt.link -->[`3Shain/dxmt@0060b56`](https://github.com/3Shain/dxmt/tree/0060b56d03e841f345dd6c261342b43a8cf8ad4a)<!-- /pin -->
    - License: `LGPL-2.1-or-later` at the pinned commit, per its `LICENSE` file; [`LICENSES/DXMT-LGPL-2.1.txt`](../../LICENSES/DXMT-LGPL-2.1.txt). DXMT v0.80 and older releases use the MIT License; [`LICENSES/runtime/MIT-DXMT.txt`](../../LICENSES/runtime/MIT-DXMT.txt).
    - Vendored code ([notice](../../LICENSES/notices/dxmt-vendored.txt)): `libs/DXBCParser` is MIT. The DXVK-derived code is Zlib. `include/tl/generator.hpp` is CC0-1.0.
    - Headers ([notice](../../LICENSES/notices/dxmt-headers.txt)): `include/native/directx` (mingw-directx-headers) is `LGPL-2.1-or-later`, based on the upstream README and the WIDL-generated headers. The NVIDIA nvapi submodule is off by default and not in the release build.
    - Linked code: DXMT links LLVM 15 (Apache-2.0 WITH LLVM-exception) into `winemetal.so` ([notice](../../LICENSES/notices/llvm.txt)). The `-static` flag probably puts libstdc++, libgcc, and the mingw-w64 runtime into the DXMT DLLs. The binaries are not verified. The expected licenses are `ZPL-2.1`, `MIT` (winpthreads), and `GPL-3.0-or-later WITH GCC-exception-3.1` ([notice](../../LICENSES/notices/dxmt-toolchain.txt)).
    - Obligation: ship complete corresponding source for the modified build and the LGPL-2.1 text.
- FEX: x86_64 emulator for `native-arm64`.
    - Source: [`FEX-Emu/FEX@8f92e80d`](https://github.com/FEX-Emu/FEX/tree/8f92e80dccd043e5f9e2cec1be69f5168562eab9)
    - License: `MIT`; [`LICENSES/runtime/MIT.txt`](../../LICENSES/runtime/MIT.txt), [notice](../../LICENSES/notices/fex.txt)
    - Obligation: include the MIT license text and the copyright notice. The source archive also contains the FEX patch of this project.
- MoltenVK: Vulkan-to-Metal library, x86_64 only. This project does not build it.
    - Binary origin: the SHA-256-pinned base archive.
    - Upstream source recorded by the base archive provider: [`KhronosGroup/MoltenVK@db66022`](https://github.com/KhronosGroup/MoltenVK/tree/db66022459ffb663aa2b50f6b018bc2e124f5edf). This project did not build this commit.
    - License: `Apache-2.0`; [upstream license](https://github.com/KhronosGroup/MoltenVK/blob/db66022459ffb663aa2b50f6b018bc2e124f5edf/LICENSE)
    - Obligation: include the Apache license and notices, and keep the pinned source link in the inventory.
- Nix library closure: font, TLS, compression, and Unicode libraries copied beside Wine.
    - Source: <!-- pin:nixpkgs.link -->[`NixOS/nixpkgs@ac62194`](https://github.com/NixOS/nixpkgs/tree/ac62194c3917d5f474c1a844b6fd6da2db95077d)<!-- /pin -->
    - License: the clean build records the realised store outputs. Canonical GPL, LGPL, Apache, and MIT texts are in [`LICENSES/runtime/`](../../LICENSES/runtime/).
    - Obligation: keep the realised output inventory, the exact nixpkgs revision, the canonical texts, and the generated notices together in the release assets.

The direct Nix inputs are FreeType, GnuTLS, libpng, zlib, Brotli, bzip2, Nettle, libtasn1, libidn2, p11-kit, libunistring, GMP, and Vulkan-Headers. The build follows Mach-O references and records transitive libraries in the generated inventory.

> [!WARNING]
> The release does not yet offer the corresponding source of the Nix libraries.
> The `native-arm64` release does not yet offer the complete corresponding source of Wine and DXMT. Its source archive contains only the patches of this project, `runtime.lock.json`, and `docs/arm/README.md`. The external build applies further patches that the release does not contain.

The Hardware Cursor patch filters one cursor asset basename during file-name resolution. It does not contain, redistribute, or modify game assets.

## License files in the archive

- `LICENSES/index.json` lists every component with its version, SPDX identifier, source, license files, optional notice, and status (`verified` or `unverified`). A component can name the targets that ship it.
- `scripts/release/licenses.py` validates the index against `runtime.lock.json`, the build script, and the generated inventory. Run `uv run --locked --no-dev -m scripts release licenses generate --check`.
- Each clean build puts `Licenses/` (with `index.json`) and `NOTICE.md` at the root of the runtime archive. The release check fails when the payload is missing. `native-arm64` lists Wine, DXMT, FEX, and the Nix closure but not MoltenVK.
- The external ARM64 archive keeps its upstream `share/licenses` directory. The runtime release adds Wine, DXMT, FEX, and MoltenVK notices.

## Generated release inventory

The clean build writes `inventory-<arch>.tsv`. Wine and DXMT map to their locked source identities, MoltenVK to the pinned base archive, and FEX to its locked target source. Each Nix library maps to its realised store output and the pinned nixpkgs revision. The x86_64 source archive, a separate draft asset, and the generated third-party notices include the inventory.
