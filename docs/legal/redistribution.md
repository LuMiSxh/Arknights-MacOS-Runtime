# Runtime redistribution inventory

This page lists each component in the runtime archive with its source, license evidence, and source obligation. The [patch registry](../patch-registry.md) covers patch provenance.

The clean x86_64 build starts with an empty `Libraries/` directory. It installs 64-bit Wine (without GStreamer or FFmpeg) and DXMT from the pinned patched sources, copies MoltenVK from the SHA-256-pinned base archive, and copies a library closure from the pinned nixpkgs revision. The x86_64 archive does not contain DXVK, Wine Mono, Wine Gecko, GStreamer plugins, FFmpeg or codec libraries, 32-bit payloads, or the product metadata of the base runtime.

The `native-arm64` lane repacks an external archive and replaces its Direct3D 10 and 11 modules with a local DXMT build. It does not use the base archive. Its archive contains GStreamer, FFmpeg, codec libraries, DXVK, Mesa, and 32-bit Windows modules. The [external build components](#external-build-components-of-native-arm64) section lists them.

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
- Nix library closure (x86_64 only): font, TLS, compression, and Unicode libraries copied beside Wine.
    - Source: <!-- pin:nixpkgs.link -->[`NixOS/nixpkgs@ac62194`](https://github.com/NixOS/nixpkgs/tree/ac62194c3917d5f474c1a844b6fd6da2db95077d)<!-- /pin -->
    - License: the clean build records the realised store outputs. Canonical GPL, LGPL, Apache, and MIT texts are in [`LICENSES/runtime/`](../../LICENSES/runtime/).
    - Obligation: keep the realised output inventory, the exact nixpkgs revision, the canonical texts, and the generated notices together in the release assets.

The direct Nix inputs are FreeType, GnuTLS, libpng, zlib, Brotli, bzip2, Nettle, libtasn1, libidn2, p11-kit, libunistring, GMP, and Vulkan-Headers. The build follows Mach-O references and records transitive libraries in the generated inventory.

> [!WARNING]
> The release does not contain the source of the Nix libraries.
> The `native-arm64` release does not contain the complete corresponding source of Wine and DXMT. Its source archive contains only the patches of this project, `runtime.lock.json`, and `docs/arm/README.md`. The external build applies further patches that the release does not contain.
> The `native-arm64` release does not contain the complete corresponding source of FFmpeg, GStreamer, x264, x265, or the other GPL and LGPL components of the external build. It also does not contain their build recipes and patches.
> The copyright and license inventory of the `native-arm64` components is not complete for code that is linked into another binary, such as the Rust crates of librsvg and the third-party code of FEX.

The Hardware Cursor patch filters one cursor asset basename during file-name resolution. It does not contain, redistribute, or modify game assets.

## Written offer

Some components in the runtime archive use the GNU GPL or the GNU LGPL. Anyone can ask for the complete corresponding source of these components. This offer is valid for three years after you download the archive. To ask, open a [Source code request](https://github.com/LuMiSxh/Arknights-MacOS-Client/issues/new?template=source-request.yml). Name the release, the archive, and the component. The `NOTICE.md` file of each archive contains this offer.

## External build components of `native-arm64`

The external build takes these components from MacPorts and from its own build recipes. The versions come from `share/wine-build/runtime-libraries.txt` in the archive. The licenses come from the upstream license files and the build recipes. This project did not compare them with the binaries, except for the FFmpeg license string and configure flags.

The source links name the upstream versions. They do not include the patches and build recipes of the external build. The release records of [wine-build-new](https://github.com/riverfog7/wine-build-new) name the version and checksum of this archive, but not the commit that built it.

The **Obligation** column has these values:

- **Source**: include the license text and the copyright notices. Supply the complete corresponding source.
- **Library source**: include the license text and the copyright notices. Supply the source of the library, and let the user replace the library.
- **Notice**: include the license text and the copyright notices.

FFmpeg is configured with `--enable-gpl` and without `--enable-nonfree`. Its libraries report GPL version 2 or later. GStreamer is built with the GPL plugins and declares `GPL-2.0-or-later`.

DXVK uses the Zlib License upstream. The external build applies a compatibility patch from [WoWSilicon](https://github.com/WoWSilicon/WoWSilicon) (tag `Preview3.3.0`), which is GPL-3.0, so the patched DXVK is under GPL-3.0.

| Component and version | Source | License | Obligation |
| --- | --- | --- | --- |
| FFmpeg 8.1.3 | [source](https://github.com/FFmpeg/FFmpeg/tree/n8.1.3) | `GPL-2.0-or-later` | Source |
| GStreamer 1.28.8 | [source](https://github.com/GStreamer/gstreamer/tree/1.28.8) | `GPL-2.0-or-later` | Source |
| x264 0.165.3222 | [source](https://code.videolan.org/videolan/x264/-/tree/b35605ace3ddf7c1a5d67a2eb553f034aef41d55) | `GPL-2.0-or-later` | Source |
| x265 4.2 | [source](https://www.videolan.org/developers/x265.html) | `GPL-2.0-or-later` | Source |
| Xvid 1.3.7 | [source](https://labs.xvid.com/) | `GPL-2.0-or-later` | Source |
| vid.stab 1.1.2 | [source](https://github.com/georgmartius/vid.stab/tree/v1.1.2) | `GPL-2.0-or-later` | Source |
| libmpeg2 0.5.1 | [source](https://libmpeg2.sourceforge.net/) | `GPL-2.0-or-later` | Source |
| a52dec 0.8.0 | [source](https://liba52.sourceforge.net/) | `GPL-2.0-or-later` | Source |
| zvbi 0.2.35 | [source](https://zapping.sourceforge.net/ZVBI) | `LGPL-2.0-or-later AND GPL-2.0-or-later` | Source |
| LAME 4.0 | [source](https://lame.sourceforge.io/) | `LGPL-2.0-or-later` | Library source |
| libbluray 1.3.4 | [source](https://www.videolan.org/developers/libbluray.html) | `LGPL-2.1-or-later` | Library source |
| soxr 0.1.3 | [source](https://sourceforge.net/projects/soxr/) | `LGPL-2.1-or-later` | Library source |
| libass 0.17.5 | [source](https://github.com/libass/libass/tree/0.17.5) | `ISC` | Notice |
| aom 3.15.1 | [source](https://aomedia.googlesource.com/aom/+/refs/tags/v3.15.1) | `BSD-2-Clause` | Notice |
| dav1d 1.5.4 | [source](https://code.videolan.org/videolan/dav1d/-/tree/1.5.4) | `BSD-2-Clause` | Notice |
| SVT-AV1 4.2.0 | [source](https://gitlab.com/AOMediaCodec/SVT-AV1/-/tree/v4.2.0) | `BSD-3-Clause-Clear AND BSD-2-Clause` | Notice |
| libvmaf 3.2.1 | [source](https://github.com/Netflix/vmaf/tree/v3.2.1) | `BSD-2-Clause-Patent` | Notice |
| libvpx 1.15.0 | [source](https://github.com/webmproject/libvpx/tree/v1.15.0) | `BSD-3-Clause` | Notice |
| OpenJPEG 2.5.4 | [source](https://github.com/uclouvain/openjpeg/tree/v2.5.4) | `BSD-2-Clause` | Notice |
| zimg 3.0.6 | [source](https://github.com/sekrit-twc/zimg/tree/release-3.0.6) | `WTFPL` | Notice |
| libmodplug 0.8.9.0 | [source](https://modplug-xmms.sourceforge.net/) | `LicenseRef-Public-Domain` | Notice |
| mpg123 1.33.7 | [source](https://www.mpg123.de/) | `LGPL-2.1-only` | Library source |
| FLAC (libFLAC) 1.5.0 | [source](https://github.com/xiph/flac/tree/1.5.0) | `BSD-3-Clause` | Notice |
| libogg 1.3.6 | [source](https://github.com/xiph/ogg/tree/v1.3.6) | `BSD-3-Clause` | Notice |
| libvorbis 1.3.7 | [source](https://github.com/xiph/vorbis/tree/v1.3.7) | `BSD-3-Clause` | Notice |
| libtheora 1.2.0 | [source](https://github.com/xiph/theora/tree/v1.2.0) | `BSD-3-Clause` | Notice |
| Opus 1.6.1 | [source](https://github.com/xiph/opus/tree/v1.6.1) | `BSD-3-Clause` | Notice |
| Speex 1.2.1 | [source](https://github.com/xiph/speex/tree/Speex-1.2.1) | `BSD-3-Clause` | Notice |
| WavPack 5.9.0 | [source](https://github.com/dbry/WavPack/tree/5.9.0) | `BSD-3-Clause` | Notice |
| libwebp 1.6.0 | [source](https://chromium.googlesource.com/webm/libwebp/+/refs/tags/v1.6.0) | `BSD-3-Clause` | Notice |
| Orc 0.4.44 | [source](https://gitlab.freedesktop.org/gstreamer/orc/-/tree/0.4.44) | `BSD-2-Clause AND BSD-3-Clause` | Notice |
| Little CMS 2.19.1 | [source](https://github.com/mm2/Little-CMS/tree/lcms2.19.1) | `MIT` | Notice |
| libjpeg-turbo 3.2.0 | [source](https://github.com/libjpeg-turbo/libjpeg-turbo/tree/3.2.0) | `IJG AND BSD-3-Clause AND Zlib` | Notice |
| libpng 1.6.59 | [source](https://github.com/pnggroup/libpng/tree/v1.6.59) | `libpng-2.0` | Notice |
| FreeType 2.15.0 | [source](https://freetype.org/) | `FTL OR GPL-2.0-only` | Notice |
| HarfBuzz 14.4.0 | [source](https://github.com/harfbuzz/harfbuzz/tree/14.4.0) | `MIT` | Notice |
| Graphite2 1.3.15 | [source](https://github.com/silnrsi/graphite/tree/1.3.15) | `LGPL-2.1-or-later OR MPL-2.0 OR GPL-2.0-or-later` | Library source |
| FriBidi 1.0.16 | [source](https://github.com/fribidi/fribidi/tree/v1.0.16) | `LGPL-2.1-or-later` | Library source |
| Fontconfig 2.18.3 | [source](https://gitlab.freedesktop.org/fontconfig/fontconfig/-/tree/2.18.3) | `HPND-sell-variant` | Notice |
| Expat 2.9.0 | [source](https://github.com/libexpat/libexpat) | `MIT` | Notice |
| libxml2 2.15.4 | [source](https://gitlab.gnome.org/GNOME/libxml2/-/tree/v2.15.4) | `MIT` | Notice |
| GLib 2.88.3 | [source](https://gitlab.gnome.org/GNOME/glib/-/tree/2.88.3) | `LGPL-2.1-or-later` | Library source |
| glib-networking 2.90.0 | [source](https://gitlab.gnome.org/GNOME/glib-networking/-/tree/2.90.0) | `LGPL-2.1-or-later` | Library source |
| libproxy 0.5.12 | [source](https://github.com/libproxy/libproxy/tree/0.5.12) | `LGPL-2.1-or-later` | Library source |
| PCRE2 10.48 | [source](https://github.com/PCRE2Project/pcre2/tree/pcre2-10.48) | `BSD-3-Clause WITH PCRE2-exception` | Notice |
| cairo 1.18.4 | [source](https://gitlab.freedesktop.org/cairo/cairo/-/tree/1.18.4) | `LGPL-2.1-only OR MPL-1.1` | Library source |
| pixman 0.46.0 | [source](https://gitlab.freedesktop.org/pixman/pixman/-/tree/pixman-0.46.0) | `MIT` | Notice |
| Pango 1.58.2 | [source](https://gitlab.gnome.org/GNOME/pango/-/tree/1.58.2) | `LGPL-2.0-or-later` | Library source |
| gdk-pixbuf 2.44.8 | [source](https://gitlab.gnome.org/GNOME/gdk-pixbuf/-/tree/2.44.8) | `LGPL-2.1-or-later` | Library source |
| librsvg 2.58.5 | [source](https://gitlab.gnome.org/GNOME/librsvg/-/tree/2.58.5) | `LGPL-2.1-or-later` (unverified) | Library source |
| ICU 78.3 | [source](https://github.com/unicode-org/icu/tree/release-78.3) | `Unicode-3.0` | Notice |
| SDL 2.32.10 | [source](https://github.com/libsdl-org/SDL/tree/release-2.32.10) | `Zlib` | Notice |
| D-Bus 1.16.2 | [source](https://gitlab.freedesktop.org/dbus/dbus/-/tree/dbus-1.16.2) | `AFL-2.1 OR GPL-2.0-or-later` | Library source |
| GnuTLS 3.8.13 | [source](https://gitlab.com/gnutls/gnutls/-/tree/3.8.13) | `LGPL-2.1-or-later` | Library source |
| Nettle 3.10.2 | [source](https://www.lysator.liu.se/~nisse/nettle/) | `GPL-2.0-or-later OR LGPL-3.0-or-later` | Library source |
| GMP 6.3.0 | [source](https://gmplib.org/) | `GPL-2.0-or-later OR LGPL-3.0-or-later` | Library source |
| libidn2 2.3.8 | [source](https://www.gnu.org/software/libidn/) | `(GPL-2.0-or-later OR LGPL-3.0-or-later) AND Unicode-DFS-2016` | Library source |
| libtasn1 4.21.0 | [source](https://www.gnu.org/software/libtasn1/) | `LGPL-2.1-or-later` | Library source |
| libunistring 1.5 | [source](https://www.gnu.org/software/libunistring/) | `GPL-2.0-or-later OR LGPL-3.0-or-later` | Library source |
| p11-kit 0.26.5 | [source](https://github.com/p11-glue/p11-kit/tree/0.26.5) | `BSD-3-Clause` | Notice |
| GNU gettext libintl 1.0 | [source](https://www.gnu.org/software/gettext/) | `LGPL-2.1-or-later` | Library source |
| GNU libiconv 1.19 | [source](https://www.gnu.org/software/libiconv/) | `LGPL-2.1-or-later` | Library source |
| libffi 3.4.8 | [source](https://github.com/libffi/libffi/tree/v3.4.8) | `MIT` | Notice |
| Brotli 1.2.1 | [source](https://github.com/google/brotli/tree/v1.2.1) | `MIT` | Notice |
| bzip2 1.0.8 | [source](https://sourceware.org/bzip2/) | `bzip2-1.0.6` | Notice |
| zlib 1.3.2 | [source](https://github.com/madler/zlib/tree/v1.3.2) | `Zlib` | Notice |
| Zstandard 1.5.7 | [source](https://github.com/facebook/zstd/tree/v1.5.7) | `BSD-3-Clause OR GPL-2.0-only` | Notice |
| XZ Utils (liblzma) 5.8.4 | [source](https://github.com/tukaani-project/xz/tree/v5.8.4) | `0BSD` | Notice |
| GNU libltdl 2.6.2 | [source](https://www.gnu.org/software/libtool/) | `LGPL-2.1-or-later WITH Libtool-exception` | Library source |
| unixODBC 2.3.14 | [source](https://www.unixodbc.org/) | `LGPL-2.1-or-later` | Library source |
| MIT Kerberos 1.22.2 | [source](https://web.mit.edu/kerberos/) | `MIT AND BSD-2-Clause AND BSD-3-Clause AND ISC AND OLDAP-2.8` | Notice |
| e2fsprogs libcom_err 1.47.4 | [source](https://github.com/tytso/e2fsprogs/tree/v1.47.4) | `LicenseRef-MIT-SIPB AND BSD-3-Clause` | Notice |
| OpenSSL (libcrypto) 3.6.5 | [source](https://github.com/openssl/openssl/tree/openssl-3.6.5) | `Apache-2.0` | Notice |
| libX11 1.8.12 | [source](https://gitlab.freedesktop.org/xorg/lib/libx11) | `X11 AND MIT` | Notice |
| libXau 1.0.12 | [source](https://gitlab.freedesktop.org/xorg/lib/libxau) | `X11` | Notice |
| libXdmcp 1.1.5 | [source](https://gitlab.freedesktop.org/xorg/lib/libxdmcp) | `X11` | Notice |
| libxcb 1.17.0 | [source](https://gitlab.freedesktop.org/xorg/lib/libxcb) | `X11` | Notice |
| Vulkan-Loader 1.4.363.0 | [source](https://github.com/KhronosGroup/Vulkan-Loader/tree/vulkan-sdk-1.4.363.0) | `Apache-2.0` | Notice |
| SPIRV-Tools 1.4.363.0 | [source](https://github.com/KhronosGroup/SPIRV-Tools/tree/vulkan-sdk-1.4.363.0) | `Apache-2.0` | Notice |
| Mesa (KosmicKrisp and Zink) 26.3.0-devel | [source](https://gitlab.freedesktop.org/mesa/mesa) | `MIT AND Apache-2.0 AND BSL-1.0 AND SGI-B-2.0` (unverified) | Notice |
| DXVK (d3d8 and d3d9) 3.2 | [source](https://github.com/doitsujin/dxvk/tree/v3.2) | `Zlib AND GPL-3.0-only` | Source |
| DXVK vendored dxbc-spirv and libdisplay-info 3.2 | [source](https://github.com/doitsujin/dxvk/tree/v3.2/subprojects) | `MIT` | Notice |
| DXMT NVAPI and NVNGX modules (external build) 0.1-f0f9000 | [source](https://github.com/3Shain/dxmt/tree/f0f9000034f5c67d20798784df0cf53d9db6976d) | `LGPL-2.1-or-later AND MIT` (unverified) | Library source |
| llvm-mingw runtime in the Windows modules 20260616 | [source](https://github.com/mstorsjo/llvm-mingw/releases/tag/20260616) | `Apache-2.0 WITH LLVM-exception AND ZPL-2.1 AND MIT` (unverified) | Notice |

The license files are in [`LICENSES/upstream/`](../../LICENSES/upstream/) and [`LICENSES/runtime/`](../../LICENSES/runtime/).

## License files in the archive

- `LICENSES/index.json` lists every component with its version, SPDX identifier, source, license files, optional notice, and status (`verified` or `unverified`). A component can name the targets that ship it.
- `scripts/release/licenses.py` validates the index against `runtime.lock.json`, the build script, and the generated inventory. Run `uv run --locked --no-dev -m scripts release licenses generate --check`.
- Each clean build puts `Licenses/` (with `index.json`) and `NOTICE.md` at the root of the runtime archive. The release check fails when the payload is missing. `native-arm64` lists Wine, DXMT, FEX, and the external build components, but not MoltenVK and not the Nix closure.
- The ARM64 archive keeps the upstream `share/licenses` directory of the external build as `Licenses/external/`.

## Generated release inventory

The clean build writes `inventory-<arch>.tsv`. Wine and DXMT map to their locked source identities, MoltenVK to the pinned base archive, and FEX to its locked target source. Each Nix library maps to its realised store output and the pinned nixpkgs revision. The x86_64 source archive, a separate draft asset, and the generated third-party notices include the inventory.
