# KosmicKrisp patches

These patches apply to the Mesa KosmicKrisp Vulkan driver (`src/kosmickrisp`). It translates
Vulkan to Metal for the `native-arm64` runtime lane.

Mesa pin: `aef7195d4f0eb45087c1d3c2baa596595efe6d96` (`main`). See
[provenance.md](provenance.md).

| Number | File                                                              | Purpose                                                       | Gate variable                                                      | Default   |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------ | --------- |
| 0001   | `0001-kk-keep-the-allocation-cap-on-macOS-27.patch`               | Keep the 95% allocation cap on macOS 27                       | not applicable                                                     | always on |
| 0002   | `0002-kk-recycle-freed-BOs-in-a-device-cache.patch`               | Reuse and zero freed BOs from a device cache                  | not applicable                                                     | always on |
| 0003   | `0003-kk-attach-residency-sets-per-command-buffer.patch`          | Attach residency sets to command buffers, never to the queue  | not applicable                                                     | always on |
| 0004   | `0004-kk-give-workgroup-barriers-device-scope-when-NIR-ask.patch` | Give workgroup barriers device scope when NIR asks for it     | not applicable                                                     | always on |
| 0005   | `0005-kk-attach-drawable-residency-bound-frame-latency-and.patch` | Attach drawable residency, bound frame latency, fail fast     | `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY`                               | `2`       |
| 0006   | `0006-kk-fence-device-memory-around-global-and-image-atomi.patch` | Fence device memory around global and image atomics           | not applicable                                                     | always on |
| 0007   | `0007-kk-keep-compiled-shaders-in-the-Mesa-disk-cache-acro.patch` | Keep compiled shaders in the Mesa disk cache                  | `MESA_SHADER_CACHE_DISABLE`, `MESA_SHADER_CACHE_DIR`               | cache on  |
| 0008   | `0008-kk-isolate-the-Metal-shader-cache-and-mark-its-FDs-c.patch` | Isolate the Metal shader cache and mark its FDs close-on-exec | `LMISXH_AKMOCL_KK_METAL_CACHE`, `LMISXH_AKMOCL_KK_METAL_CACHE_DIR` | isolated  |
| 0009   | `0009-kk-compile-shaders-with-relaxed-math-mode.patch`            | Compile app shaders with relaxed math mode                    | not applicable                                                     | always on |
| 0010   | `0010-kk-emit-aligned-non-packed-vectors-for-global-loads-.patch` | Emit aligned non-packed vectors for global loads and stores   | not applicable                                                     | always on |
| 0011   | `0011-kk-deduplicate-and-compress-serialized-MSL-in-pipeli.patch` | Deduplicate and compress serialized MSL in pipeline cache     | not applicable                                                     | always on |

Patches 0001 to 0003 and 0005 fix the macOS 27 residency faults, frame pacing, and device-loss
spin. Patch 0004 fixes the GPU hang in Arknights: Endfield. Patch 0006 fixes FSR3 frame generation
memory ordering. Patches 0007 and 0008 keep shader caches warm across launches. Patch 0009 fixes
FSR3 frame generation dark-frame flicker. Patch 0010 fixes torn coherent vector queue accesses
that dropped terrain triangles. Patch 0011 compacts `VkPipelineCache` blobs so Unity saves
`vulkan_pso_cache.bin` and warm launches skip the shader warmup screen.

## 0001 Allocation cap

KosmicKrisp rejects an allocation that exceeds 95% of `recommendedMaxWorkingSetSize`
(`KK_WORKAROUND_20`). Upstream turns the cap off on macOS 27. The patch keeps it on. An
oversized allocation then fails with `VK_ERROR_OUT_OF_DEVICE_MEMORY` before it reaches the
kernel GPU driver.

## 0002 BO cache

Upstream creates a Metal heap for each BO and destroys it on free. Worker threads do this
many times per frame, so the residency set changes on almost every submit.

The patch keeps freed BOs in a device cache. A request reuses a cached BO of exactly the
aligned size whose GPU address fits the alignment. A reuse skips the allocation cap check,
because Metal already counts the cached BO. The cache holds BOs of at most 64 MB and
at most 256 MB in total. Above the total, the oldest BOs are destroyed. Imported and exported
BOs are never cached. Cached BOs stay in the residency set, so a reuse does not change it.
Reuse zeroes the BO contents so callers such as descriptor pools and query pools receive the
same zero-filled memory as fresh Metal heaps. Device destroy empties the cache.

