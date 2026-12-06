# KosmicKrisp patches

These patches apply to the Mesa KosmicKrisp Vulkan driver (`src/kosmickrisp`). It translates
Vulkan to Metal. The lab uses it for Arknights: Endfield, which renders through Vulkan. The
patches are not part of the runtime build yet.

Mesa pin: `6faf5977d56fb4d7b859a6047590e30b2573f811` (`main`). See
[provenance.md](provenance.md).

| Number | File                                                              | Purpose                                                             | Gate variable                                                                                                    | Default                |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ---------------------- |
| 0001   | `0001-kk-keep-the-allocation-cap-on-macOS-27.patch`               | Keep the 95% allocation cap on macOS 27                             | not applicable                                                                                                   | always on              |
| 0002   | `0002-kk-commit-the-residency-set-only-when-it-changed.patch`     | Commit the residency set only when it changed                       | not applicable                                                                                                   | always on              |
| 0003   | `0003-kk-add-opt-in-event-tracing-for-kernel-GPU-driver-fa.patch` | Trace memory, residency, submit, and completion events              | `LMISXH_AKMOCL_KK_TRACE`                                                                                         | off                    |
| 0004   | `0004-kk-recycle-freed-BOs-in-a-device-cache.patch`               | Reuse freed BOs from a device cache                                 | not applicable                                                                                                   | always on              |
| 0005   | `0005-kk-attach-residency-sets-per-command-buffer.patch`          | Attach residency sets to command buffers, never to the queue        | not applicable                                                                                                   | always on              |
| 0006   | `0006-kk-give-workgroup-barriers-device-scope-when-NIR-ask.patch` | Give workgroup barriers device scope when NIR asks for it           | not applicable                                                                                                   | always on              |
| 0007   | `0007-wsi-metal-refcount-layer-residency-attaches-and-trac.patch` | Count layer residency attaches; trace layer sets                    | `LMISXH_AKMOCL_KK_DRAWABLE_RESIDENCY`, `LMISXH_AKMOCL_KK_TRACE`                                                  | layer set not attached |
| 0008   | `0008-kk-bound-frame-latency-handle-device-loss-and-trace-.patch` | Drawable residency, frame cap, device-lost handling, commit tracing | `LMISXH_AKMOCL_KK_DRAWABLE_RESIDENCY`, `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY`, `LMISXH_AKMOCL_KK_DEBUG_LOSE_AFTER` | `cmdbuf`, 1, off       |
| 0009   | `0009-kk-add-GPU-hang-tooling.patch`                              | Find the hanging encoder and shader                                 | `LMISXH_AKMOCL_KK_TRACE` plus the variables under Debugging                                                      | off                    |
| 0010   | `0010-kk-fence-device-memory-around-global-and-image-atomi.patch` | Fence device memory around global and image atomics                 | not applicable                                                                                                   | always on              |
| 0011   | `0011-kk-keep-compiled-shaders-in-the-Mesa-disk-cache-acro.patch` | Keep compiled shaders in the Mesa disk cache                        | `MESA_SHADER_CACHE_DISABLE`, `MESA_SHADER_CACHE_DIR`                                                             | cache on               |
| 0012   | `0012-kk-isolate-the-Metal-shader-cache-per-Vulkan-applica.patch` | Isolate the Metal shader cache per Vulkan application               | `LMISXH_AKMOCL_KK_METAL_CACHE`, `LMISXH_AKMOCL_KK_METAL_CACHE_DIR`                                               | isolated               |

Patches 0001 to 0005 and 0007 are fixes for the residency fault. Patch 0006 fixes the GPU
hang in Arknights: Endfield. Patch 0008 mixes fixes, one experiment (the frame cap), and
diagnostics. Patch 0009 is a diagnostic. Patch 0010 fixes FSR3 frame generation stripes.
Patches 0011 and 0012 are performance fixes. The README labels each part below.

## 0001 Allocation cap

KosmicKrisp rejects an allocation that exceeds 95% of `recommendedMaxWorkingSetSize`
(`KK_WORKAROUND_20`). Upstream turns the cap off on macOS 27. The patch keeps it on. An
oversized allocation then fails with `VK_ERROR_OUT_OF_DEVICE_MEMORY` before it reaches the
kernel GPU driver.

