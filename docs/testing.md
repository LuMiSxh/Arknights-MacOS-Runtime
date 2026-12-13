# Testing

> [!IMPORTANT]
> Automated checks can fetch and compile verified inputs. They never execute Wine or a game. The manual canary tests real runtime behavior.

## Maintainer progression

1. `just check`: tests lock validation and workflow syntax.
2. `just monitor`: verifies every pinned upstream commit and reports newer heads without changing the lock.
3. `just prepare`: clones the pinned sources and applies every patch in lock order without fuzz. Use `--skip-patch ID` to leave one patch out before a rebase.
4. `just build`: builds a candidate runtime for the `rosetta-x86_64` lane. It is not a release build.
5. `just verify`: checks archive paths, file types, DXMT native-loader markers, dependency references, and deployment targets. Prepare locally rebuilt D3D10/D3D11/DXGI DLLs with the DOS stub of `scripts/build_common.py`. Otherwise Wine's builtin marker overrides native-first loading. Keep the builtin marker on `winemetal.dll`.
6. The build verifies its emitted checksum before it publishes the artifact. Integrate and exercise the artifact in its consumer.
7. To test one lane in CI, dispatch **Runtime Build** with `channel` set to `candidate` and one `target`. The workflow then runs the lane smoke job: `smoke-x86_64` boots a prefix and creates a Direct3D 11 device on `macos-15` and `macos-26`, and `smoke-arm64` boots a prefix, runs `cmd /c ver`, and checks the loader entitlement on `macos-26`.
8. After a clean full build, dispatch **Runtime Build** with `channel` set to `release`, `target` set to `both`, and one version. It creates the tag and draft release only after all release gates pass.

The source monitor runs weekly (Saturday, 04:00 UTC) and on manual dispatch. A changed head is informational: pins move only through a reviewed `runtime.lock.json` change. An unreachable or missing pin fails the monitor, which never opens or changes issues.

Always run the current-runtime control and base comparison. Record the runtime commit, lock, Mac, macOS version, prefix history, display, and audio devices.

## Frametime capture

On macOS 27, start the client, navigate to the fixed scene, and warm it up. Run `just frametime-record CASE SECONDS` and begin the scene when instructed. The harness never launches Wine, the client, or the game. It stores raw `.atrc` traces, timeline overviews, and the manifest under `.build/frametimes/`.

Restart the game before every comparison. Capture same-binary A/A runs first to measure variation. Then run the A/B comparison with the same scene, settings, warm-up, and duration.

## Hardware canary

Test the absent, `0`, invalid, and `1` values of each control in an isolated prefix.

- Audio: switch built-in, wired, Bluetooth, and HDMI defaults during playback. Test disconnect, reconnect, mute, volume, sleep/wake, browser audio, and a long session.
- Hardware Cursor: confirm that only `a9d41799f1af1868f2db495671227cd4.bin` (Yostar/TW) or `f7bcd64480c4566f25d65d642f5fba95.bin` (CN) is hidden. Verify that the game still shows and moves the macOS pointer.
- Performance: build with the DXMT patch, restart the game, and run a startup and rendering smoke test. Record crashes, missing effects, and frame times. The statistics gate is compile-time only: debug builds keep the HUD and aggregation, release builds keep frame counters and synchronization. Use the settings and fixed scene of the preceding control.
- ACE: record launcher startup, ACE initialization, gameplay, and clean shutdown.
- CEF: verify that turning the gate off keeps Wine's normal loader. Exercise the Bilibili descriptor only with its matching module and bytes.
- CN: for Bilibili, complete a captcha. Verify the layered renderer and a translucent error toast. Include nested dialogs with a `CMyWebViewDlg` parent-chain match where available.
    - The issue #79 payment candidate is a `Chrome_WidgetWin_0` `WS_CHILD` non-popup directly parented by `CefBrowserWindow`. Its parent links lead to a non-child `CPayDlg_P_<suffix>` root. The renderer, parent, and root share one Windows PID.
    - The driver must still observe `Chrome.WindowTranslucent` and a layered surface.
    - Offline tests cover the captured tree and wrong parent, root, style, PID, owner-only, and missing-property cases. Manual payment rendering is still required.
- Single build: test all gates absent, each gate alone, and all enabled, with clean shutdown, in fresh and existing prefixes.

## Native MetalFX check

