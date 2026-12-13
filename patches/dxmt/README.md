# DXMT patches

Patches 0001 and 0007 apply to both `rosetta-x86_64` and `native-arm64`. Patches 0002 to 0006 apply to the `native-arm64` target.

| Number | File | Purpose | Gate variable | Default | Targets |
| ------ | ---- | ------- | ------------- | ------- | ------- |
| 0001 | `0001-dxmt-skip-release-present-statistics.patch` | Skip release present statistics work | `DXMT_DEBUG` (build gate) | not applicable | x86, arm64 |
| 0002 | `0002-nvngx-NGX-for-Vulkan-programs-DLSS-super-resolution-.patch` | NGX for Vulkan, DLSS super resolution through MetalFX | `DXMT_ENABLE_NVEXT` (module load) | not applicable | arm64 only |
| 0003 | `0003-build-compile-the-native-winemetal-target-as-Objecti.patch` | Build the native `winemetal.so` as Objective-C in a cross build | none | always applied | arm64 only |
| 0004 | `0004-winemetal-keep-a-window-s-Metal-view-alive-until-its.patch` | Keep a window's Metal view alive until its last swapchain is released | none | always applied | arm64 only |
| 0005 | `0005-nvapi-dxgi-nvngx-answer-Streamline-and-DLSS-G-driver.patch` | Answer Streamline's GPU, adapter LUID, Reflex, scheduling, and NGX DLSS-G capability questions | none | always applied | arm64 only |
| 0006 | `0006-nvngx-DLSS-frame-generation-through-KosmicKrisp-s-Me.patch` | Create and evaluate NGX feature 11 (DLSS frame generation) through KosmicKrisp's MetalFX interpolator | none | always applied | arm64 only |
| 0007 | `0007-winemetal-cache-display-description-per-display-ID.patch` | Cache `_WMTGetDisplayDescription` per `CGDirectDisplayID` for 2 s to avoid per-frame ColorSync disk/XPC calls | none | always applied | x86, arm64 |

## 0001 Release present statistics

Target DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
(<!-- pin:dxmt.describe|code -->`v0.80-438-g0060b56`<!-- /pin -->, an unreleased
post-<!-- pin:dxmt.tag -->0.80<!-- /pin --> canary).
The patch is unconditional. It has no runtime flag.

DXMT's HUD is compiled out of release builds, but each present still formats the
statistics strings before the HUD no-op returns. Release builds also aggregate
the rolling statistics window at every present, although only the debug HUD
consumes the aggregates.

The patch puts `UpdateStatistics` and the rolling statistics aggregation behind
`DXMT_DEBUG`. Release builds skip the per-present `std::format` calls and the
aggregation. Frame counters, measurements, advancement, synchronization, latency
waits, and resets stay unchanged.

## 0002 NGX for Vulkan

`nvngx.dll` implements NGX for Direct3D 11 only. The patch adds `src/nvngx/nvngx_vulkan.cpp` with the
`NVSDK_NGX_VULKAN_*` entry points for DLSS super resolution. Streamline's `sl.dlss` and NGX-direct
Vulkan programs call them.