## 0002 Residency commits

Upstream commits the device residency set and requests residency for all of its
allocations on every submit. The queue owns the set, so Metal keeps it resident. The patch
adds a dirty flag, commits only after an allocation is added or removed, and drops the
per-submit `requestResidency` call.

## 0003 Trace

Set `LMISXH_AKMOCL_KK_TRACE=1` to enable the trace. Any other value, or no value, turns it
off. The driver reads the variable once when it creates the physical device. A disabled
trace costs one branch per event.

Each event is one line on stderr:

```text
kk-trace: <ms> tid=<thread> <event> <fields>
```

| Event                 | Fields                                                                                                             |
| --------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `bo-alloc`, `bo-free` | `site`, `kind` (`heap` or `buffer`), `size`, `bo_total`, `live_allocations`, `device_allocated`, `recommended_max` |
| `bo-reuse`            | `site`, `size`                                                                                                     |
| `bo-cache-evict`      | `size`                                                                                                             |
| `cap-rejected`        | `size`, `used`, `limit`                                                                                            |
| `residency-rebuild`   | `set`, `allocations`, `allocated`, `generation`                                                                    |
| `residency-reuse`     | `set`, `generation`                                                                                                |
| `residency-pool-grow` | `size`                                                                                                             |
| `submit`              | `queue`, `command_buffers`                                                                                         |
| `complete`            | `status` (`ok` or `error`); on error `domain`, `code`, `description`, `detail`                                     |
| `device-lost`         | `error`                                                                                                            |

`site` names the caller: `memory`, `import`, `descriptor-pool`, `cmd-bo`, `cmd-large`,
`query-pool`, `query-table`, `event`, or `heap`. `bo-alloc` and `bo-free` do not print for a
cached BO, and `bo_total` counts it.

`detail` lists the Metal encoder infos (label, error state, signposts), the underlying
error, and the keys of the error `userInfo`. A command buffer re-record acquires its own
residency set, so it prints its own `residency-rebuild` or `residency-reuse` line, and
`submit` does not count it. Patch 0005 replaced `residency-commit` and the
`set_allocations` and `set_allocated` fields.

## 0004 BO cache

Upstream creates a Metal heap for each BO and destroys it on free. Worker threads do this
many times per frame, so the residency set changes on almost every submit.

The patch keeps freed BOs in a device cache. A request reuses a cached BO of exactly the
aligned size whose GPU address fits the alignment. A reuse skips the allocation cap check,
because Metal already counts the cached BO. The cache holds BOs of at most 64 MB and
at most 256 MB in total. Above the total, the oldest BOs are destroyed. Imported BOs are
never cached. Cached BOs stay in the residency set, so a reuse does not change it. Device
destroy empties the cache.

## 0005 Residency sets per command buffer

On macOS 27 the kernel GPU driver faults with `IOGPUCommandDescriptor::prepare:
preparedBytes != requiredBytes` when the app changes a residency set that is attached to the
queue while earlier command buffers are in flight. The faults persist after patches 0002 and
0004, which only reduce how often the set changes.

The patch never attaches a set to the queue. The device keeps the list of live heaps and
buffers and a generation counter that every add or remove increments. A small pool of
Metal residency sets mirrors that list. Each set records its synced generation and the
number of command buffers that still use it.

At submit, the newest set is reused when its generation is current. Otherwise the oldest
idle set is rebuilt: remove all allocations, add the live ones, commit. When no set is idle,
the pool grows. It traces `residency-pool-grow` above four sets. A set with command buffers
in flight is never changed.

A command buffer takes its set and calls `useResidencySet:` just before it ends recording.
Metal silently ignores the call after `endCommandBuffer`, so the set must be declared
before it. The command buffer holds the set until its completion handler releases it, or
until a reset when it was never committed. An allocation created after a command buffer
ends is not in that command buffer's set.

A Metal residency set retains its allocations. A freed BO stays alive until every set that
held it is rebuilt or destroyed.

## 0006 Device scope barriers

Metal has no barrier that orders memory across threadgroups. `threadgroup_barrier()` and
`simdgroup_barrier()` order memory only at their own scope. NIR can ask for more: a barrier
with workgroup or subgroup execution scope and device or queue family memory scope.
`nir_to_msl.c` dropped the device scope and emitted only the Metal barrier.

