# KosmicKrisp patch provenance

## Source pin

- Upstream: [Mesa](https://gitlab.freedesktop.org/mesa/mesa), driver `src/kosmickrisp`
- Mesa commit: `c47fac21994e67d5fce5da4f79627a3088e9a5b2` (`main`, "etnaviv/ml: convert output layout whenever pixels > 1 and channels > 1")
- Series head: `f32eb9a26a97896cefcb21f544217d500521d106` (`kk-endfield-next`, 17 patches)
- Series tree: `14698c21d14924417a4ea052acd0e8339788792c` (`kk-endfield-next^{tree}`)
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

Each port keeps only the change. It drops the FineWine diagnostics, logging, and `FW_KK_*`
switches. FineWine marks its own patches as LLM-generated, and the Mach9 code as LLM-generated
upstream of Mach9. Each commit applies on the new pin and yields the same tree as
`kk-endfield-next`.