## 0003 Residency sets per command buffer

On macOS 27 the kernel GPU driver faults with `IOGPUCommandDescriptor::prepare:
preparedBytes != requiredBytes` when the app changes a residency set that is attached to the
queue while earlier command buffers are in flight.

The patch never attaches a set to the queue. The device keeps the list of live heaps and
buffers and a generation counter that every add or remove increments. A small pool of
Metal residency sets mirrors that list. Each set records its synced generation and the
number of command buffers that still use it.

At recording end, the newest set is reused when its generation is current. Otherwise the
oldest idle set is rebuilt: remove all allocations, add the live ones, commit. When no set is
idle, the pool grows. A set with command buffers in flight is never changed.

A command buffer takes its set and calls `useResidencySet:` just before it ends recording.
Metal silently ignores the call after `endCommandBuffer`, so the set must be declared
before it. The command buffer holds the set until its completion handler releases it, or
until a reset when it was never committed. An allocation created after a command buffer
ends is not in that command buffer's set.

A Metal residency set retains its allocations. A freed BO stays alive until every set that
held it is rebuilt or destroyed.

## 0004 Device scope barriers

Metal has no barrier that orders memory across threadgroups. `threadgroup_barrier()` and
`simdgroup_barrier()` order memory only at their own scope. NIR can ask for more: a barrier
with workgroup or subgroup execution scope and device or queue family memory scope.
`nir_to_msl.c` dropped the device scope and emitted only the Metal barrier.

A shader that passes work between threadgroups through a storage buffer then never sees the
writes of the other group. In Arknights: Endfield, a work queue kernel spun on empty slots
and hung the GPU.

The patch emits `atomic_thread_fence(<modes>, memory_order_seq_cst,
thread_scope_device)` before and after such a barrier. The modes are the global, storage
buffer, and image modes of the barrier. A barrier with no such mode gets no fence. The patch
is always on and has no switch.

## 0005 Drawable residency, frame latency, and device loss

Core Animation mutates the `CAMetalLayer` residency set while earlier command buffers are in
flight, and `oldSwapchain` recreation detaches the shared set from the queue. The patch leaves
`get_mtl4_command_queue` unset so WSI never attaches the layer set to the queue. Instead, WSI
records the drawable present before `EndCommandBuffer`, and each command buffer makes its own
drawable texture resident through a private residency set that never changes after commit.

On a 3-drawable `IMMEDIATE` swapchain, uncapped acquire lets the CPU queue faster than the GPU
finishes and creates a frame-time sawtooth. The patch counts presented frames whose GPU work
has not yet completed and waits before acquire when the count reaches the cap.
`LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` sets the cap (default `2`; `0` turns the cap off;
negative or non-numeric values fall back to `2`).

After a device loss, submit, acquire, and present return `VK_ERROR_DEVICE_LOST` at once. A
skipped submit or present drops its drawables. The acquire path sleeps 4 ms so a retrying
display link does not spin a core.

## 0006 Atomic device fences

FidelityFX SPD, which FSR3 uses, has a last-group pattern. The last workgroup reads what
the other groups wrote to a coherent image. It orders those reads only with a relaxed
atomic on a global counter. Metal orders nothing between the image write and that atomic.
Frame generation then showed stripes.

The patch emits a device-scope `seq_cst` fence over device and texture memory before and
after every global atomic, bindless image atomic, and `ACCESS_ATOMIC` global load or store.
Shared atomics get no fence. The patch has no switch.

## 0007 Shader disk cache

Upstream creates no disk cache for the physical device. The pipeline cache has nowhere to
store serialized shaders, so every launch repeats the NIR to MSL compile for each pipeline.

The patch creates the disk cache. It keys the cache by the driver build ID and the position
invariance setting, so a rebuilt driver never loads MSL from an older compiler. The patch
also creates the device pipeline cache that the runtime uses when the application passes
none. Deserialization checks the lengths, NUL terminators, and stage of each shader. A
damaged entry fails, and the shader compiles again.