A shader that passes work between threadgroups through a storage buffer then never sees the
writes of the other group. In Arknights: Endfield, a work queue kernel spun on empty slots
and hung the GPU. See the investigation log.

The patch emits `atomic_thread_fence(<modes>, memory_order_seq_cst,
thread_scope_device)` before and after such a barrier. The modes are the global, storage
buffer, and image modes of the barrier. A barrier with no such mode gets no fence. The patch
is always on and has no switch. It touches only `nir_to_msl.c`, so it applies right after
the base fixes.

## 0007 Layer residency refcount

A `CAMetalLayer` has one residency set. All swapchains of the layer share it. On
`oldSwapchain` recreation, Mesa creates the new swapchain before it destroys the old one.
The old destroy detached the shared set from the queue, while the new swapchain still needed
it. The next drawable was then not resident, and the kernel GPU driver faulted.

The patch counts attaches per queue and set. It detaches only when the count reaches zero.
Attaching the layer set at all needs `LMISXH_AKMOCL_KK_DRAWABLE_RESIDENCY=layer`. With the
trace on, it logs `drawable-acquire`, `drawable-present`, `layer-residency-attach`,
`layer-residency-detach`, and `submit-layer`. This patch is a fix and a diagnostic.

## 0008 Drawable residency, frame cap, device loss, commit trace

The patch combines five changes. They share too many hunks to split. Each is labeled.

**Drawable residency (fix).** Core Animation mutates the layer residency set while earlier
command buffers are in flight. Each command buffer now makes its own drawable texture
resident through a private set, committed before the command buffer ends. Nothing changes the
set afterwards. `LMISXH_AKMOCL_KK_DRAWABLE_RESIDENCY=cmdbuf` is the default. `layer` restores
the layer set. Patch 0007 and this change together stopped the WindowServer freezes.

**Frame-latency cap (experiment).** `LMISXH_AKMOCL_KK_MAX_FRAME_LATENCY` limits how many
presented frames may be incomplete. The default is 1. `0` disables the cap. Acquire waits at
most 2 s, then continues. The cap keeps `CAMetalLayer` from handing out drawables while the
GPU is behind. It did not prevent the hang.

**Device loss (fix).** After a loss, submit, acquire, and present return
`VK_ERROR_DEVICE_LOST` at once. A skipped submit drops its drawables. The acquire path sleeps
4 ms so a retrying display link does not spin a core.

**Forced loss (diagnostic).** `LMISXH_AKMOCL_KK_DEBUG_LOSE_AFTER=N` forces a loss after N
submits. It needs `LMISXH_AKMOCL_KK_TRACE=1`.

**Commit trace (diagnostic).** With the trace on, `commit` and `complete` lines carry `cmdbuf`,
`seq`, the wait and signal events, `gpu_ms`, `host_ms`, and `start_delay_ms`. The lines
`host-wait-begin` and `host-wait-end` cover blocking timeline waits. A watchdog prints
`inflight` lines for commits older than 2 s. `device-lost` prints every commit in flight.
`frame-present`, `frame-latency-wait`, and `frame-latency-timeout` come from WSI. The
`device-lost` line now carries a reason string, and `debug-forced` marks a forced loss.

## 0009 GPU hang tooling

The patch adds `kk_hang`. It records an encoder ledger for each command buffer: type,
pipeline, shader hashes, draw and dispatch counts, and the largest grid. It labels Metal
encoders and dumps the ledger of every commit in flight, and of the last completed commit,
on a loss. It can write GPU breadcrumbs, read back indirect dispatch sizes, dump shaders,
skip draws by shader or pipeline hash, and probe one work queue kernel. All tools are
diagnostics. They are off by default and cost nothing then. See Debugging.

## 0010 Atomic device fences

FidelityFX SPD, which FSR3 uses, has a last-group pattern. The last workgroup reads what
the other groups wrote to a coherent image. It orders those reads only with a relaxed
atomic on a global counter. Metal orders nothing between the image write and that atomic.
Frame generation then showed stripes.