An evaluation becomes a 96-byte request. It goes out through `vkCmdPushConstants()` with a null
layout and the stage flags `0x584D5746`. KosmicKrisp [patch 0019](../kosmickrisp/README.md#0019-metalfx-temporal-scaler)
encodes it as a MetalFX temporal upscale. The struct `akmocl_metalfx_request` repeats KosmicKrisp's
`kk_metalfx_request`. Change both together.

The patch sends the request only to a driver whose `driverInfo` ends with `, AKMOCL MetalFX`. Any other
driver would read the call as a push constant update. There, the capability parameters report
super resolution unavailable. The extension queries ask for no extension.

The module also loads when `DXMT_ENABLE_NVEXT=1` is set in the environment. A Vulkan program may
never load DXMT's DXGI, whose vendor extension was the only way in before.

The `native-arm64` lane applies the patch in `build_dxmt_arm64` and builds with `-Denable_nvngx=true`.
`nvngx.dll` joins the DXMT payload. `scripts/validate_runtime.py` checks its Vulkan exports.

## 0003 Objective-C for the native winemetal target

DXMT's cross build adds `-arch <host arch>` to every native target. With `-arch` present, the clang
driver does not turn `-ObjC` into an Objective-C input, so `winemetal_unix.c` compiles as C and fails
on Cocoa's `@class` declarations. The patch passes `-x objective-c` instead. A native DXMT build
without a cross file behaves the same.

## 0004 Metal view reference count

`winemac.drv` returns a per-view Metal view without retaining it, and releases it when the view is
destroyed. When a program recreates its swap chain on the same window before it releases the previous
one, the old swap chain's teardown frees the view that the new one presents into, and the window turns
white. The patch counts references per client view and releases the view only with its last user. A
missing window data or client view no longer dereferences a null pointer.

## 0005 NVAPI, DXGI, and NGX for Streamline and DLSS-G

Streamline asks `nvapi64.dll` for the logical GPU that belongs to a physical GPU before it enables
DLSS. DXMT's NVAPI had no `NvAPI_GetLogicalGPUFromPhysicalGPU`, so Endfield offered neither DLSS
nor frame generation. The patch adds it: the logical GPU is the one physical GPU.

Streamline also matches the adapter across DXGI, NVAPI, `D3DKMTEnumAdapters2`, and Vulkan by LUID.
DXMT built its own from Metal's registry id, while Wine and Vulkan through Wine report Wine's LUID.
The patch makes DXGI and NVAPI report Wine's LUID when Wine has exactly one adapter.

For `sl.dlss_g`, the patch also answers three driver queries:

- Hardware scheduling: `nvapi_QueryInterface(0x548c224f)` returns a stub that succeeds. With
  `RealTimeRunlist=1` under `HKLM\SYSTEM\CurrentControlSet\Services\nvlddmkm`, `sl.dlss_g` then
  takes scheduling as available without a Wine patch.
- Reflex: the game's `NvLowLatencyVk.dll` calls eight NVAPI ids with a `VkDevice` and a versioned
  struct. The patch adds all eight. Each call succeeds and keeps the sleep mode and last marker per
  `VkDevice`. A call reads or writes a field only when the struct's version word is a decoded one:
  `0x10088` sleep status, `0x1002c` sleep mode, and `0x10058` latency marker. `GetLatency`
  leaves its `0x13c60` report untouched. `InitLowLatencyDevice` returns a timeline semaphore that
  Streamline waits on after every `Sleep`, and `Sleep` signals it at once to the value it is given,
  never lower than before.
- NGX: the Vulkan capability parameters report `FrameGeneration.Available`,
  `FrameInterpolation.Available`, and `DLSSG.MultiFrameCountMax=1` on a driver that takes the MetalFX
  request. The feature requirements answer feature 11 like super resolution. Patch 0006 creates
  feature 11.

The `native-arm64` lane builds with `-Denable_nvapi=true`, and `nvapi64.dll` joins the DXMT payload.

Gates, removal conditions, and patch IDs are in the
[patch registry](../../docs/patch-registry.md#performance).

## 0006 NGX frame generation

Feature 11 on the Vulkan entry points of `nvngx.dll`. Streamline's `sl.dlss_g` records the
evaluation into a command buffer that it submits itself, so the evaluation sends one request to the
driver and nothing else.

- **Availability.** Feature 11 is reported and created only when the driver's `driverInfo` has
  `, AKMOCL FrameInterp`. The super resolution marker may be followed by it.
- **Inputs.** With both `DLSSG.HUDLess` and `DLSSG.Backbuffer`, the colour is the HUD-less copy and the
  back buffer, the finished frame with its UI, is the composited UI texture. MetalFX warps the colour and lays the
  UI unwarped on each generated frame. Without a HUD-less copy the back buffer is the colour and there is no
  UI texture, as in FineWine. `LMISXH_AKMOCL_FG_UI=0` in the game's environment always takes that second path, for an A/B run.
  The back buffer is always `OutputReal`'s source. The HUD-less copy is not dithered, so a smooth gradient may band
  in generated frames. `DLSSG.Depth` and `DLSSG.MVecs` are at their subrect size. The result goes to
  `DLSSG.OutputInterpolated`, and the real frame to `DLSSG.OutputReal` when it is set.
- **Units.** The motion scale is `DLSSG.MvecScaleX` and `DLSSG.MvecScaleY` as they are. Streamline
  already sets them to the game's scale times the vectors' width and height, so they are pixels per
  unit. A second multiplication gave MetalFX a scale of about 1.6 million. The field of view goes from radians to degrees. The time step is the time
  between evaluations of the feature, from `QueryPerformanceCounter`, between 1/240 s and 1/20 s.
- **Plain frame.** `DLSSG.EnableInterp` 0 asks the driver to copy the colour into the output.
- **Release.** A release has no command buffer, so the driver hears of it with the next evaluation.
- **Log.** The first evaluation of a feature writes the `DLSSG` parameters to the `nvngx` log:
  who records, which callbacks are set, sizes, formats, subrects, and scales. An evaluation with no
  command buffer and `DLSSG.IsRecording` 0 fails with an error, because the work would then go
  through `DLSSG.QueueSubmitCallback`, which is not supported.

## Static validation

1. Apply the patch with `git apply` from the DXMT source root.
2. Check that the patch gates only `UpdateStatistics` and `statistics.compute`.
3. Compile DXMT through the build workflow on Apple Silicon.

See [provenance.md](provenance.md) for the source, author, and license.