Set `MESA_SHADER_CACHE_DISABLE=1` to turn the cache off. `MESA_SHADER_CACHE_DIR` moves it.
Both work as they do for other Mesa drivers.

## 0008 Metal shader cache isolation and FD_CLOEXEC

Apple Metal locks the lowest unlocked `libraries[N].data` shard in a process's shader cache
directory. It reads only that shard and never reads sibling shards. When multiple Wine
processes share `org.winehq.wine/com.apple.metal`, background processes hold lower shards.
A game then lands on a different shard between launches and recompiles its Metal libraries.

Apple Metal also opens `libraries.data` and `libraries.list` without `O_CLOEXEC`. Child
processes spawned by the game inherit those file descriptors and keep slot 0 locked if they
outlive the game or if the game restarts in-session.

The patch resolves `MTLSetShaderCachePath` and `MTLGetShaderCachePath` with `dlsym`. In
`kk_CreateInstance`, before `MTLCopyAllDevices()` latches the default cache path, it moves
named Vulkan applications to `$(getconf DARWIN_USER_CACHE_DIR)kk/<app>/com.apple.metal`,
where `<app>` is the sanitized `VkApplicationInfo.pApplicationName`. Unnamed instances stay
on the default Metal cache, so helper or probe processes do not lock a named application's
shard. After the first Metal library compiles, the driver enumerates its open vnode FDs
under the active Metal shader cache directory and marks them `FD_CLOEXEC` once per process.

`LMISXH_AKMOCL_KK_METAL_CACHE` defaults on (unset or `1`). Any other value turns both cache
isolation and `FD_CLOEXEC` marking off. `LMISXH_AKMOCL_KK_METAL_CACHE_DIR` sets an explicit
cache directory (absolute, or relative to `DARWIN_USER_CACHE_DIR`). With
`LMISXH_AKMOCL_KK_TRACE=1`, the driver logs `metal-cache` and `metal-cache-cloexec` lines.

## 0009 Relaxed math mode

Upstream compiles compute, vertex, and fragment libraries with `MTL_MATH_MODE_FAST`. That mode
sets LLVM `ninf` and `nnan` across the translation unit. Operations with `+/-INFINITY` or `NAN`
operands then fold to LLVM `poison`.

In FSR3 frame generation (`ffx_frameinterpolation_pass`), `SrgbToLinear` computes
`saturate((c - 0.04045) * (-INFINITY))`. Under `MTL_MATH_MODE_FAST`, the multiply folds to
`poison` and `saturate(poison)` evaluates to `1.0`, which forces every interpolated pixel onto
the dark linear branch `c / 12.92`. Per-statement `#pragma METAL fp math_mode(relaxed)` does not
fix inlined `metal::` builtins such as `saturate()`, because they keep `fast` (`ninf`/`nnan`)
from the library's compile options.

The patch switches app-shader compilation in `kk_shader.c` from `MTL_MATH_MODE_FAST` to
`MTL_MATH_MODE_RELAXED` and keeps `MTL_MATH_FLOATING_POINT_FUNCTIONS_FAST`. Relaxed math keeps
aggressive optimizations (`reassoc`, `nsz`, `arcp`, `contract`, `afn`, and fast fp32 math
functions) and preserves infinities and NaNs. The patch is always on and has no switch.

## 0010 Aligned global vector accesses

Upstream casts every vector `load_global` and `store_global` pointer to a `packed_*` Metal type
with element alignment. Apple's Metal compiler then splits a `packed_uint2` access into two
separate 32-bit `@air.load/store.device_coherent.i32` operations.

In Arknights: Endfield's LEB terrain subdivision compute kernel (`40d12fd62af956ac`), threadgroups
pass `(patch_id, leb_heap_index)` `uint2` items through a device-coherent work queue
(`align_mul=8, align_offset=0`), initialized to `(0xFFFFFFFF, 0xFFFFFFFF)`. Consumer threads poll
only `v.x != 0xFFFFFFFFu`. Split 32-bit operations let a consumer observe the producer's new `.x`
paired with the stale `0xFFFFFFFFu` `.y`, which drops that terrain triangle for the frame and
leaves flickering black right-triangles on the ground.