The patch emits a device-scope `seq_cst` fence over device and texture memory before and
after every global and bindless image atomic. Shared atomics get no fence. The patch has no
switch. With the fences, the stripes are much rarer, but not fully gone.

## 0011 Shader disk cache

Upstream creates no disk cache for the physical device. The pipeline cache has nowhere to
store serialized shaders, so every launch repeats the NIR to MSL compile for each pipeline.

The patch creates the disk cache. It keys the cache by the driver build ID and the position
invariance setting, so a rebuilt driver never loads MSL from an older compiler. The patch
also creates the device pipeline cache that the runtime uses when the application passes
none. Deserialization checks the lengths, NUL terminators, and stage of each shader. A
damaged entry fails, and the shader compiles again.

Measured in Arknights: Endfield, the first launch compiled for about 2 minutes. The second
launch compiled almost no shaders. The cache at `<prefix>/home/.cache/mesa_shader_cache`
held about 601 MB in 27,000 entries.

Set `MESA_SHADER_CACHE_DISABLE=1` to turn the cache off. `MESA_SHADER_CACHE_DIR` moves it.
Both work as they do for other Mesa drivers.

## 0012 Metal shader cache isolation and FD_CLOEXEC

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

## Debugging

All tools are off unless their variable is set. The ledger and breadcrumbs need
`LMISXH_AKMOCL_KK_TRACE=1`.

| Variable                                    | Effect                                                                                                                                                                                                                                                                                                                                                                              |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `LMISXH_AKMOCL_KK_BREADCRUMBS=1`            | The GPU writes a marker after each finished encoder.                                                                                                                                                                                                                                                                                                                                |
| `LMISXH_AKMOCL_KK_BREADCRUMBS=draw`         | Also writes one marker per compute dispatch. Render draws get no marker. It adds barriers and serializes dispatches. It also copies the group counts of each indirect dispatch on the GPU. The ledger prints them as `hang-ledger-indirect` lines with the flag `ok`, `ZERO`, or `HUGE`.                                                                                            |
| `LMISXH_AKMOCL_KK_PROBE_SHADER=<hex>`       | Injects counters into the compute kernel with this MSL hash. It prints `probe`, `probe-groups`, and `probe-group` lines with loop passes, valid loads, and empty slot loads for each dispatch and threadgroup. It needs `LMISXH_AKMOCL_KK_TRACE=1`. It fits only the work queue kernel `cs:a4d6ecae71cb1b11` of Arknights: Endfield. Any other kernel prints `probe-inject-failed`. |
| `LMISXH_AKMOCL_KK_SHADER_DUMP=<dir>`        | Writes `<hash>.metal`, `<hash>.nir.txt`, and `<hash>.json` per shader, and `pipeline-<hash>.json` per pipeline. It keeps existing files.                                                                                                                                                                                                                                            |
| `LMISXH_AKMOCL_KK_SKIP_SHADERS=<hex>,...`   | Drops draws and dispatches that use a listed shader hash.                                                                                                                                                                                                                                                                                                                           |
| `LMISXH_AKMOCL_KK_SKIP_PIPELINES=<hex>,...` | Drops them by pipeline hash. It prints `skip-draw` once per pipeline.                                                                                                                                                                                                                                                                                                               |
| `LMISXH_AKMOCL_KK_DEBUG_LOSE_AFTER=<n>`     | Forces a device loss after n submits. Run the app under `timeout 5`, because it may keep spinning.                                                                                                                                                                                                                                                                                  |

A shader hash is the first 8 bytes of the BLAKE3 hash of the generated MSL. A pipeline hash
covers all stage hashes. Precompiled kernels appear as `c0de0000000000NN`, where `NN` is the
program number in hex. Only NIR reaches the driver, so the dump has no SPIR-V.

Metal captures and logs show the command buffer as `seq=N` and the encoder as
`seq=N/enc=I/render` or `seq=N/enc=I/compute`. Copies run as compute encoders.

### Reading a hang

1. Run with `LMISXH_AKMOCL_KK_TRACE=1` and `LMISXH_AKMOCL_KK_BREADCRUMBS=1`.
2. On a timeout, an error completion, a device loss, or a command buffer older than 2 s, the
   log prints one `hang-ledger` line per encoder. Fields: `seq`, `enc`, `type`, `pipeline`,
   `shaders`, `draws`, `dispatches`, `max_grid`, `indirect`.
