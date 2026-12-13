# KosmicKrisp patch provenance

## Source pin

- Upstream: [Mesa](https://gitlab.freedesktop.org/mesa/mesa), driver `src/kosmickrisp`
- Mesa commit: `c47fac21994e67d5fce5da4f79627a3088e9a5b2` (`main`, "etnaviv/ml: convert output layout whenever pixels > 1 and channels > 1")
- Series head: `ddbb9a38db5c2afc4a693f4df33280b34a609055` (`kk-endfield-next`, 19 patches)
- Series tree: `4aa98d11644de974034ef0db961b3901ca44e5e9` (`kk-endfield-next^{tree}`)
- License: MIT, matching the SPDX headers of the modified files

`runtime.lock.json` pins this commit in `lanes.native-arm64.sources.mesa`, with the patch list
and the SHA-256 of each file. The `native-arm64` lane builds the driver from it. See
[README.md](README.md#apply-and-build).

## Authorship

Patches 0001 to 0011 are original runtime changes by the runtime maintainers. They are not
ported from another project. They come from the `kk-endfield` branch of a local Mesa clone and
were cherry-picked onto the new pin without conflicts as `ee21b300`, `db51001b`, `d311ef3a`,
`1f645e84`, `0981e35a`, `47e34e36`, `5371d371`, `3b045a4a`, `5b4d81b6`, `00f84a8b`, and
`fe2b81a7`. The pruned series drops the superseded queue-residency commit patch, the diagnostic
event tracer, the layer residency refcount fallback, and the GPU hang debugger.

Patches 0012 to 0017 are the runtime's own versions of patches from
[FineWine](https://github.com/stoicswe/Endfield_FineWine) (commit `59b13b0`, MIT license, as
Mesa). Each commit message names its FineWine patch file. Mach9's Mesa fork (`athei/mesa`,
branch `macos-patched`, Alexander Theissen) is the origin of two of them.

| Patch | FineWine file | Other origin |
| ----- | ------------- | ------------ |
| 0012 | `0012-util-the-emulated-barrier-returns-to-one-serial-thread` | Mach9 `0349fadc59b96c791993395d18a96ec95e73532e`, based on the Hadron project |
| 0013 | `0030-kk-a-copy-stage-barrier-also-waits-for-compute-dispatches` | FineWine's own |
| 0014 | `0032-kk-command-allocators-above-a-size-are-released-not-pooled` | FineWine's own |
| 0015 | `0041-kk-msl-values-are-declared-where-they-are-defined` | FineWine's own |
| 0016 | `0027-kk-per-lane-atomic-operands-after-subgroup-loops` | FineWine's own |
| 0017 | `0014-wsi-metal-the-surface-and-its-swapchains-keep-a-reference-to-the-layer` | Mach9 `4bf713941b3c2062241edbd9bdd4c66a59a8b141` |

Patches 0018 and 0019 are the runtime's own versions of FineWine patches `0021` and `0019`
(commit `59b13b0`, MIT license, as Mesa). They enable DLSS Super Resolution on Vulkan.

| Patch | FineWine file | Change from FineWine |
| ----- | ------------- | -------------------- |
| 0018 | `0021-kk-report-the-gpu-a-prefix-asks-for-except-to-vkd3d` | Adds the NVIDIA-encoded driver version. Renames `FINEWINE_GPU_*` to `LMISXH_AKMOCL_KK_GPU_*`. |
| 0019 | `0019-kk-metalfx-as-a-command-for-dlss-on-direct3d-12-and-vulkan` | Keeps super resolution only. Drops frame interpolation, the spatial scaler, and the retirement ring. Uses a 96-byte request and the marker `, AKMOCL MetalFX`. |

Patches 0020 to 0025 have no FineWine counterpart. They are the runtime's own change under Mesa's MIT license.

The 0019 files keep FineWine's copyright line, because the code derives from theirs. FineWine
states no license of its own for its KosmicKrisp patches. Its patch README says each patch
keeps the license of its upstream, which is MIT for Mesa. Confirm this with the FineWine
maintainers before a release ships them. FineWine marks both patches as LLM-generated. They
were reviewed, rewritten for this runtime, and tested natively on an Apple M4.

Each port keeps only the change. It drops the FineWine diagnostics, logging, and `FW_KK_*`
switches. FineWine marks its own patches as LLM-generated, and the Mach9 code as LLM-generated
upstream of Mach9. Each commit applies on the new pin and yields the same tree as
`kk-endfield-next`.