The patch emits non-packed Metal vectors for 2- and 4-component `load_global` and full-writemask
`store_global` operations when NIR guarantees natural vector alignment (`nir_intrinsic_align >=
num_components * bit_size / 8`). It keeps `vec3` accesses packed because non-packed Metal `vec3`
has 4-component size and alignment. It keeps partial-writemask `store_global` accesses packed
because AIR lowers partial writes on non-packed device vectors to a non-atomic read-modify-write.
The patch is always on and has no switch.

## 0011 Compact pipeline cache serialization

Upstream copies non-vertex graphics stage MSL (`FRAGMENT`, `TESS_CTRL`, `TESS_EVAL`, `GEOMETRY`,
and `gs_main`) onto the vertex shader in `gather_graphics_pipeline_create_info()` while keeping
and serializing the duplicate uncompressed MSL on each non-vertex stage. On Arknights: Endfield
(~24.5k shaders), `vkGetPipelineCacheData()` reached 3.23 GiB. Because 3.23 GiB exceeds
`INT_MAX` (2 GiB), Unity's single-call `fwrite()` failed with `EINVAL` and truncated
`vulkan_pso_cache.bin` to 4 KiB. On the next launch, `GetPipelineCacheLoadResult()` failed and
forced a full shader warmup screen.

The patch moves non-vertex graphics stage MSL ownership onto the vertex shader and serializes
only `kk_shader_info` for non-vertex graphics stages. After Metal pipeline compilation succeeds,
it compresses stored MSL in place with zlib level 1 (`Z_BEST_SPEED`, linking system `libz`) and
trims the allocation. `kk_msl_new_library()` inflates compressed MSL into a temporary buffer only
when creating a `MTLLibrary`, and `kk_deserialize_shader()` validates `stage` and
`additional_stages_bits`. The patch is always on and has no switch.

## Investigation log

### 2026-11-29

1. The kernel prepare fault was off by exactly one drawable. It had two causes: the layer set
   was detached on swapchain recreation, and Core Animation mutated the layer set in flight.
   Per-command-buffer drawable residency fixed both and stopped the WindowServer freezes.
2. The game then reached gameplay for 2 to 3 frames.
3. The memory-pressure theory was rejected. DXMT runs under equal pressure.
4. A GPU hang remained. The kernel logged `AGX: Channel error 2`, and Metal reported
   `kIOGPUCommandBufferCallbackErrorTimeout` after about 15.5 s.

### 2026-11-30

1. A residency set attached to the queue races command buffer preparation. The kernel
   `IOGPUCommandDescriptor::prepare` faults on a half-applied set commit. Per-command-buffer
   sets are safe.
2. Hang instrumentation named the kernel `cs:a4d6ecae71cb1b11`, a work queue shared across
   threadgroups through a storage buffer.
3. Root cause: `nir_to_msl.c` dropped the device memory scope of workgroup barriers, so only
   threadgroup memory was ordered. Adding device-scope fences resolved the GPU hang and let
   Arknights: Endfield run on Vulkan.

### 2026-12-06

1. Concurrent disjoint Metal shader compile tests proved that Metal reads only the single
   `libraries[N].data` shard a process locks and never reads sibling shards.
2. Patch 0008 isolates each named Vulkan application into `kk/<app>/com.apple.metal` and
   marks open Metal cache FDs `FD_CLOEXEC` after the first library compiles.
3. Testing with FSR3 frame generation showed that the earlier default `MAX_FRAME_LATENCY=1`
   throttle starved the 3-drawable pipeline and caused black frames every second frame.
   Removing the cap completely caused a 44 FPS sawtooth on `IMMEDIATE` present mode.
4. The series was rebased to Mesa `aef7195d` and pruned from 12 patches to 8: the superseded
   queue-residency commit patch, the event tracer, the layer residency fallback, and the hang
   debugger were removed. Patch 0002 zeroes recycled BOs on reuse, patch 0005 keeps
   `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` with default `2`, and patch 0006 also fences
   `ACCESS_ATOMIC` global loads and stores.
5. Restoring `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY=2` recovered flat 76 to 80 FPS pacing. With
   TAAU upscaling and FSR3 frame generation off, flicker stopped completely (60 FPS flat, app
   memory dropped from 37 GB to 23.7 GB). With FSR3 frame generation on, occasional dark 3D
   frames (`~0.32x` sRGB, UI unchanged) remain; diagnostic runs ruled out Metal 4 encoder
   barriers and `FIFO` present mode as the cause.

