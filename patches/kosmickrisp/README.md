# KosmicKrisp patches

These patches apply to the Mesa KosmicKrisp Vulkan driver (`src/kosmickrisp`). It translates
Vulkan to Metal for the `native-arm64` runtime lane.

Mesa pin: `c47fac21994e67d5fce5da4f79627a3088e9a5b2` (`main`). See
[provenance.md](provenance.md).

| Number | File                                                              | Purpose                                                                 | Gate variable                                                              | Default   |
| ------ | ----------------------------------------------------------------- | ----------------------------------------------------------------------- | -------------------------------------------------------------------------- | --------- |
| 0001   | `0001-kk-keep-the-allocation-cap-on-macOS-27.patch`               | Keep the 95% allocation cap on macOS 27                                 | not applicable                                                             | always on |
| 0002   | `0002-kk-recycle-freed-BOs-in-a-device-cache.patch`               | Reuse and zero freed BOs from a device cache                            | not applicable                                                             | always on |
| 0003   | `0003-kk-attach-residency-sets-per-command-buffer.patch`          | Attach residency sets to command buffers, never to the queue            | not applicable                                                             | always on |
| 0004   | `0004-kk-give-workgroup-barriers-device-scope-when-NIR-ask.patch` | Give workgroup barriers device scope when NIR asks for it               | not applicable                                                             | always on |
| 0005   | `0005-kk-attach-drawable-residency-bound-frame-latency-and.patch` | Attach drawable residency, bound frame latency, fail fast               | `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY`                                       | `2`       |
| 0006   | `0006-kk-fence-device-memory-around-global-and-image-atomi.patch` | Fence device memory around global and image atomics                     | not applicable                                                             | always on |
| 0007   | `0007-kk-keep-compiled-shaders-in-the-Mesa-disk-cache-acro.patch` | Keep compiled shaders in the Mesa disk cache                            | `MESA_SHADER_CACHE_DISABLE`, `MESA_SHADER_CACHE_DIR`                       | cache on  |
| 0008   | `0008-kk-isolate-the-Metal-shader-cache-and-mark-its-FDs-c.patch` | Isolate the Metal shader cache and mark its FDs close-on-exec           | `LMISXH_AKMOCL_KK_METAL_CACHE`, `LMISXH_AKMOCL_KK_METAL_CACHE_DIR`         | isolated  |
| 0009   | `0009-kk-compile-shaders-with-relaxed-math-mode.patch`            | Compile app shaders with relaxed math mode                              | not applicable                                                             | always on |
| 0010   | `0010-kk-emit-aligned-non-packed-vectors-for-global-loads-.patch` | Emit aligned non-packed vectors for global loads and stores             | not applicable                                                             | always on |
| 0011   | `0011-kk-deduplicate-and-compress-serialized-MSL-in-pipeli.patch` | Deduplicate and compress serialized MSL in pipeline cache               | not applicable                                                             | always on |
| 0012   | `0012-util-make-the-emulated-barrier-return-from-one-seria.patch` | Return from one serial thread in the emulated barrier                   | not applicable                                                             | always on |
| 0013   | `0013-kk-make-a-copy-stage-barrier-also-wait-for-compute-d.patch` | Make a copy-stage barrier also wait for compute dispatches              | not applicable                                                             | always on |
| 0014   | `0014-kk-release-large-Metal-4-command-allocators-instead-.patch` | Release large Metal 4 command allocators instead of pooling them        | not applicable                                                             | always on |
| 0015   | `0015-kk-declare-MSL-values-where-they-are-defined-not-all.patch` | Declare MSL values where they are defined                               | not applicable                                                             | always on |
| 0016   | `0016-kk-use-per-lane-atomic-operands-after-subgroup-loops.patch` | Use per-lane atomic operands after subgroup loops                       | `MESA_KK_DISABLE_WORKAROUNDS=21`                                           | always on |
| 0017   | `0017-wsi-metal-make-the-surface-and-its-swapchains-keep-a.patch` | Keep a reference to the `CAMetalLayer` in surface and swapchain         | not applicable                                                             | always on |
| 0018   | `0018-kk-report-the-GPU-a-prefix-asks-for-except-to-vkd3d.patch`  | Report a configured GPU identity and NVIDIA driver version              | `LMISXH_AKMOCL_KK_GPU_VENDOR_ID`, `_DEVICE_ID`, `_NAME`, `_DRIVER_VERSION` | off       |
| 0019   | `0019-kk-MetalFX-temporal-scaler-as-a-command-for-DLSS-sup.patch` | Encode a DLSS super resolution request with the MetalFX temporal scaler | not applicable (acts on a request)                                         | always on |
| 0020   | `0020-kk-advertise-NVIDIA-Streamline-extensions-and-four-g.patch` | List `VK_NV_low_latency{,2}`, `VK_NVX_*`, Win32 handle extensions and four queues on a reported NVIDIA GPU | `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` | off |
| 0021   | `0021-kk-MetalFX-frame-interpolator-as-a-command-for-DLSS-.patch` | Encode a DLSS frame generation request with the MetalFX frame interpolator | `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` | off |
| 0022   | `0022-kk-count-a-present-as-in-flight-only-when-the-GPU-ca.patch` | Count a present as in flight only when the GPU can finish it | `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` (patch 0005) | on |
| 0023   | `0023-kk-stop-bounding-the-frames-in-flight-when-a-present.patch` | End the frame-latency bound of a swapchain when a present stays incomplete for 100 ms | `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` (patch 0005) | on |
| 0024   | `0024-kk-wsi-take-drawables-at-present-and-show-the-latest.patch` | Take drawables at present, clamp layer drawable count to 2 or 3, and show the latest deferred present from the fetch queue as soon as a drawable frees | none | on |
| 0025   | `0025-kk-reproject-the-screen-edges-of-an-interpolated-fra.patch` | Reproject the screen edges of an interpolated frame from the current and previous frame, with screen-fixed shading estimated online | `LMISXH_AKMOCL_KK_FI_EDGE_FIX=0`, `LMISXH_AKMOCL_KK_FI_EDGE_VIGNETTE=0` | on |