`tests/native/kosmickrisp-metalfx.c` loads the built `libvulkan_kosmickrisp.dylib` without Wine. It needs an Apple GPU, so `just check` does not run it. It covers [patch 0018 and 0019](../patches/kosmickrisp/README.md#0019-metalfx-temporal-scaler). It checks:

- The driver reports `VK_KHR_timeline_semaphore`, `VK_KHR_push_descriptor`, and the `, AKMOCL MetalFX` marker.
- A DLSS request upscales a 256 by 256 frame to 512 by 512 and matches the reference picture.
- A command buffer recorded once and submitted twice gives the same result.
- A render subrect and the filtered-blit fallback place the picture where expected.

Build the test, then run it with and without the Metal validation layer:

```sh
cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-metalfx.c -o "$TMPDIR/kk-metalfx"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx"
MTL_DEBUG_LAYER=1 KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx"
```

Each run prints `kk-metalfx: ok` and exits 0. To check patch 0018, set the `LMISXH_AKMOCL_KK_GPU_*` variables and the matching `EXPECT_GPU_VENDOR_ID`, `EXPECT_GPU_DEVICE_ID`, and `EXPECT_GPU_DRIVER_VERSION` (decimal) variables.

## Native low latency check

`tests/native/kosmickrisp-low-latency.c` loads the built `libvulkan_kosmickrisp.dylib` without Wine. It needs an Apple GPU, so `just check` does not run it. It covers [patch 0020](../patches/kosmickrisp/README.md#0020-streamline-extensions-and-queues). With `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` it checks:

- The driver lists `VK_NV_low_latency` and `VK_NV_low_latency2`, and a device can enable both.
- A timeline semaphore created with `VkQueryLowLatencySupportNV` chained reaches the value that `vkLatencySleepNV` signals, within one second.
- `vkGetLatencyTimingsNV` reports no timings.
- One device can enable Streamline's full set: `VK_NVX_binary_import`, `VK_NVX_image_view_handle`, `VK_EXT_buffer_device_address`, `VK_NV_low_latency`, `VK_NV_low_latency2`, `VK_KHR_timeline_semaphore`, and `VK_KHR_push_descriptor`. `vkGetImageViewHandleNVX` resolves through `vkGetDeviceProcAddr`.
- `VK_KHR_external_memory_win32` and `VK_KHR_external_semaphore_win32` are listed, and family 0 reports four queues.
- A device with four queues on family 0 submits to each queue from its own thread. A timeline semaphore signalled on one queue releases a wait on another, also when the wait is submitted first.

Without the variable it checks that the low latency, NVX, and Win32 extensions are absent and that family 0 has one queue. Build the test, then run it both ways:

```sh
cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-low-latency.c -o "$TMPDIR/kk-low-latency"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-low-latency"
LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-low-latency"
```

Each run prints `kk-low-latency: ok` and exits 0.

## Native frame interpolation check

`tests/native/kosmickrisp-metalfx-fi.c` loads the built `libvulkan_kosmickrisp.dylib` without Wine. It needs an Apple GPU, so `just check` does not run it. It covers [patch 0021](../patches/kosmickrisp/README.md#0021-metalfx-frame-interpolator) and [patch 0025](../patches/kosmickrisp/README.md#0025-interpolation-edge-pass). With `LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de` it checks:

- `driverInfo` ends with the frame interpolation marker.
- A moving square gets an in-between frame half a step behind the current frame, with depth and motion at the output size and at a smaller render size.
- An output image without render-target usage still receives the frame.
- A textured scene that pans under a red bar and a translucent panel, given as HUD-less colour plus the backbuffer as composited UI texture, keeps the bar exact and the background within 4 of the true midpoint frame.
- A horizontal pan of 40 pixels per frame ([patch 0025](../patches/kosmickrisp/README.md#0025-interpolation-edge-pass)) with online shading left on: plain world (no vignette, estimate ~0, within 2), exponential vignette (recovered online, within 3), history reset from vignetted back to plain (clears stale estimate, within 2), and a sine vignette of a different shape (recovered online, within 4), with the middle unchanged from `LMISXH_AKMOCL_KK_FI_EDGE_FIX=0`.
- A request that asks for a plain frame copies the colour, and `OutputReal` gets the backbuffer.
- A reset leaves no trace of the earlier scene.
- Three queues submitted out of order, as Streamline does, give 28 correct frames.
- A release with work in flight finishes, and the same feature works again at another size.

Without the variable it checks that the marker is absent and that the request leaves the output untouched. Build the test, then run it both ways. Add `MTL_DEBUG_LAYER=1` for the Metal validation layer:

```sh
cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-metalfx-fi.c -o "$TMPDIR/kk-metalfx-fi"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx-fi"
LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx-fi"
```

Each run prints `kk-metalfx-fi: ok` and exits 0.

## Native swapchain check

`tests/native/kosmickrisp-swapchain.m` loads the built `libvulkan_kosmickrisp.dylib` without Wine. It needs an Apple GPU, so `just check` does not run it. It covers [patch 0024](../patches/kosmickrisp/README.md#0024-drawable-at-present-and-latest-wins-pending-present). It wraps a `CAMetalLayer` that has no window in `VK_EXT_metal_surface`, creates a swapchain with four images, and acquires, clears, and presents twelve frames. The unpatched driver aborts at swapchain creation.

```sh
cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-swapchain.m -framework Foundation -framework QuartzCore -o "$TMPDIR/kk-swapchain"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-swapchain"
```

The run prints `kk-swapchain: ok` and exits 0.

## Native frame-latency check

`tests/native/kosmickrisp-frame-latency.m` loads the built driver without Wine and covers [patch 0022](../patches/kosmickrisp/README.md#0022-frame-latency-with-streamlines-presents). It models Streamline's pacer. Each frame it acquires, submits a clear that waits on a timeline value, and presents. A second thread signals that value only after the acquire of a later frame has returned, or after 500 ms. The unpatched driver stalls every second acquire for 1000 ms. The patched driver stays under 300 ms.

The `queue-order` scenario covers [patch 0023](../patches/kosmickrisp/README.md#0023-stalled-present-ends-the-frame-latency-bound). It queues a gated submit ahead of the clear on the same queue. Without the patch every acquire stalls for 1000 ms. With it no acquire takes longer than about 100 ms.

```sh
cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-frame-latency.m -framework Foundation -framework QuartzCore -o "$TMPDIR/kk-frame-latency"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-frame-latency" [gated-present|queue-order]
```

The run prints `kk-frame-latency (<scenario>): ok` and exits 0.

## Native drawable-starvation check

`tests/native/kosmickrisp-drawable-starvation.m` covers [patch 0024](../patches/kosmickrisp/README.md#0024-drawable-at-present-and-latest-wins-pending-present). It presents 240 frames as fast as the driver allows, one image at a time and four ahead, as Streamline's real and generated frames do. The mean `vkQueuePresentKHR` time must stay at or below 2 ms. With a 40 ms drawable wait and no pending present it is about 7 ms.

The second check keeps every drawable of a fresh layer from being shown. It replaces `-[CAMetalDrawable present]` of the layer's drawable class with a probe that counts the call and keeps the drawable. The program presents as many frames as the layer has drawables, then two more. Those two find no drawable and are deferred, the newer replacing the older. The program then lets one drawable go. The deferred present must reach the layer within 250 ms, from a driver thread, exactly once, and without another `vkQueuePresentKHR`. A driver that shows it with the next present fails here.

```sh
cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" tests/native/kosmickrisp-drawable-starvation.m -framework Foundation -framework QuartzCore -framework Metal -o "$TMPDIR/kk-drawable-starvation"
KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-drawable-starvation"
```

The run prints `kk-drawable-starvation: ok` and exits 0.

## Wine semaphore probe

`tests/native/wine-vulkan-semaphores.c` is a console program, so it runs under the runtime's Wine without a window. It creates timeline and binary semaphores with an exportable Win32 handle type, asks for their Win32 handles, then reads the counter and waits. It shows how Wine's Vulkan layer treats the semaphores Streamline creates on winemac, where the host has no external semaphore type. Build it with llvm-mingw and run it with the KosmicKrisp ICD:

```sh
aarch64-w64-mingw32-clang -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" tests/native/wine-vulkan-semaphores.c -o "$TMPDIR/wine-vulkan-semaphores.exe"
WINEDEBUG=fixme+vulkan VK_ICD_FILENAMES=<driver>/share/vulkan/icd.d/kosmickrisp_mesa_icd.aarch64.json wine "$TMPDIR/wine-vulkan-semaphores.exe"
```

It then loads the staged `nvapi64.dll`, calls `InitLowLatencyDevice` and `Sleep(5)`, and waits for 5 on the returned semaphore. Run it with the lab's DXMT environment (`dxgi,nvapi64,nvngx=n`, `DXMT_ENABLE_NVEXT=1`, the NVIDIA GPU override variables). Every create, handle, counter, and wait call returns `VK_SUCCESS`, the `reflex:` lines show a wait that times out before `Sleep` and succeeds after it, and the run ends with `done`. An `nvapi64.dll` that returns a null semaphore makes it exit 1. Wine logs `Unsupported semaphore handle type 0` for each exportable create.