3. The line `breadcrumb seq= reached_enc= reached_draw=` names the last finished encoder. It
   counts from 0, and -1 means none. The encoder after it hung. Find it in the ledger.
4. Dump the shaders with `LMISXH_AKMOCL_KK_SHADER_DUMP`. Bisect with the skip lists. A hang
   that disappears points at the skipped shader.
5. Compile a dumped shader offline: `xcrun -sdk macosx metal -c <hash>.metal -o /tmp/x.air`.

MTL4 has no encoder execution status. The classic command buffer offers
`MTLCommandBufferEncoderInfo`, so the ledger and breadcrumbs replace it.
`MTL_SHADER_VALIDATION` and `MTL_DEBUG_LAYER` on MTL4 queues are untested on macOS 27.

## Investigation log

### 2026-11-29

1. The kernel prepare fault was off by exactly one drawable. It had two causes. The layer set
   was detached on swapchain recreation, and Core Animation mutated the layer set in flight.
   Patches 0007 and 0008 (drawable residency) fix both. The WindowServer freezes stopped.
2. The game then reached gameplay for 2 to 3 frames.
3. The memory-pressure theory was rejected. DXMT runs under equal pressure.
4. Frame-latency capping did not change the outcome.
5. A GPU hang remained. The kernel logs `AGX: Channel error 2`. Metal then reports
   `kIOGPUCommandBufferCallbackErrorTimeout` after about 15.5 s. The device is lost.
6. Patch 0009 exists to find the hanging encoder and shader.

### 2026-11-30

1. A residency set attached to the queue races command buffer preparation. The kernel
   `IOGPUCommandDescriptor::prepare` faults on a half-applied set commit. The per-command-buffer
   sets of patch 0005 are safe. The queue mode is removed from patch 0008.
2. The hang ledger and probe named the kernel `cs:a4d6ecae71cb1b11`. It is a work queue that
   threadgroups share through a storage buffer.
3. The probe counted 727 million loads of empty slots against 402 loads of valid slots. The
   threadgroups spun on writes that no other group could make visible.
4. Root cause: `nir_to_msl.c` dropped the device memory scope of workgroup barriers, so only
   threadgroup memory was ordered. Patch 0006 adds the device scope fence.
5. Arknights: Endfield now runs on Vulkan through this driver.

### 2026-12-06

1. Concurrent disjoint Metal shader compile tests proved that Metal reads only the single
   `libraries[N].data` shard a process locks and never reads sibling shards.
2. Multiple Wine processes shared `org.winehq.wine/com.apple.metal/32024`, creating seven
   shards (`libraries.data` to `libraries6.data`) and causing warm launches to miss cached
   shaders.
3. `MTLSetShaderCachePath` succeeds on macOS 27 when called before `MTLCopyAllDevices()` or
   `MTLCreateSystemDefaultDevice()`. Metal also opens `libraries.data` and `libraries.list`
   without `O_CLOEXEC` on first library compile, leaking those FDs into child processes.
   Patch 0012 isolates each named Vulkan application into `kk/<app>/com.apple.metal` and
   marks open Metal cache FDs `FD_CLOEXEC` after the first library compiles.

The frame-latency cap and the forced loss are candidates to drop. The other trace events and
hang tools are diagnostics, and a release build can drop them too.

## Apply and build

The driver is built locally on one Mac. It links Homebrew `libSPIRV-Tools`, so the build is
not portable.

1. Check out Mesa at the pinned commit.
2. Run `git am <runtime>/patches/kosmickrisp/*.patch` from the Mesa root.
3. Configure and build with Meson. Enable only the `kosmickrisp` Vulkan driver.
4. Run `ninja -C <build> install`.
5. Point the Vulkan loader at the installed ICD with `VK_DRIVER_FILES`.

To check the trace without a game, run `vulkaninfo --summary` with the gate set to `1`. It
prints `bo-alloc` and `bo-free` lines.

## Integration status

The lock schema has no Mesa source component, and `runtime.lock.json` does not track the Mesa
source. The runtime lanes do not fetch, patch, or build Mesa. See [provenance.md](provenance.md) for the missing steps.
