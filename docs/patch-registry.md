# Patch registry

[`runtime.lock.json`](../runtime.lock.json) holds the machine-readable ordered registry. Before release, each entry must name its upstream source, author, license, gate, inactive behavior, test, and removal condition. The entries document provenance. They do not replace the corresponding-source, notice, and redistribution review that a runtime binary requires.

The ACE, CEF, and CN patches target WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> and keep Wine's LGPL-2.1-or-later license. The native ARM64 lane is built externally in [wine-build-new](https://github.com/riverfog7/wine-build-new), its patch files are in [`wine-build-new/`](../wine-build-new/). Each entry in the lock names the lanes that carry it in `files`. The six native ARM64 patches without a section appear at the end of this page.

## Audio

- ID: `wine-audio-default-output`
- File: `patches/wine/0012-winecoreaudio-default-output.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Wine draft MR 11370, commits `4d143f4c` and `65140f31`, Rhodri Richards
- License: LGPL-2.1-or-later
- Gate: `LMISXH_AKMOCL_AUDIO` (default on: unset or exactly `1`), parsed once per process
- Inactive behavior: Normal Wine endpoint enumeration and routing
- Automated gate: Hash and clean `git apply --check`; patched Wine compile
- Manual gate: Active shared render stream follows default device across switch/disconnect/reconnect
- Removal: Drop when the pinned WineCX has equivalent behavior

The MR is a draft. Capture and exclusive streams are unchanged.

## Hardware Cursor

- ID: `wine-hardware-cursor-suppression`
- File: `patches/wine/0010-ntdll-hide-software-cursor-asset.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original runtime change; motivated by the [reported PC cursor stutter](https://www.reddit.com/r/arknights/comments/1vorlzp/pc_client_fix_for_the_annoying_mouse_stuttering/)
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_CURSOR` (default off: only exactly `1` enables it), checked during shared file-name resolution
- Inactive behavior: Missing, `0`, or invalid values use Wine's normal path resolution
- Automated gate: Hash, clean `git apply --check`, focused `ntdll.so` build, Wine test-object compilation for exact/case variants and attribute APIs
- Manual gate: Compare the software sprite with the macOS pointer, using the exact asset
- Removal: Drop if the client stops using the asset or Wine gains an equivalent control

The filter matches the case-insensitive final basename `a9d41799f1af1868f2db495671227cd4.bin` (Yostar Global/Japan/Korea and Taiwan) or `f7bcd64480c4566f25d65d642f5fba95.bin` (China — Bilibili). It converts successful lookups and `STATUS_NO_SUCH_FILE` into `STATUS_OBJECT_NAME_NOT_FOUND` and clears the resolved Unix path, so create-if-missing cannot recreate the file. Shared name resolution makes `NtCreateFile`, `NtQueryAttributesFile`, and `NtQueryFullAttributesFile` see the same hidden asset. The patch copies and modifies no game asset.

## Runtime features

`runtime.lock.json` carries a small `features` object instead of a separate manifest. It records `hardwareCursor`, `metalFXSpatialUpscaling`, and `nativeFullscreenSpace` for each target. The embedded `RUNTIME.json.features` is the source of the behavior flags; the client treats a missing feature as `false`. `aceCompat` and `nativeArm64` are removed: `nativeArm64` duplicates the lane, and `aceCompat` is About-only with no launch policy.

## Performance

### Release present statistics gate

- ID: `dxmt-skip-release-present-statistics`
- File: `patches/dxmt/0001-dxmt-skip-release-present-statistics.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Original runtime optimization, runtime maintainers
- License: LGPL-2.1-or-later (DXMT)
- Gate: `DXMT_DEBUG`; debug builds keep statistics aggregation and HUD updates, release builds skip both
- Inactive behavior: Frame counters, measurements, advancement, latency waits, and resets unchanged
- Automated gate: Hash, clean application, both DXMT architectures, release/debug preprocessor contract
- Manual gate: Startup, rendering, and frametime comparison against the clean-removal control (same scene, settings, runtime)
- Removal: Drop when the pinned DXMT removes the release-dead work or gains an equivalent build option

Both `Present` paths keep `UpdateStatistics` behind `DXMT_DEBUG`, which avoids its per-present `std::format` calls in release builds. `PresentBoundary` gates the rolling statistics aggregation the same way. Release builds keep the frame counters and synchronization.

### NGX for Vulkan (DLSS super resolution)

- ID: `dxmt-nvngx-vulkan`
- File: `patches/dxmt/0002-nvngx-NGX-for-Vulkan-programs-DLSS-super-resolution-.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Adapted from FineWine `nvngx_moltenvk.cpp` and its driver gate, super resolution only
- License: LGPL-2.1-or-later (DXMT)
- Gate: Always applied on `native-arm64`. The module loads when DXMT's DXGI enables its NVIDIA extension, or when `DXMT_ENABLE_NVEXT=1` is set. It offers DLSS only on a driver whose `driverInfo` ends with `, AKMOCL MetalFX` (KosmicKrisp patch 0019).
- Inactive behavior: The Direct3D 11 entry points are unchanged. On any other driver the Vulkan capability parameters report super resolution unavailable.
- Automated gate: Hash, clean application, ARM64EC build, `NVSDK_NGX_VULKAN_*` exports (`scripts/validate_runtime.py`)
- Manual gate: A Vulkan program evaluates DLSS super resolution on the Apple GPU
- Removal: Drop when upstream DXMT ships NGX for Vulkan

The display query leak patch is not carried. The pin moved to DXMT 0.80-361, which contains the fix. The pinned commit is <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->.

### Objective-C for the native winemetal module

- ID: `dxmt-winemetal-objective-c`
- File: `patches/dxmt/0003-build-compile-the-native-winemetal-target-as-Objecti.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Original runtime build fix
- License: LGPL-2.1-or-later (DXMT)
- Gate: None, always applied on `native-arm64`
- Inactive behavior: No runtime change; the patch only selects the compiler language
- Automated gate: Hash, clean application, ARM64EC build
- Manual gate: The `native-arm64` lane builds `winemetal.so` with Xcode 27
- Removal: Drop when DXMT selects Objective-C explicitly or stops adding `-arch` to native targets

### Metal view reference count

- ID: `dxmt-winemetal-metal-view-refcount`
- File: `patches/dxmt/0004-winemetal-keep-a-window-s-Metal-view-alive-until-its.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Ported from FineWine `0009-winemetal-refcount-metal-view-per-window.patch` (commit `59b13b0`), FineWine's own fix
- License: LGPL-2.1-or-later (DXMT)
- Gate: None, always applied on `native-arm64`
- Inactive behavior: One reference per window, as without the patch
- Automated gate: Hash, clean application, ARM64EC build
- Manual gate: A program that recreates its swap chain on the same window keeps a visible picture
- Removal: Drop when upstream DXMT refcounts the Metal view or `winemac.drv` retains it per client view

### NVAPI and DXGI for Streamline

- ID: `dxmt-nvapi-streamline-gpu`
- File: `patches/dxmt/0005-nvapi-dxgi-nvngx-answer-Streamline-and-DLSS-G-driver.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Ported from FineWine `0005` (commit `59b13b0`) plus original runtime changes for DLSS-G Reflex, scheduling, and NGX capability queries
- License: LGPL-2.1-or-later (DXMT)
- Gate: None, always applied on `native-arm64`. NGX reports frame generation only on a driver that takes the MetalFX request
- Inactive behavior: `NvAPI_GetLogicalGPUFromPhysicalGPU` reports the one physical GPU; DXGI and NVAPI keep Metal's LUID unless Wine has exactly one adapter; Reflex stubs succeed per `VkDevice` and NGX reports frame generation unavailable on non-MetalFX drivers
- Automated gate: Hash, clean application, ARM64EC build, `nvapi64.dll` in the payload
- Manual gate: Streamline finds the logical GPU, adapter LUIDs agree, `sl.log` shows `sl.dlss_g` loading with no Reflex error -3, and Endfield offers DLSS and frame generation on Vulkan
- Removal: Drop when upstream DXMT covers Streamline's NVAPI/LUID/Reflex queries and NGX DLSS-G capabilities

### NGX frame generation through MetalFX

- ID: `dxmt-nvngx-frame-generation`
- File: `patches/dxmt/0006-nvngx-DLSS-frame-generation-through-KosmicKrisp-s-Me.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Original runtime change; the parameter names follow FineWine `patches/dxmt/0002`
- License: LGPL-2.1-or-later (DXMT)
- Gate: None, always applied on `native-arm64`. NGX reports and creates feature 11 only on a driver whose `driverInfo` has `, AKMOCL FrameInterp` (KosmicKrisp patch 0021)
- Inactive behavior: NGX reports frame generation unavailable and refuses to create feature 11
- Automated gate: Hash, clean application, ARM64EC build
- Manual gate: `nvngx.log` lists the DLSSG parameters once per feature, the driver logs one `MetalFX made a frame interpolator` line, and the game shows the in-between frames
- Removal: Drop when upstream DXMT implements NGX feature 11

### Cache display description in winemetal

- ID: `dxmt-winemetal-cache-display-description`
- File: `patches/dxmt/0007-winemetal-cache-display-description-per-display-ID.patch`
- Component/base: DXMT <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Source/author: Original runtime change
- License: LGPL-2.1-or-later (DXMT)
- Gate: None, always applied on `rosetta-x86_64` and `native-arm64`
- Inactive behavior: Not applicable
- Automated gate: Hash, clean application, `winemetal.so` build
- Manual gate: `Time Profiler` on Arknights shows `ColorSyncProfileCreateWithDisplayID` drop from >50% of `winemetal.so` CPU time to near zero
- Removal: Drop when upstream DXMT caches display descriptions in `_WMTGetDisplayDescription`

## KosmicKrisp

These patches target Mesa `c47fac21994e67d5fce5da4f79627a3088e9a5b2`, pinned in `runtime.lock.json`. The `native-arm64` lane builds them. See [provenance](../patches/kosmickrisp/provenance.md). Patches 0012 to 0019 are ports from FineWine and Mach9's Mesa fork, both MIT. Patches 0020 to 0025 are the runtime's own.

- ID: `kk-keep-allocation-cap`
- File: `patches/kosmickrisp/0001-kk-keep-the-allocation-cap-on-macOS-27.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: An oversized allocation returns `VK_ERROR_OUT_OF_DEVICE_MEMORY` on macOS 27
- Removal: Drop when upstream keeps the cap on macOS 27 or fixes the kernel fault

- ID: `kk-device-bo-cache`
- File: `patches/kosmickrisp/0002-kk-recycle-freed-BOs-in-a-device-cache.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; a freed and reallocated 64 KB BO returns zero-filled memory
- Manual gate: A game session reuses BOs without kernel GPU driver faults or stale descriptor data
- Removal: Drop when upstream recycles freed BOs safely

- ID: `kk-per-command-buffer-residency`
- File: `patches/kosmickrisp/0003-kk-attach-residency-sets-per-command-buffer.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; offline Vulkan barrier and pipeline tests pass
- Manual gate: A game session renders with no kernel GPU driver fault (`IOGPUCommandDescriptor::prepare`) and no WindowServer freeze
- Removal: Drop when the kernel GPU driver accepts changes to a queue residency set, or upstream attaches sets per command buffer

- ID: `kk-device-scope-barriers`
- File: `patches/kosmickrisp/0004-kk-give-workgroup-barriers-device-scope-when-NIR-ask.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; `vkcube` renders with no error line
- Manual gate: Arknights: Endfield runs on Vulkan with no GPU hang; shader `cs:a4d6ecae71cb1b11` completes
- Removal: Drop when upstream KosmicKrisp emits device scope fences for workgroup barriers

- ID: `kk-drawable-residency-device-loss`
- File: `patches/kosmickrisp/0005-kk-attach-drawable-residency-bound-frame-latency-and.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` (default `2`; `0` disables the frame-latency cap; drawable residency and device-loss fast-fail are always on)
- Inactive behavior: `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY=0` removes the acquire-side in-flight frame cap while keeping per-command-buffer drawable residency and device-loss fast-fail active
- Automated gate: Clean `git am`; Mesa build; `vkcube` renders with default and `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY=0`
- Manual gate: A game session shows no WindowServer freeze and no kernel prepare fault; frame pacing stays flat on a 3-drawable `IMMEDIATE` swapchain; device loss returns `VK_ERROR_DEVICE_LOST` without a CPU spin
- Removal: Drop when upstream attaches drawable residency per command buffer, bounds swapchain frame latency, and fails fast on device loss

- ID: `kk-atomic-device-fences`
- File: `patches/kosmickrisp/0006-kk-fence-device-memory-around-global-and-image-atomi.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; `kosmicomp` emits device-scope `mem_device | mem_texture` fences around `atomic_load_explicit` and `atomic_store_explicit`
- Manual gate: FSR3 frame generation renders without SPD synchronization stripes
- Removal: Drop when upstream KosmicKrisp fences global and image atomics

- ID: `kk-shader-disk-cache`
- File: `patches/kosmickrisp/0007-kk-keep-compiled-shaders-in-the-Mesa-disk-cache-acro.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on; `MESA_SHADER_CACHE_DISABLE=1` turns the cache off, `MESA_SHADER_CACHE_DIR` moves it
- Inactive behavior: Every launch compiles shaders again
- Automated gate: Clean `git am`; Mesa build
- Manual gate: Warm launches of Arknights: Endfield reuse cached MSL from the Mesa disk cache
- Removal: Drop when upstream KosmicKrisp keeps a disk cache for the device

- ID: `kk-metal-shader-cache-isolation`
- File: `patches/kosmickrisp/0008-kk-isolate-the-Metal-shader-cache-and-mark-its-FDs-c.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_METAL_CACHE` (default on: unset or exactly `1`); `LMISXH_AKMOCL_KK_METAL_CACHE_DIR` overrides the directory; `LMISXH_AKMOCL_KK_TRACE=1` logs `metal-cache` and `metal-cache-cloexec`
- Inactive behavior: Metal uses the default process cache path and leaves `libraries.data` and `libraries.list` inheritable across `exec`
- Automated gate: Clean `git am`; Mesa build; concurrent named Vulkan processes write separate slot-0 `libraries.data` shards without creating `libraries1.data`, and spawned children inherit 0 Metal cache FDs
- Manual gate: Arknights: Endfield holds its isolated slot-0 `libraries.data` without leaking FDs into `PlatformProcess.exe` or `CefViewWing.exe`, and hits cached Metal libraries on the next launch
- Removal: Drop when upstream KosmicKrisp isolates the Metal shader cache and Apple Metal opens cache shards with `O_CLOEXEC` or reads across shards

- ID: `kk-relaxed-math-mode`
- File: `patches/kosmickrisp/0009-kk-compile-shaders-with-relaxed-math-mode.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; `vkcube` renders with `MTL_DEBUG_LAYER=1` and zero validation errors; `xcrun metal -fmetal-math-mode=relaxed` emits zero `poison` for `ffx_frameinterpolation_pass`
- Manual gate: Arknights: Endfield with FSR3 frame generation on renders without dark or grey frame flicker
- Removal: Drop when upstream KosmicKrisp compiles shaders with `MTL_MATH_MODE_RELAXED`

- ID: `kk-aligned-global-vectors`
- File: `patches/kosmickrisp/0010-kk-emit-aligned-non-packed-vectors-for-global-loads-.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; `vkcube` renders with `MTL_DEBUG_LAYER=1` and zero validation errors; Vulkan coherent `uvec2` producer-consumer test reports 0 torn reads across 3.27M ops on Apple M4
- Manual gate: Arknights: Endfield terrain snow renders without flickering black right-triangles
- Removal: Drop when upstream KosmicKrisp emits aligned non-packed vectors for naturally-aligned `load_global` and `store_global` accesses

- ID: `kk-compact-pipeline-cache`
- File: `patches/kosmickrisp/0011-kk-deduplicate-and-compress-serialized-MSL-in-pipeli.patch`
- Source/author: Original runtime change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build; offline Vulkan `VkPipelineCache` round-trip test passes under `MTL_DEBUG_LAYER=1` for compute, graphics, vertex-only, and corrupt/truncated blobs with zero Metal validation errors and byte-exact re-serialization
- Manual gate: Arknights: Endfield writes `vulkan_pso_cache.bin` without write errors (~935 MiB instead of failing at 3.23 GiB) and skips the shader warmup screen on warm launches
- Removal: Drop when upstream KosmicKrisp stops duplicating non-VS MSL and compacts serialized pipeline cache blobs

- ID: `util-serial-thread-barrier`
- File: `patches/kosmickrisp/0012-util-make-the-emulated-barrier-return-from-one-seria.patch`
- Source/author: Mach9 Mesa fork `athei/mesa` `macos-patched`, commit `0349fadc59b9`, Alexander Theissen, through FineWine `0012` (commit `59b13b0`)
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: Multi-threaded users of `util_barrier` run without deadlock
- Removal: Drop when upstream Mesa makes the emulated `util_barrier` return from one serial thread

- ID: `kk-copy-barrier-waits-for-dispatch`
- File: `patches/kosmickrisp/0013-kk-make-a-copy-stage-barrier-also-wait-for-compute-d.patch`
- Source/author: FineWine `0030` (commit `59b13b0`), FineWine's own fix
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: A vkd3d-proton query gather after `vkCmdUpdateBuffer` finishes without a GPU timeout
- Removal: Drop when upstream KosmicKrisp orders `COPY` stage barriers against its compute-based `vkCmdUpdateBuffer` and `vkCmdFillBuffer`

- ID: `kk-release-large-command-allocators`
- File: `patches/kosmickrisp/0014-kk-release-large-Metal-4-command-allocators-instead-.patch`
- Source/author: FineWine `0032` (commit `59b13b0`), FineWine's own fix, without its `FW_KK_ALLOCATOR_*` switches
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `IOAccelerator` memory returns within seconds after a frame with millions of draws; no Metal validation errors under `MTL_DEBUG_LAYER=1`
- Removal: Drop when upstream KosmicKrisp releases large command allocators and stops sharing one between pending command buffers

- ID: `kk-msl-declare-at-definition`
- File: `patches/kosmickrisp/0015-kk-declare-MSL-values-where-they-are-defined-not-all.patch`
- Source/author: FineWine `0041` (commit `59b13b0`), FineWine's own change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: A large D3D12 fragment shader compiles faster and renders the same
- Removal: Drop when upstream `nir_to_msl` declares SSA values where it defines them

- ID: `kk-lane-atomics-after-subgroup-loops`
- File: `patches/kosmickrisp/0016-kk-use-per-lane-atomic-operands-after-subgroup-loops.patch`
- Source/author: FineWine `0027` (commit `59b13b0`), FineWine's own workaround, without its `FW_KK_ATOMIC_WA` switch
- License: MIT (Mesa)
- Gate: `KK_WORKAROUND_21`, on unless `MESA_KK_DISABLE_WORKAROUNDS` lists `21`
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: A waterfall loop counter into an atomic add gives the per-lane sum
- Removal: Drop when Apple's Metal compiler combines atomic operands per lane after subgroup loops

- ID: `wsi-metal-layer-retained`
- File: `patches/kosmickrisp/0017-wsi-metal-make-the-surface-and-its-swapchains-keep-a.patch`
- Source/author: Mach9 Mesa fork `athei/mesa` `macos-patched`, commit `4bf713941b3c`, Alexander Theissen, through FineWine `0014` (commit `59b13b0`)
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: A window that Wine closes before its swapchain no longer crashes the process
- Removal: Drop when upstream Mesa retains the `CAMetalLayer` in its Metal surface and swapchain

- ID: `kk-report-configured-gpu`
- File: `patches/kosmickrisp/0018-kk-report-the-GPU-a-prefix-asks-for-except-to-vkd3d.patch`
- Source/author: FineWine `0021` (commit `59b13b0`), FineWine's own change, with the NVIDIA-encoded driver version added
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_GPU_VENDOR_ID`, `_DEVICE_ID`, `_NAME`, and `_DRIVER_VERSION` (default off: each unset or malformed value changes nothing); an instance with engine name `vkd3d` never sees them
- Inactive behavior: The driver reports the Apple GPU
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-metalfx.c` with the variables set and the `EXPECT_GPU_*` variables reports the configured IDs and driver version
- Removal: Drop when no game needs an NVIDIA adapter for DLSS

- ID: `kk-metalfx-temporal-scaler`
- File: `patches/kosmickrisp/0019-kk-MetalFX-temporal-scaler-as-a-command-for-DLSS-sup.patch`
- Source/author: FineWine `0019` (commit `59b13b0`), FineWine's own change, super resolution only
- License: MIT (Mesa)
- Gate: Always on; it acts only on a `vkCmdPushConstants` call with a null layout and stage flags `0x584D5746`
- Inactive behavior: No program sends the request, so nothing changes; `driverInfo` carries `, AKMOCL MetalFX` only where `MTL4FXTemporalScaler` exists
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-metalfx.c` passes, also with `MTL_DEBUG_LAYER=1`; Arknights: Endfield shows DLSS Super Resolution on Vulkan
- Removal: Drop when KosmicKrisp or Streamline offers another route from NGX to MetalFX

- ID: `kk-streamline-extensions-and-queues`
- File: `patches/kosmickrisp/0020-kk-advertise-NVIDIA-Streamline-extensions-and-four-g.patch`
- Source/author: The runtime's own change; no FineWine counterpart
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` (default off); an instance with engine name `vkd3d` never sees the extensions or extra queues
- Inactive behavior: The driver lists none of the NVIDIA/Win32 stub extensions and reports one queue in family 0
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-low-latency.c` passes with the variable set (Streamline's seven extensions, four queues on family 0, timeline sync across queues, also under `MTL_DEBUG_LAYER=1`) and without it (absent, one queue)
- Removal: Drop when Streamline no longer requires these extensions or extra queues

- ID: `kk-metalfx-frame-interpolator`
- File: `patches/kosmickrisp/0021-kk-MetalFX-frame-interpolator-as-a-command-for-DLSS-.patch`
- Source/author: The runtime's own change; the request and fence handling extend 0019
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` (default off) and a MetalFX frame interpolator on the GPU; an instance with engine name `vkd3d` never takes the request
- Inactive behavior: The driver ignores operation 3 and driverInfo lacks `, AKMOCL FrameInterp`
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-metalfx-fi.c` interpolates a moving square at render and output size, with a plain output image, across three queues submitted out of order, and through a release with work in flight, also under `MTL_DEBUG_LAYER=1`; without the variable the request does nothing
- Removal: Drop when DXMT's `nvngx.dll` stops sending frame generation requests

- ID: `present-latency-ungated`
- File: `patches/kosmickrisp/0022-kk-count-a-present-as-in-flight-only-when-the-GPU-ca.patch`
- Source/author: The runtime's own change
- License: MIT (Mesa)
- Gate: Always on; patch 0005's `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` still bounds the count
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-frame-latency.m` has no acquire over 300 ms
- Removal: Drop when Streamline no longer presents from a thread that holds a lock the submitting thread needs

- ID: `present-latency-stall-breaker`
- File: `patches/kosmickrisp/0023-kk-stop-bounding-the-frames-in-flight-when-a-present.patch`
- Source/author: The runtime's own change
- License: MIT (Mesa)
- Gate: Always on; patch 0005's `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY=0` switches the bound off from the start
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-frame-latency.m queue-order` has no acquire over 300 ms
- Removal: Drop when no present can wait behind a gated submit on its queue

- ID: `wsi-latest-present`
- File: `patches/kosmickrisp/0024-kk-wsi-take-drawables-at-present-and-show-the-latest.patch`
- Source/author: The runtime's own change
- License: MIT (Mesa)
- Gate: Always on
- Inactive behavior: Not applicable
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-swapchain.m` and `tests/native/kosmickrisp-drawable-starvation.m` pass plain and under `MTL_DEBUG_LAYER=1` (four-image swapchain, non-blocking presents, pending present shown by fetch thread within 250 ms of a drawable freeing)
- Removal: Drop when Metal hands out drawables fast enough for frame generation bursts and supports 4-drawable layers

- ID: `metalfx-interpolation-edge-pass`
- File: `patches/kosmickrisp/0025-kk-reproject-the-screen-edges-of-an-interpolated-fra.patch`
- Source/author: The runtime's own change
- License: MIT (Mesa)
- Gate: `LMISXH_AKMOCL_KK_FI_EDGE_FIX` (default on): unset or exactly `1` keeps the pass on, any other value turns it off; `LMISXH_AKMOCL_KK_FI_EDGE_VIGNETTE=0` turns off the online shading estimate and leaves the sources unscaled
- Inactive behavior: The interpolated frame is what MetalFX made
- Automated gate: Clean `git am`; Mesa build
- Manual gate: `tests/native/kosmickrisp-metalfx-fi.c` passes plain and under `MTL_DEBUG_LAYER=1` (plain pan, exponential vignette, reset to plain, sine vignette)
- Removal: Drop when MetalFX handles the screen edges itself

## ACE

Each ACE patch has one default-on gate, `LMISXH_AKMOCL_<NAME>`: unset or exactly `1` keeps the route on, and any other value keeps Wine's normal route. There is no master switch. Every patch requires hash verification and clean application. All four are Endfield FineWine ports ([provenance](../patches/wine/provenance.md)).

- [`wine-ace-ntoskrnl-surface`](../patches/wine/0003-ntoskrnl-arknights-ace-imports.patch)
    - What: Kernel exports and process metadata for the ACE client: current-thread process, image-name, exit-status, audit-parameter, and persistent-thread-state surfaces.
    - Scope: `LMISXH_AKMOCL_ACE_IMPORTS`. Compatibility-only routes use the ACE gate. `PsGetProcessImageFileName` and `PsGetProcessExitStatus` stay unconditional for valid process objects and follow their kernel `_In_` contract.
    - Checks: compile both architectures; exercise gated and general routes.
- [`wine-ace-dispatcher-spoof`](../patches/wine/0014-kernel32-ace-dispatcher-spoof.patch)
    - What: x86-64 dispatcher lookup compatibility.
    - Scope: `LMISXH_AKMOCL_ACE_DISPATCHER`. ACE gate and Rosetta x86-64 build only.
    - Checks: compile; dispatcher startup.
- [`wine-ace-rosetta-workarounds`](../patches/wine/0015-macos-rosetta-ace-workarounds.patch)
    - What: Bounded NOP and ACE privileged-instruction handling under Rosetta.
    - Scope: `LMISXH_AKMOCL_ACE_ROSETTA`. ACE gate; existing CrossOver CET/XGETBV handling is untouched.
    - Checks: compile; exercise inactive and enabled routes.
- [`wine-ace-relative-wait`](../patches/wine/0013-ntdll-ace-qpc-relative-wait.patch)
    - What: Relative `NtDelayExecution` timing route.
    - Scope: `LMISXH_AKMOCL_ACE_TIMING`. ACE gate and negative relative waits only; other waits are unchanged.
    - Checks: focused wait tests.

## CEF

The CEF patch has one default-on gate, `LMISXH_AKMOCL_CEF`: unset or exactly `1` applies the descriptor, and any other value keeps Wine's normal route.

- [`wine-cef-bilibili-stackbase`](../patches/wine/0006-ntdll-bilibili-cef80-stack-base.patch)
    - What: Descriptor-driven CEF loader compatibility; proven Bilibili CEF 80.1.15 descriptor.
    - Scope: Default-on `LMISXH_AKMOCL_CEF` gate. Before any write, the descriptor requires the `libcef.dll` basename and all three expected RVA byte sequences.
    - Provenance and checks: Original runtime change; see [provenance](../patches/wine/provenance.md), apply check, and x86_64 loader compile.

Add a regional descriptor only with reverse-engineering evidence for its complete hash/RVA/byte contract.

## Winsock

- ID: `wine-winsock-address-list-sort`
- File: `patches/wine/0005-ws2_32-address-list-sort.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original change for this repository.
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_WINSOCK` (default on: unset or exactly `1`). Both lanes carry it.
- Inactive behavior: The ioctl returns `WSAEOPNOTSUPP`, Wine's normal route.
- Automated gate: Hash, clean `git apply --check`, and a build of each lane.
- Manual gate: Chromium asynchronous DNS uses the runtime resolver without `--disable-features=AsyncDns`.
- Removal: Drop when WineCX implements `SIO_ADDRESS_LIST_SORT`.

Chromium's asynchronous DNS resolver calls `WSAIoctl(SIO_ADDRESS_LIST_SORT)` to order IPv6 destinations. Wine returned `WSAEOPNOTSUPP`, so CEF retried the call and an OAuth page stayed blank. The patch adds the constant and handles the ioctl. The returned list keeps the supplied order. Windows applies RFC 6724 destination ordering, which needs the source addresses. Chromium only needs a valid list. The handler bounds `iAddressCount` against the input size before the address-array arithmetic. It validates every address before the in-place shortcut. It forwards the completed overlapped call through `IOCTL_AFD_WINE_COMPLETE_ASYNC` with `afd_complete_async_params`.

## AppContainer

- ID: `wine-userenv-appcontainer`
- File: `patches/wine/0004-userenv-appcontainer-apis.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original change for this repository, derived from the client's scoped `UserenvCompat.c`.
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_APPCONTAINER` (default on: unset or exactly `1`). Both lanes carry it.
- Inactive behavior: The AppContainer exports return `E_NOTIMPL`; the `kernelbase` stubs stay.
- Automated gate: Hash, clean `git apply --check`, and a build of each lane.
- Manual gate: Chromium's sandbox loads the AppContainer functions without a process-local `userenv.dll`.
- Removal: Drop when WineCX implements the remaining AppContainer surface.

Chromium's sandbox loads these functions by name and checks that they resolve. Wine 11.17 exports `CreateAppContainerProfile` only as a stub. The patch adds `DeriveAppContainerSidFromAppContainerName`, `DeleteAppContainerProfile`, `GetAppContainerRegistryLocation`, and `GetAppContainerFolderPath`. The SID uses SHA-256 of the lowercased container name folded into an `APP_PACKAGE` SID; the registry and folder locations return `E_NOTIMPL`, which the sandbox does not require.

The patch also exports `CreateAppContainerToken` and `GetAppContainerNamedObjectPath` from `kernelbase.dll` as stubs. Chromium resolves both names before it creates a renderer. Without the exports, the `GetProcAddress` check aborts the browser with `app_container_base.cc:54 Check failed: fn`. The stubs return `FALSE` with `ERROR_CALL_NOT_IMPLEMENTED`; the sandbox falls back instead of aborting.

## CN

The CN patches share one default-off gate, `LMISXH_AKMOCL_CN`: only exactly `1` enables them. Any other value keeps Wine's normal route.

- [`wine-cn-bilibili-layered-child`](../patches/wine/0007-win32u-winemac-bilibili-layered-child.patch)
    - What: Keeps Chromium's layered proxies for login and payment drawable inside the root Wine window.
    - Scope: CN gate and `PCGamePlatform.exe`. Login keeps the `CMyWebViewDlg` parent-chain route. Payment also requires an exact `Chrome_WidgetWin_0` `WS_CHILD` non-popup with an immediate `CefBrowserWindow` parent, a non-child `GA_ROOT` of class `CPayDlg_P_` plus a nonempty suffix, and matching HWND/parent/root process IDs. Only parent links count. The driver still requires `Chrome.WindowTranslucent` and a layered surface. Each accepted child gets an in-root view with independent color/shape images, source alpha, `SourceConstantAlpha`, root-client geometry, reparent/hide cleanup, and USER hit testing.
    - Provenance and checks: Original runtime change; hash, apply check, offline classifier/contract tests, `win32u`/`winemac` compile, Bilibili payment-window rendering check.

- [`wine-cn-bilibili-join-all-spaces`](../patches/wine/0008-winemac-bilibili-join-all-spaces.patch)
    - What: Makes the Bilibili platform window join all Spaces, so it stays visible over a game in a native fullscreen Space.
    - Scope: CN gate and `PCGamePlatform.exe` (the `macdrv_is_bilibili_platform_process()` test of the first CN patch). In `adjustFullScreenBehavior:` it clears `FullScreenPrimary` and sets `CanJoinAllSpaces` and `FullScreenAuxiliary`.
    - Provenance and checks: Original runtime change; hash, apply check after the first CN patch, `winemac` compile.

Remove a patch when the pinned WineCX supplies the behavior or the route is no longer needed.

## Menu

- ID: `wine-menu-command-q-quit`
- File: `patches/wine/0011-winemac-command-q-quit.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original runtime change, runtime maintainers
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_MENU` (default on: unset or exactly `1`)
- Inactive behavior: Missing, `0`, or invalid values keep Wine's Option-Command-Q key equivalent for Quit.
- Automated gate: Hash, clean `git apply --check` in lock order, `winemac.so` compile in the single x86_64 build
- Manual gate: The app menu shows Command-Q for Quit. Option-Command-Q does not quit. Option-Command-H still hides other applications.
- Removal: Drop when the client no longer needs Command-Q to quit, or when Wine offers an equivalent setting

The patch changes one line in `dlls/winemac.drv/cocoa_app.m`. It sets the Quit item to the Command modifier only. Hide Others (Option-Command-H) and the other menu items keep their masks.

## Dock

- ID: `wine-winemac-squircle-app-icon`
- File: `patches/wine/0019-winemac-squircle-app-icon.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original runtime change, runtime maintainers
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_SQUIRCLE_ICON` (default on: unset or exactly `1`)
- Inactive behavior: `0` or any other value publishes the full-bleed executable icon.
- Automated gate: Hash, clean apply in lock order, `winemac.so` compile in the single x86_64 build
- Manual gate: The Dock icon shows a rounded square inside the icon grid, sharp on a Retina display.
- Removal: Drop when the client no longer needs a squircle icon

The patch redraws the icon in `setApplicationIconFromCGImageArray:`. It uses a drawing handler on a 512-point canvas. The content is the centered 412-point square, clipped to a 92-point rounded rectangle. The source icon fits proportionally inside that square and stays centered, so a rectangular icon keeps its aspect ratio.

## Fullscreen

- ID: `wine-fullscreen-native-space`
- File: `patches/wine/0009-winemac-native-fullscreen-space.patch`
- Component/base: WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- Source/author: Original runtime change, runtime maintainers
- License: LGPL-2.1-or-later (Wine)
- Gate: `LMISXH_AKMOCL_FULLSCREEN` (default off: only exactly `1` enables it), read once in `setup_options`
- Inactive behavior: Missing, `0`, or invalid values keep the screen-sized window at `NSStatusWindowLevel + 1`
- Automated gate: Hash, clean `git apply --check` alone and after the `cn` family on both Wine branches, `cocoa_app.m` syntax check
- Manual gate: A borderless fullscreen game window enters its own Space. Leaving the Space by the user stays left. A Wine resize below screen size leaves the Space. The cursor clip still holds after each change.
- Removal: Drop when the client no longer needs a native Space, or when WineCX offers an equivalent control

A window is a candidate only when the gate is on, it participates in the window cycle, it is not a utility window, and it has no parent. Its last content rect from Wine must cover a screen, or the screen below the camera housing. A window with `CanJoinAllSpaces` or `Stationary` set, or one that ignores the cycle, is never a candidate. A window that prevents app activation or has no foreground cannot enter a Space. A window already in a Space stays there while another process's modal dialog disables it. This keeps helper windows, such as the platform notice window, out of the feature. The `cn` patch `wine-cn-bilibili-join-all-spaces` also sets these bits for the Bilibili platform process.

The patch enters the Space with a deferred `toggleFullScreen:` call. It never changes the window frame inside a Space. It reposts the actual frame to Wine at most twice for one requested rect. When the rect from Wine no longer covers the screen, the patch leaves the Space. A user exit blocks automatic re-entry until the rect changes or the window is ordered out. The patch logs decisions in the `macdrv` debug channel. In a Space the close button is enabled and sends the normal Win32 close.

On a Mac with a camera housing, the patch moves the origin of Wine below the housing of the primary screen. A screen other than the primary one only trims its own housing rows at the top, so its monitor, work rectangle, and display modes exclude them. The origin does not move for that screen, and no pointer or window position of it needs a conversion. The Cocoa to Win32 flip, the raw Quartz pointer positions, the monitor and work rectangles, the desktop rectangle, and the height of every display mode of the main display all use the housing height. The main thread reads the housing height and rounds it to whole points once. It publishes the value to all threads, and posts a display change again when the value moves. AppKit reports the housing height in whole points of the current mode. The patch latches the share of the screen height per display from the initial display mode of the prefix, and a mode that Wine sets never changes it. The housing rows of every mode, of the current mode, and of the monitor are the latched share times the height, rounded up. The current mode does not change the result, so a saved mode keeps its height and still matches after a mode switch, also in a Retina mode. A display that leaves the screen list loses its latch. A process that starts while the desktop is not in its initial mode uses the share of the current mode. A request with the full mode height also matches. The mode that CoreGraphics selects does not change. This geometry follows the gate in every process of the prefix, including the notice helper. The housing height is zero on other screens, so they keep their geometry. The patch logs a warning when the Space content rectangle differs from the monitor of Wine.

The patch turns the feature off for the whole process when the program is `PlatformProcess.exe` or `PlatformProcess.original.helper.exe`, because the notice helper inherits the gate. This check does not depend on `LMISXH_AKMOCL_CN`.

## Native ARM64 patches without a section

The `native-arm64` lane carries these patches. The release verifier checks that this page names each one:

| Patch                                                         | Gate             | Default   |
| ------------------------------------------------------------- | ---------------- | --------- |
| `fex-arm64ec-restore-carried-eflags`                          | `_EFLAGS`        | on        |
| `wine-ntdll-carry-eflags-af-df`                               | `_EFLAGS`        | on        |
| `wine-ntdll-hybrid-thread-entry`                              | `_HYBRID_THREAD` | on        |
| `wine-ntdll-name-the-macos-loader-link-after-the-application` | `_LOADER_LINK`   | on        |
| `wine-winemac-name-the-application-menu-after-the-program`    | `_LOADER_LINK`   | on        |
| `wine-ntdll-promote-cx-unix-environment-variables`            | none             | always on |

The FEX patch shares `LMISXH_AKMOCL_EFLAGS` with Wine patch `0001`, and both use the same opt-out
semantics. `0001` and `0002` default on: unset or exactly `1` keeps the patch on. `0016` and `0017`
share the `LMISXH_AKMOCL_LOADER_LINK` gate. `0018` has no gate; it always runs.