### 2026-12-07

1. A labelled Metal GPU capture traced the dark 3D frames to `ffx_frameinterpolation_pass`
   (`cs:f8549dfc393fccbf`): its real-frame inputs were bright, its interpolated output was dark,
   and bind logs ruled out memory aliasing across all FSR3 and render targets.
2. Compiling the dumped MSL with `-fmetal-math-mode=fast` showed LLVM `ninf` folding
   `(c - 0.04045) * (-INFINITY)` to `float poison` at all four `SrgbToLinear` sites. The
   resulting `LinearToSrgb(c / 12.92)` matched the captured dark pixels to the LSB.
3. Patch 0009 switches app-shader compilation to `MTL_MATH_MODE_RELAXED`. Live testing in
   Arknights: Endfield confirmed that FSR3 frame generation renders without dark-frame flicker.
4. Tracing the flickering black ground triangles in `gpudebug` and inspecting the dumped NIR for
   the LEB terrain work-queue kernel (`40d12fd62af956ac`) showed naturally-aligned `uint2`
   coherent queue accesses (`align_mul=8, align_offset=0`) lowered to `packed_uint2` and split by
   Metal into two 32-bit coherent ops. An end-to-end Vulkan coherent `uvec2` producer-consumer
   test on Apple M4 reproduced torn reads (`got_y=0xffffffff`, 288 torn in 3.27M ops) before the
   fix and reported 0 torn reads after.
5. Patch 0010 emits non-packed vectors for naturally-aligned 2- and 4-component global loads and
   full-writemask stores. Live testing in Arknights: Endfield confirmed the flickering black
   ground triangles are gone.
6. Disassembling `UnityPlayer.dll` and `GameAssembly.dll` showed that Arknights: Endfield skips
   the shader warmup screen when `GetPipelineCacheLoadResult()` returns `1`, and that
   `vulkan_pso_cache.bin` truncated at 4 KiB because `vkGetPipelineCacheData()` returned 3.23 GiB
   (`> INT_MAX`), failing `fwrite()`. Fresh-process M4 benchmarks showed Apple Metal 4's built-in
   shader cache already builds 300 warm graphics PSOs in 13.8 ms multi-threaded (faster than
   `MTL4Archive` at 22.2 ms).
7. Patch 0011 drops duplicate non-VS MSL and compresses stored MSL in place with zlib level 1.
   `vulkan_pso_cache.bin` shrank from 3.23 GiB to 935.0 MiB with zero write errors, and live
   warm launches in Arknights: Endfield skip the shader warmup screen.

## Apply and build

`scripts/lanes/arm64_mesa.py` builds a portable `libvulkan_kosmickrisp.dylib` in two stages:

1. Host stage: build and install `mesa_clc` and `vtn_bindgen2` against Homebrew LLVM,
   SPIRV-LLVM-Translator, and SPIRV-Tools. The `build-arm64` workflow caches this stage by
   Mesa commit and LLVM version.
2. Target stage: build `libvulkan_kosmickrisp.dylib` with `-Dmesa-clc=system`,
   `-Dllvm=disabled`, `-Dspirv-tools=disabled`, `-Dzstd=disabled`, and `-Dxmlconfig=disabled`
   at `MACOSX_DEPLOYMENT_TARGET=26.5`.

The shipped `libvulkan_kosmickrisp.dylib` links only Apple system libraries and frameworks.
`scripts/lanes/arm64_mesa.py` rewrites `kosmickrisp_mesa_icd.aarch64.json` to use the
relocatable path `../../../lib/libvulkan_kosmickrisp.dylib` and ad-hoc signs the library.

## Integration status

`runtime.lock.json` pins `lanes.native-arm64.sources.mesa` and all eleven patches in
`patches/kosmickrisp/`. Run `just prepare native-arm64 --component mesa` to verify that the
series applies cleanly. The `native-arm64` lane builds and bundles the patched driver in
`Runtime/lib/libvulkan_kosmickrisp.dylib`. See [provenance.md](provenance.md).