Patches 0001 to 0003 and 0005 fix the macOS 27 residency faults, frame pacing, and device-loss
spin. Patch 0004 fixes the GPU hang in Arknights: Endfield. Patch 0006 fixes FSR3 frame generation
memory ordering. Patches 0007 and 0008 keep shader caches warm across launches. Patch 0009 fixes
FSR3 frame generation dark-frame flicker. Patch 0010 fixes torn coherent vector queue accesses
that dropped terrain triangles. Patch 0011 compacts `VkPipelineCache` blobs so Unity saves
`vulkan_pso_cache.bin` and warm launches skip the shader warmup screen.

Patches 0012 to 0017 are ports from FineWine and Mach9's Mesa fork. Patch 0012 fixes the
emulated thread barrier. Patch 0013 fixes a stale-buffer hang in vkd3d-proton's query gather.
Patch 0014 returns command allocator memory. Patch 0015 shortens compiles of large shaders.
Patch 0016 works around a Metal compiler fault. Patch 0017 fixes a dangling layer pointer.
None of them has run in a game yet.

Patches 0018 and 0019 give Arknights: Endfield on Vulkan DLSS Super Resolution, backed by MetalFX.
They derive from FineWine patches `0021` and `0019`. They carry no frame generation. Patches 0020 to 0025 are the runtime's own. Patch 0020 lets Streamline's interposer take the game's Vulkan device. Patch 0021 adds frame generation. Patch 0022 fixes the frame-latency bound for Streamline's two presents per frame. Patch 0023 ends the frame-latency wait when a present stalls. Patch 0024 takes drawables at present, clamps the layer drawable count, and shows the latest deferred present when a drawable frees. Patch 0025 hides the screen-edge artifacts of the interpolated frame. [DLSS on Vulkan](#dlss-on-vulkan) shows how the pieces connect.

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

## 0012 Serial thread barrier

macOS has no `pthread_barrier`. Mesa's emulated `util_barrier` returned true from every thread
and let a thread enter the next wait while others still left the previous one. The patch
returns true only from the thread that completed the barrier, as `pthread_barrier_wait` does
with `PTHREAD_BARRIER_SERIAL_THREAD`. It keeps new waiters out until all threads have left.

Origin: Mach9's Mesa fork (`athei/mesa`, branch `macos-patched`), commit `0349fadc59b9`
"util: Make the emulated barrier return to one serial thread". It carried the change through
FineWine patch `0012`.

## 0013 Copy-stage barrier waits for dispatches

KosmicKrisp runs `vkCmdUpdateBuffer` and `vkCmdFillBuffer` as compute dispatches. The stage map
turned `VK_PIPELINE_STAGE_2_COPY_BIT` into the blit stage only. vkd3d-proton uploads its query
gather map with `vkCmdUpdateBuffer` and orders it against the gather shader with a copy to
compute barrier. Both dispatches then shared one compute encoder with no barrier between them,
and `cs_resolve_query` could read a stale map. A stale map can form a cycle, so the dispatch
never ends and the GPU times out.

The patch maps `COPY_BIT` to the blit and dispatch stages, as `ALL_TRANSFER` and `CLEAR`
already do. The cost is one extra dispatch barrier where an application orders copy work.

Origin: FineWine patch `0030`, found on Control Resonant. FineWine had not confirmed it in the
game when it wrote the patch.

## 0014 Release large command allocators

A Metal 4 command allocator keeps the high-water size of its command heaps, and `reset` does not
return memory. KosmicKrisp pooled allocators per command pool and released them only when the
pool died or was reset with `RELEASE_RESOURCES`. It also returned an allocator to the pool at the
end of recording, so other command buffers shared it while the first was still pending.

A command buffer now keeps its allocator until it is reset or freed. Vulkan forbids both while
the buffer is pending, so the allocator can then be reset or released safely. The pool keeps
allocators up to 64 MB. Bigger ones stay pooled until they are 10 s old. They are then released
when they come back, or when a sweep finds them idle. The sweep runs at most once per second
and only when an allocator comes back. A pool holds at most 32 allocators. `vkTrimCommandPool`
also releases pooled allocators and Metal command buffers. The limits are constants in
`kk_cmd_pool.h`. The patch has no switch.

Origin: FineWine patch `0032`. Upstream measured it on an Apple M3 with a native test under
`MTL_DEBUG_LAYER=1`. Control Resonant held 17 GB of `IOAccelerator` memory in about 385,000
regions after its frames. The patch drops FineWine's `FW_KK_ALLOCATOR_*` switches and logging.

## 0015 MSL values declared at their definition

`nir_to_msl` declared every SSA value at the top of the entry point. A large D3D12 fragment
shader with 6.3 MB of MSL then had 55,000 locals in one function, and Metal's compiler spent
most of its time on them. The patch declares a value where it is defined when every use sits
inside the control flow node (loop, if, or function) of its block. Other values, texture handles,
and values without an MSL type keep the declaration at the top. A value whose ALU instruction
gets a `math_mode` pragma is declared just before that scope. This works with patch 0009 as is.

Origin: FineWine patch `0041`. FineWine measured `newLibraryWithSource` on that shader at 22 s
before and 12 s after, with about 10% less MSL. The Meson build does not compile MSL, so the
generated shaders are untested here.

## 0016 Per-lane atomic operands after subgroup loops

`KK_WORKAROUND_21` covers two Metal compiler faults around loops with subgroup operations.

1. When lanes leave such a loop in different iterations, an atomic whose value is the loop
   counter is combined as if every lane had the same value. Atomic add gave 262144 instead of
   759691 in a pure Metal test. The new NIR pass `msl_nir_subgroup_loops.c` passes the value
   through `simd_shuffle(value, own lane)`. It only touches compute and fragment shaders, from
   the start of the outermost such loop onwards, and only divergent values or values computed
   in a loop.
2. A subgroup operation in a branch that ends in a `break` runs after the loop for every lane.
   Such breaks now get the always-true condition of `KK_WORKAROUND_9` in every shader, but only
   when the branches between the break and its loop hold a subgroup operation.

`MESA_KK_DISABLE_WORKAROUNDS=21` turns both parts off.

Origin: FineWine patch `0027`. FineWine's own tests fail without the pass and pass with it. It
did not check Control Resonant, other Apple GPUs, or the Vulkan CTS. The patch drops the
`FW_KK_ATOMIC_WA` switch. FineWine's version had an exception for the lock loops of its own
64-bit atomic lowering. This series has no such lowering, so the exception is gone.

## 0017 Layer reference in surface and swapchain

`vkCreateMetalSurfaceEXT` stored the `CAMetalLayer` pointer without retaining it, and
swapchains used it through the surface. Wine releases its views and layers when a window goes
away. The surface and its swapchains then held a dangling pointer, and destroy, acquire, and
present messaged it. The surface and each swapchain now retain the layer. A swapchain whose
images fail to create also removes the layer residency set from the queue again. KosmicKrisp
does not set `get_mtl4_command_queue`, so that path stays unused here.

Origin: Mach9's Mesa fork, commit `4bf713941b3c` "wsi/metal: Keep a reference to the
CAMetalLayer of a surface", through FineWine patch `0014`. The patch keeps the present path of
patch 0005, which compares the layer size with the swapchain extent.

## 0018 Reported GPU

Programs offer DLSS only on an NVIDIA adapter. The patch lets a prefix choose what
`VkPhysicalDeviceProperties` reports. Four variables each replace one value. An unset or
malformed variable changes nothing.

| Variable                              | Format                                       | Replaces        |
| ------------------------------------- | -------------------------------------------- | --------------- |
| `LMISXH_AKMOCL_KK_GPU_VENDOR_ID`      | hexadecimal, for example `10de`              | `vendorID`      |
| `LMISXH_AKMOCL_KK_GPU_DEVICE_ID`      | hexadecimal, for example `2c02`              | `deviceID`      |
| `LMISXH_AKMOCL_KK_GPU_NAME`           | text                                         | `deviceName`    |
| `LMISXH_AKMOCL_KK_GPU_DRIVER_VERSION` | decimal `major.minor[.secondary[.tertiary]]` | `driverVersion` |

The driver version uses NVIDIA's Vulkan encoding: `major << 22 | minor << 14 | secondary << 6 |
tertiary`. The limits are 1023, 255, 255, and 63. NVIDIA driver `581.15` is
`581 << 22 | 15 << 14`, which is `2437136384`. Streamline requires NVIDIA driver 512.15 or newer.
Unity also compares the version with its own list.

The values go into the physical device properties. The pipeline cache header then carries the
same vendor and device ID that the application sees, and Unity keeps its cache. The vendor
change invalidates `vulkan_pso_cache.bin` once. `driverID` stays `VK_DRIVER_ID_MESA_KOSMICKRISP`.

An instance whose engine name is `vkd3d` (vkd3d-proton and Wine's vkd3d) always sees the real
GPU. A Direct3D 12 device has no vendor of its own. vkd3d-proton treats vendor `0x10de` as
NVIDIA hardware. It then skips SSBO alignment the driver asks for, binds constants through push
descriptors, and rewrites descriptor heaps. None of that fits Apple's GPU.

Origin: FineWine patch `0021`. This version adds the driver version and renames the variables.

## 0019 MetalFX temporal scaler

DLSS Super Resolution maps to `MTL4FXTemporalScaler`. The work must go into the program's own
command buffer, which is KosmicKrisp's. Wine's Vulkan layer passes through only calls that
Vulkan defines. So `nvngx.dll` sends the request as `vkCmdPushConstants` with a null layout and
the stage flags `0x584D5746` ("FWMX"). The payload is `struct kk_metalfx_request` (96 bytes) in
`kk_cmd_metalfx.c`. The runtime's DXMT patch `0002` declares the same struct in
`nvngx_vulkan.cpp`. Change both together. The struct only grows at its end, and `size` tells
how much the sender knows.

- **Operations.** `1` upscales one frame. `2` releases the effect of a feature ID.
- **Interception.** `kk_CmdPushConstants2KHR` checks for the marker before it reads the layout.
  Without that, the stage bits made the driver copy 96 bytes into the graphics push constants
  and Mesa's command recorder dereference the null layout.
- **Replay.** KosmicKrisp records each command a second time, because a Metal command buffer
  submits once. `vk_cmd_queue_gen.py` takes a reference on the layout of every recorded push
  constants call. The patch makes it skip `VK_NULL_HANDLE`, which `VK_KHR_maintenance6` allows.
  A request in a resubmitted or secondary command buffer then replays like any command.
- **Effects.** The device keeps one effect per feature ID. The scaler covers the whole colour
  texture. The render subrect of a frame goes into `inputContentWidth` and `inputContentHeight`
  and never rebuilds the effect. The scaler enables dynamic resolution over the scale range
  the device reports, and a subrect below the largest scale is raised to it. A change of size,
  format, or creation flag makes a new effect and resets its history.
- **Output.** MetalFX writes only into private textures. KosmicKrisp images live in shared
  heaps. The patch renders into an owned private texture and copies the result across.
- **Fallback.** Without depth or motion, or when MetalFX refuses the sizes or formats, the
  driver scales the colour in use to the whole output with its own filtered `vkCmdBlitImage2`.
  The driver log warns once. An output that cannot be a render target gets a plain copy.
- **Ordering.** Metal 4 tracks no hazards, and MetalFX opens its own encoders. The driver ends
  its encoders, opens one that waits for every earlier queue stage, copies four bytes so Metal
  keeps the wait, and updates a fence. MetalFX waits for that fence and updates it again. The
  next encoder starts with a barrier after every queue stage.
- **Lifetime.** Metal 4 command buffers do not retain what they use. Each encode hands back a
  reference to the scaler, the owned texture, the residency set, the fence, and any 2D view of an
  array texture. The command buffer drops them when it is reset or destroyed.
- **Marker.** `driverInfo` ends in `, AKMOCL MetalFX` only where `MTL4FXTemporalScaler` exists.
  `nvngx.dll` looks for it before it reports Super Resolution as available.

The patch leaves out FineWine's frame interpolation, its spatial swapchain upscale, and the
retirement ring for released effects. The ring is dead weight, because command buffers hold
their own references.

KosmicKrisp exposes `VK_KHR_timeline_semaphore` and `VK_KHR_push_descriptor`. Streamline's
interposer adds both to every device it creates. The native test checks that they are present.

Native check: `tests/native/kosmickrisp-metalfx.c` loads the built driver and covers the request,
a replayed command buffer, a render subrect, and the fallback. See
[Native MetalFX check](../../docs/testing.md#native-metalfx-check).

Origin: FineWine patch `0019`, including its review fixes of 2026-11-30.

## DLSS on Vulkan

1. Endfield loads Streamline's `sl.interposer.dll`, which wraps `vkCreateInstance` and
   `vkCreateDevice`. `sl.dlss.dll` requires vendor `0x10de` and an NVIDIA driver version
   (patch 0018).
2. Streamline loads `nvngx.dll` from `C:\windows\system32`. It is built from the DXMT patches.
3. `nvngx.dll` records the marker request in the game's command buffer (patch 0019).
4. KosmicKrisp encodes `MTL4FXTemporalScaler`.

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

### 2026-12-08

1. The Mesa pin moved from `aef7195d` to `c47fac21994e` (`main`, 2026-12-08). Of the commits
   since `aef7195d`, only `a3828c34` "drop support for VK_KHR_portability_subset" touches
   `src/kosmickrisp`, `src/vulkan/wsi`, or `src/util`. The 11 patches applied by cherry-pick
   with no conflicts, and none of them is superseded.
2. Patches 0012 to 0017 are new. They come from the FineWine repository
   (`stoicswe/Endfield_FineWine`, commit `59b13b0`) and, for 0012 and 0017, from Mach9's Mesa
   fork. FineWine's series assumes its own transform feedback, device generated commands, and
   diagnostics, so each port keeps only the change. The FineWine switches and log lines are gone.
3. Two FineWine patches are not ported. Patch `0015` (presents the compositor holds are not
   waited on) rests on FineWine patch `0013`, a FIFO pacing change with its own refresh rate query
   on the main thread and an unshown-present counter. About 85 lines of `0015` use them, so it
   cannot stand alone. FineWine patch `0016` (layer residency set per blit) contradicts patch
   0005. The layer residency set stays out of use, because Core Animation changes it in flight
   and that faulted the macOS 27 kernel.
4. The series builds. The Meson build does not compile MSL or run the GPU.
5. A live run in Arknights: Endfield with the full series reached gameplay after a cold shader
   compile. The second launch compiled no shaders.
6. Patches 0018 and 0019 add DLSS Super Resolution plumbing. A native Vulkan test
   (`tests/native/kosmickrisp-metalfx.c`) on an Apple M4 puts the 64-pixel square at 96..159 of
   256 at 192..319 of 512, also with `MTL_DEBUG_LAYER=1`. A command buffer recorded once and
   submitted twice gives the same result. The fallback blit scales a 224-pixel subrect to all of
   the output. No game has run with them.

## 0020 Streamline extensions and queues

Arknights: Endfield sends `vkCreateDevice` through Streamline's interposer only when the adapter
has vendor `0x10de` (patch 0018) and `vkEnumerateDeviceExtensionProperties` lists
`VK_NV_low_latency`. Streamline then enables `VK_NV_low_latency2`, `VK_NVX_binary_import`,
`VK_NVX_image_view_handle`, `VK_KHR_external_memory_win32`, and `VK_KHR_external_semaphore_win32`,
and requests additional graphics and compute queues. Device creation fails if any requested
extension or queue is missing.

The driver lists these extensions and extra queues only while `LMISXH_AKMOCL_KK_GPU_VENDOR_ID` is
`10de` and the instance's engine is not `vkd3d`. Without that gate, neither the extension list nor
the queue count changes.

- **`VK_NV_low_latency` / `VK_NV_low_latency2`.** `vkLatencySleepNV` signals the timeline semaphore
  to `value` at once through `vk_common_SignalSemaphore`; `vkSetLatencySleepModeNV` returns
  `VK_SUCCESS`; `vkSetLatencyMarkerNV` and `vkQueueNotifyOutOfBandNV` are no-ops;
  `vkGetLatencyTimingsNV` sets `timingCount` to 0.
- **`VK_NVX_binary_import` / `VK_NVX_image_view_handle`.** Implemented as stubs (`vkCreateCuModuleNVX`
  and `vkCreateCuFunctionNVX` return `VK_ERROR_INITIALIZATION_FAILED`; handle queries return 0).
- **Win32 handle extensions and four queues.** Lists `VK_KHR_external_memory_win32` and
  `VK_KHR_external_semaphore_win32` (Wine's `win32u` strips them before host `vkCreateDevice`) and
  exposes four queues in family 0, each with its own `MTLCommandQueue`, command pool, and re-record
  state synchronized via Metal shared events.

Native check: `tests/native/kosmickrisp-low-latency.c`. See
[Native low latency check](../../docs/testing.md#native-low-latency-check).

Origin: the runtime's own change.

## 0021 MetalFX frame interpolator

DLSS Frame Generation is NGX feature 11. Streamline records its evaluate into a command buffer of
the game's Vulkan device, which is this driver's. DXMT's `nvngx.dll` sends operation 3 of the
request from patch 0019 (`vkCmdPushConstants` with a null layout and stage flags `0x584D5746`). The
request grows to 152 bytes; the first 96 bytes keep their layout.

Operation 3 encodes `MTL4FXFrameInterpolator`:

- **One interpolator per feature.** Made on first use and recreated when size or format changes.
  Operation 2 (release) frees it with the upscaler effect of the same feature.
- **History.** Keeps the previous colour frame in a private texture and copies the new colour into
  it after each encode. The first frame after a reset or re-make copies the colour.
- **Sizes and motion scale.** Depth and motion may be smaller than colour; the request carries
  their content size and input-pixel motion scale (MetalFX scales motion vectors from input to
  output resolution internally).
- **Fences and retention.** Uses the fence protocol and keep list of patch 0019.
- **Copies and UI.** Requests without interpolation copy colour to output and backbuffer to
  `OutputReal`. With `ui_composited`, the UI texture is the finished frame and colour is HUD-less,
  so MetalFX warps the world and lays the UI unwarped on top.

The driver takes the request only when spoofed to NVIDIA and MetalFX supports frame interpolation;
`driverInfo` then ends with `, AKMOCL FrameInterp`.

Native check: `tests/native/kosmickrisp-metalfx-fi.c`. See
[Native frame interpolation check](../../docs/testing.md#native-frame-interpolation-check).

Origin: the runtime's own change. It builds on patch 0019.

## 0022 Frame latency with Streamline's presents

Patch 0005 counted a present as in flight when `vkQueuePresentKHR` ran and made the next acquire
wait for fewer than two. Streamline presents twice per frame from a pacer thread that holds a lock
while it acquires, while the work a queued present waits for is submitted by a thread that needs
that lock, causing 500 ms timeouts every frame.

A timeline now tracks its highest certain value (set by a CPU signal or a submit whose waits are
all certain). A present counts as in flight only when committed with every wait certain. Counting
at commit also stops a discarded present from leaving the count one too high.

Native check: `tests/native/kosmickrisp-frame-latency.m`.

Origin: the runtime's own change.

## 0023 Stalled present ends the frame-latency bound

A present can still sit behind an earlier gated submit on the same Metal queue. A frame-latency
wait that lasts 100 ms now ends, switches the bound off for that swapchain, and logs once.
`LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY=0` disables the bound from the start.

Native check: `tests/native/kosmickrisp-frame-latency.m queue-order`.

Origin: the runtime's own change.

## 0024 Drawable at present and latest-wins pending present

Streamline creates a four-image swapchain while `CAMetalLayer.maximumDrawableCount` accepts only 2
or 3. The swapchain blits into its drawable rather than presenting swapchain images directly, so
this patch keeps all requested images and clamps only `maximumDrawableCount` to `[2, 3]`, moving
drawable acquisition from `acquire_next_image` into a new `prepare_present` hook.

Under frame generation, Streamline presents real and generated frames back to back while the layer
pools three drawables. Blocking in `nextDrawable` stalls the present thread and causes 500 ms
timeouts. The swapchain now fetches the next drawable asynchronously on a dedicated serial queue
and never waits in `vkQueuePresentKHR`:

- A present that finds no free drawable stores its image as the swapchain's one pending present,
  records an empty blit (signalling semaphores and fences as usual), and returns immediately.
- A newer present replaces an unshown pending present (counting it as dropped), and acquire does
  not hand out the pending image until it has been shown or replaced.
- Whichever thread gets the next drawable first—typically the fetch queue the moment `nextDrawable`
  returns—records and submits the blit under `blit_mutex` and presents it immediately (no Metal
  call runs under a lock, and the next fetch starts only after `present` returns).

Native checks: `tests/native/kosmickrisp-swapchain.m` and
`tests/native/kosmickrisp-drawable-starvation.m`.

Origin: the runtime's own change.

## 0025 Interpolation edge pass

During a camera pan, MetalFX has no picture to take the pixels along the screen edges from. The interpolated frame shows a seam and horizontal streaks there. The bad strip is as wide as the motion, up to 300 pixels in a fast pan. The pass runs after the interpolator. It replaces the bad pixels with a reprojection, the way FidelityFX frame interpolation handles pixels that leave the frame.

For each output pixel the pass reads the motion vector, scaled to output pixels (the game's scale times output over input size). It tests the two points 1.50 vectors away, in both directions, because the sign of the vector differs between the game and the native test and MetalFX accepts both. The distance of the nearer point beyond the frame sets a weight. The weight is 1 outside the frame and fades out over 64 pixels. A pixel with weight 0 keeps what MetalFX made, and the pass returns before it reads any colour.

- The fill averages two samples: the current frame without the UI half a vector back, and the previous frame half a vector forward. Each sample is weighted by how far inside the frame it lies: 0 at the border, 1 from 24 pixels in. A side that left the frame gives way to the other. Where neither side lies inside the frame, the weight drops to 0 and MetalFX's pixel stays.
- The samples use the hardware bilinear sampler with clamp-to-edge. That equals FidelityFX's bilinear taps gated by lying in the frame, with the sum renormalised, as long as the sampled point is inside. The weights above guarantee that.
- A game may darken its frames towards the borders (a vignette). A warp carries that dark border into the interior and leaves the new border without it. Before patching the edges, an online GPU pass estimates the screen-fixed log-shading `g(x, y) = gx(x) + gy(y)` (17 + 11 piecewise-linear knots plus a per-frame exposure offset, sampled every 8 pixels each way with chromaticity and residual weights, a second-difference smoothness prior, a pull toward zero, and temporal averaging reset on history reset, solved with Cholesky in one 32-thread SIMD group). After converging on the first two frames post-reset, the fit runs every 4th frame (`FX_EDGE_SHADE_PERIOD = 4`). Each sample is scaled by `exp(clamp(g(pixel) - g(source), -0.7, 0.7))`. There are no game-specific constants, and a game without a vignette estimates zero. `LMISXH_AKMOCL_KK_FI_EDGE_VIGNETTE=0` turns the shading pass off and leaves the samples unscaled.
- Where both samples are valid but differ by more than 16/255, the weight falls towards MetalFX's pixel. The two sources disagree there, and MetalFX's pixel is the safer guess. The weight stays 1 where a source is beyond the frame.
- The UI is the difference between the composited frame and the frame without the UI. The composited frame is the UI texture when it holds one. Without a UI texture, the colour stands in for both, and the pass skips those reads. A delta below 12/255 is added to the fill (a translucent panel keeps its tint). From 48/255 the composited pixel replaces the fill, and in between the two mix. If the UI is drawn over the result by MetalFX, the pass stays off.
- The pass reads the previous colour from MetalFX's history texture, so it is encoded before the history takes the current colour.
- It patches MetalFX's output in place through an RGBA8 view of the output texture (BGRA8 has no read-write access) with half-precision colour maths. The compute encoder waits for and updates the same fence as the other MetalFX work.
- Cost: native timing at 1920 by 1080 on an Apple M4 (wall time around a synchronous interpolation, best of 60) adds 0.15 ms with no motion (0.07 ms shading), 0.30 ms at 130 px (0.17 ms shading), and 0.40 ms at 400 px (0.19 ms shading), with the shading pass amortized 4x in steady state.
- `LMISXH_AKMOCL_KK_FI_EDGE_FIX=0` turns it off. Unset or `1` keeps it on. If the pipeline cannot be built, the pass turns itself off and logs why.

Origin: the runtime's own change.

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

`runtime.lock.json` pins `lanes.native-arm64.sources.mesa` and all 32 patches in
`patches/kosmickrisp/`. Run `just prepare native-arm64 --component mesa` to verify that the
series applies cleanly. The `native-arm64` lane builds and bundles the patched driver in
`Runtime/lib/libvulkan_kosmickrisp.dylib`. See [provenance.md](provenance.md).
