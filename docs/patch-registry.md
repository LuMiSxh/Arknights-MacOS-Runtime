# Patch registry

This page records what each patch does, how its gate behaves, how to check it, and when to drop it. [`runtime.lock.json`](../runtime.lock.json) holds the ordered machine-readable registry, and each lock entry names the lanes that carry the patch. The [Wine patch table](../patches/wine/README.md) owns numbers and the gate rule. The [DXMT table](../patches/dxmt/README.md) lists the DXMT patches. Sources and authors are in the [Wine](../patches/wine/provenance.md) and [DXMT](../patches/dxmt/provenance.md) provenance files, and [`wine-build-new/provenance.md`](../wine-build-new/provenance.md) covers the ARM-only copies.

The entries document provenance. They do not replace the corresponding-source, notice, and redistribution review that a runtime binary requires.

## Common rules

- Wine patches target WineCX <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->). DXMT patches target <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->. Each patch keeps the LGPL-2.1-or-later license of its component.
- Every patch must match its lock hash and pass a clean `git apply --check` in lock order. An entry lists only the checks beyond these.
- A default-on gate keeps the patch on when the variable is unset or exactly `1`. A default-off gate needs exactly `1`. Any other value restores Wine's normal behavior.
- The Bilibili windowing (`0007`, `0008`) and fullscreen (`0009`) patches may check the process name to exclude or scope helper processes. This page documents each check.
- Remove a patch when the pinned WineCX supplies the behavior or the route is no longer needed.

## Audio

- ID: `wine-audio-default-output`
- File: `patches/wine/0012-winecoreaudio-default-output.patch`
- Source: Wine draft MR 11370, commits `4d143f4c` and `65140f31`, Rhodri Richards. The MR is a draft.
- Gate: `LMISXH_AKMOCL_AUDIO`, default on, parsed once per process
- Inactive: normal Wine endpoint enumeration and routing
- Checks: patched Wine compiles. The active shared render stream follows the default device across switch, disconnect, and reconnect.
- Removal: the pinned WineCX has equivalent behavior

The virtual endpoint of an eligible shared render stream follows the default output. An explicitly selected endpoint can recover after disconnect and reconnect. Capture and exclusive streams are unchanged. The HAL callback reduces CoreAudio notifications to a pthread signal. A Wine worker thread retargets and stops or starts the AudioUnit, and the render callback lock is never held across a stop or start. Process detach unregisters both HAL listeners, joins the worker, and restores the previous HAL run loop.

## Hardware Cursor

- ID: `wine-hardware-cursor-suppression`
- File: `patches/wine/0010-ntdll-hide-software-cursor-asset.patch`
- Source: original runtime change, motivated by the [reported PC cursor stutter](https://www.reddit.com/r/arknights/comments/1vorlzp/pc_client_fix_for_the_annoying_mouse_stuttering/)
- Gate: `LMISXH_AKMOCL_CURSOR`, default off, checked during shared file-name resolution
- Inactive: Wine's normal path resolution
- Checks: focused `ntdll.so` build. Wine test objects compile for exact and case variants and the attribute APIs. The software sprite differs from the macOS pointer for the exact asset.
- Removal: the client stops using the asset, or Wine gains an equivalent control

The filter matches the case-insensitive final basename `a9d41799f1af1868f2db495671227cd4.bin` (Yostar Global, Japan, Korea, and Taiwan) or `f7bcd64480c4566f25d65d642f5fba95.bin` (China, Bilibili). It turns successful lookups and `STATUS_NO_SUCH_FILE` into `STATUS_OBJECT_NAME_NOT_FOUND` and clears the resolved Unix path, so create-if-missing cannot recreate the file. Shared name resolution makes `NtCreateFile`, `NtQueryAttributesFile`, and `NtQueryFullAttributesFile` see the same hidden asset. The patch copies and modifies no game asset.

## DXMT

DXMT patches carry no per-patch gate. `DXMT_DEBUG` is a build-time switch.

### Release present statistics

- ID: `dxmt-skip-release-present-statistics`
- File: `patches/dxmt/0001-dxmt-skip-release-present-statistics.patch`
- Source: original runtime optimization
- Gate: `DXMT_DEBUG`. Debug builds keep statistics aggregation and HUD updates. Release builds skip both.
- Inactive: frame counters, measurements, advancement, latency waits, and resets are unchanged
- Checks: both DXMT architectures build. The release and debug preprocessor contract holds. Startup, rendering, and frametime match the clean-removal control (same scene, settings, runtime).
- Removal: the pinned DXMT removes the release-dead work or gains an equivalent build option

Both `Present` paths keep `UpdateStatistics` behind `DXMT_DEBUG`, which avoids per-present `std::format` calls in release builds. `PresentBoundary` gates the rolling statistics aggregation the same way. Release builds keep the frame counters and synchronization.

### Objective-C for the native winemetal module

- ID: `dxmt-winemetal-objective-c`
- File: `patches/dxmt/0003-build-compile-the-native-winemetal-target-as-Objecti.patch`
- Source: original runtime build fix
- Gate: none, always applied on `native-arm64`
- Checks: ARM64EC build. The lane builds `winemetal.so` with Xcode 27.
- Removal: DXMT selects Objective-C explicitly, or stops adding `-arch` to native targets

The DXMT cross build adds `-arch <host arch>` to every native target. With `-arch`, the clang driver does not turn `-ObjC` into an Objective-C input, so `winemetal_unix.c` compiles as C and fails on Cocoa's `@class` declarations. The patch passes `-x objective-c`. It only selects the compiler language.

### Metal view reference count

- ID: `dxmt-winemetal-metal-view-refcount`
- File: `patches/dxmt/0004-winemetal-keep-a-window-s-Metal-view-alive-until-its.patch`
- Source: ported from FineWine `0009-winemetal-refcount-metal-view-per-window.patch` (commit `59b13b0`), FineWine's own fix
- Gate: none, always applied on `native-arm64`
- Checks: ARM64EC build. A program that recreates its swap chain on the same window keeps a visible picture.
- Removal: upstream DXMT refcounts the Metal view, or `winemac.drv` retains it per client view

`winemac.drv` returns a per-view Metal view without retaining it and releases it when the view is destroyed. When a program recreates its swap chain before it releases the previous one, the old teardown frees the view that the new one presents into, and the window turns white. The patch counts references per client view and releases the view with its last user. A missing window data or client view no longer dereferences a null pointer.

### Display description cache

- ID: `dxmt-winemetal-cache-display-description`
- File: `patches/dxmt/0007-winemetal-cache-display-description-per-display-ID.patch`
- Source: original runtime change, derived from an Arknights `Time Profiler` capture of repeated uncached `ColorSyncProfileCreateWithDisplayID` calls
- Gate: none, always applied on both lanes
- Checks: `winemetal.so` builds. In `Time Profiler`, `ColorSyncProfileCreateWithDisplayID` drops from over 50% of `winemetal.so` CPU time to near zero.
- Removal: upstream DXMT caches display descriptions in `_WMTGetDisplayDescription`

The patch caches `_WMTGetDisplayDescription` per `CGDirectDisplayID` for 2 s, which avoids per-frame ColorSync disk and XPC calls.

## ACE

Each ACE patch has its own default-on gate. There is no master switch. All four are Endfield FineWine ports.

- [`wine-ace-ntoskrnl-surface`](../patches/wine/0003-ntoskrnl-arknights-ace-imports.patch) (`0003`)
    - Gate: `LMISXH_AKMOCL_ACE_IMPORTS`
    - Adds the non-X11 kernel surface that the ACE client needs: process image name and primary-token support, thread process and context accessors, current-thread process and process-ID aliases, and process-object metadata lifetime handling.
    - Adds the `KeCapturePersistentThreadState` stub, which logs its arguments and returns `STATUS_NOT_IMPLEMENTED`. Adds the callable `SeSetAuditParameter` no-op, which returns `STATUS_SUCCESS` when the gate is on. Neither stub dereferences or writes through a pointer. Adds physical-memory compatibility stubs.
    - `PsGetProcessImageFileName` and `PsGetProcessExitStatus` stay unconditional for valid process objects and follow their kernel `_In_` contract. Other general process accessors ignore the gate.
    - Wine 11.17 already provides the process session and creation-time accessors and the bug-check callback exports, so the patch omits them.
    - The ARM copy is reduced to three exports that Wine 11.22 lacks.
    - Checks: compile both architectures. Exercise gated and general routes.
    - Removal: upstream Wine or the workspace queue exports `PsGetCurrentThreadProcess`, `PsGetCurrentThreadProcessId`, and `SeSetAuditParameter` from `ntoskrnl.exe`.
- [`wine-ace-relative-wait`](../patches/wine/0013-ntdll-ace-qpc-relative-wait.patch) (`0013`)
    - Gate: `LMISXH_AKMOCL_ACE_TIMING`
    - Routes negative relative `NtDelayExecution` waits through the QPC path. Absolute, zero, alertable, and default waits are unchanged.
    - Checks: focused wait tests.
- [`wine-ace-dispatcher-spoof`](../patches/wine/0014-kernel32-ace-dispatcher-spoof.patch) (`0014`)
    - Gate: `LMISXH_AKMOCL_ACE_DISPATCHER`
    - Works around the `GetProcAddress` int3 stub of `KiUserApcDispatcher` and `KiUserCallbackDispatcher`. The stub is x86 machine code, so the patch is x86-only. It uses no process-name heuristics.
    - Checks: compile. Dispatcher startup.
- [`wine-ace-rosetta-workarounds`](../patches/wine/0015-macos-rosetta-ace-workarounds.patch) (`0015`)
    - Gate: `LMISXH_AKMOCL_ACE_ROSETTA`
    - Adds bounded multi-byte NOP decoding and classifies the ACE privileged-instruction fault that Rosetta reports as an invalid-opcode trap. CrossOver CET and XGETBV handling is unchanged. The patch changes `signal_x86_64.c`.
    - Checks: compile. Exercise inactive and enabled routes.

The patch order for the ACE routes is `0003`, `0013`, `0014`, `0015`. Validate in an isolated prefix: launcher startup, ACE initialization, gameplay, and clean shutdown.

## CEF

- [`wine-cef-bilibili-stackbase`](../patches/wine/0006-ntdll-bilibili-cef80-stack-base.patch) (`0006`)
    - Gate: `LMISXH_AKMOCL_CEF`, default on
    - Source: original runtime change
    - The generic CEF dispatcher is descriptor-driven. The Bilibili CEF 80.1.15 descriptor requires the `libcef.dll` basename, the three proven RVAs, and all expected bytes. It checks every value before it writes.
    - Checks: apply check and x86_64 loader compile.

Add a regional descriptor only with reverse-engineering evidence for its complete hash, RVA, and byte contract.

## Winsock

- ID: `wine-winsock-address-list-sort`
- File: `patches/wine/0005-ws2_32-address-list-sort.patch`
- Source: original change for this repository
- Gate: `LMISXH_AKMOCL_WINSOCK`, default on. Both lanes carry it.
- Inactive: the ioctl returns `WSAEOPNOTSUPP`, Wine's normal route
- Checks: build of each lane. Chromium asynchronous DNS uses the runtime resolver without `--disable-features=AsyncDns`.
- Removal: WineCX implements `SIO_ADDRESS_LIST_SORT`

Chromium's asynchronous DNS resolver calls `WSAIoctl(SIO_ADDRESS_LIST_SORT)` to order IPv6 destinations. Wine returned `WSAEOPNOTSUPP`, so CEF retried the call and an OAuth page stayed blank. The patch adds the constant and handles the ioctl in `ws2_32`. The returned list keeps the supplied order, because Chromium only needs a valid list. Windows applies RFC 6724 destination ordering, which needs the source addresses. The handler bounds `iAddressCount` against the input size before the address-array arithmetic and validates every address before the in-place shortcut. It completes the overlapped call through `IOCTL_AFD_WINE_COMPLETE_ASYNC` with `afd_complete_async_params`. The client can drop `--disable-features=AsyncDns` once the runtime carries it.

## AppContainer

- ID: `wine-userenv-appcontainer`
- File: `patches/wine/0004-userenv-appcontainer-apis.patch`
- Source: original change for this repository, derived from the client's scoped `UserenvCompat.c`
- Gate: `LMISXH_AKMOCL_APPCONTAINER`, default on. Both lanes carry it.
- Inactive: the AppContainer exports return `E_NOTIMPL`, and the `kernelbase` stubs stay
- Checks: build of each lane. Chromium's sandbox loads the AppContainer functions without a process-local `userenv.dll`.
- Removal: WineCX implements the remaining AppContainer surface

Chromium's sandbox loads these functions by name and checks that they resolve. Wine 11.17 exports `CreateAppContainerProfile` only as a stub. The patch adds `DeriveAppContainerSidFromAppContainerName`, `DeleteAppContainerProfile`, `GetAppContainerRegistryLocation`, and `GetAppContainerFolderPath`. The SID uses SHA-256 of the lowercased container name folded into an `APP_PACKAGE` SID. The registry and folder locations return `E_NOTIMPL`, which the sandbox does not require.

The patch also exports `CreateAppContainerToken` and `GetAppContainerNamedObjectPath` from `kernelbase.dll` as stubs. They return `FALSE` with `ERROR_CALL_NOT_IMPLEMENTED`. Without the exports, the `GetProcAddress` check aborts the browser with `app_container_base.cc:54 Check failed: fn`. The client can remove its `userenv.dll` shim and the `userenv=n,b` override once the runtime carries this patch.

## CN

The CN patches share one default-off gate, `LMISXH_AKMOCL_CN`.

- [`wine-cn-bilibili-layered-child`](../patches/wine/0007-win32u-winemac-bilibili-layered-child.patch) (`0007`)
    - Keeps Chromium's layered proxies for login and payment drawable inside the root Wine window.
    - Scope: the CN gate and `PCGamePlatform.exe`. Login keeps the `CMyWebViewDlg` parent-chain route, which supports nested dialogs.
    - Payment also requires an exact `Chrome_WidgetWin_0` `WS_CHILD` non-popup with an immediate `CefBrowserWindow` parent. Its `GA_ROOT` must be a non-child window of class `CPayDlg_P_` plus a nonempty suffix. The HWND, parent, and root process IDs must match. Only parent links count. The driver still requires `Chrome.WindowTranslucent` and a layered surface.
    - Each accepted child gets an in-root view with independent color and shape images, source alpha, `SourceConstantAlpha`, root-client geometry, reparent and hide cleanup, and USER hit testing.
    - `macdrv_init()` computes the Bilibili platform process test once on a Wine thread. `macdrv_is_bilibili_platform_process()` only reads the cached value, because the Cocoa main thread has no TEB on ARM64. A process with a `--type=` argument does not pass the test, so Chromium child processes keep Wine's normal behavior.
    - In the platform process, each visible window that is not minimized gets the level `CGShieldingWindowLevel() + 1`. The process uses the accessory activation policy, so it has no Dock icon and no menu bar. It activates only when Wine requests it.
    - Checks: the gate test in `scripts/tests/test_patches.py`, `win32u` and `winemac` compile, and the Bilibili payment-window rendering check.
- [`wine-cn-bilibili-join-all-spaces`](../patches/wine/0008-winemac-bilibili-join-all-spaces.patch) (`0008`)
    - Makes the Bilibili platform window join all Spaces, so it stays visible over a game in a native fullscreen Space.
    - Scope: the CN gate and `PCGamePlatform.exe`, through the `macdrv_is_bilibili_platform_process()` test of `0007`. In `adjustFullScreenBehavior:` it clears `FullScreenPrimary` and sets `CanJoinAllSpaces` and `FullScreenAuxiliary`. It applies only after `0007`.
    - Checks: `winemac` compile.

## Menu

- ID: `wine-menu-command-q-quit`
- File: `patches/wine/0011-winemac-command-q-quit.patch`
- Source: original runtime change
- Gate: `LMISXH_AKMOCL_MENU`, default on
- Inactive: Wine's Option-Command-Q key equivalent for Quit
- Checks: `winemac.so` compiles. The app menu shows Command-Q for Quit, Option-Command-Q does not quit, and Option-Command-H still hides other applications.
- Removal: the client no longer needs Command-Q to quit, or Wine offers an equivalent setting

The patch changes one line in `dlls/winemac.drv/cocoa_app.m`. It sets the Quit item to the Command modifier only, replacing Command plus Option. Hide Others and the other menu items keep their masks.

## Dock

- ID: `wine-winemac-squircle-app-icon`
- File: `patches/wine/0019-winemac-squircle-app-icon.patch`
- Source: original runtime change. It replaces the icon bridge that the client injected into the game process. The yaagl pull request 771 (`native/DockIconBridge.m`) is prior art.
- Gate: `LMISXH_AKMOCL_SQUIRCLE_ICON`, default on
- Inactive: Wine publishes the full-bleed executable icon
- Checks: `winemac.so` compiles. The Dock icon shows a rounded square inside the icon grid, sharp on a Retina display.
- Removal: the client no longer needs a squircle icon

The patch redraws the icon in `setApplicationIconFromCGImageArray:` with a drawing handler on a 512-point canvas. The source icon fits proportionally inside the centered 412-point square and stays centered, so a rectangular icon keeps its aspect ratio. The square is clipped to a rounded rectangle with a radius of 92 points. When the redraw fails, `winemac` publishes the original icon.

## Fullscreen

- ID: `wine-fullscreen-native-space`
- File: `patches/wine/0009-winemac-native-fullscreen-space.patch`
- Source: original runtime change to `dlls/winemac.drv`. It reuses the fullscreen toggle that WineCX already has for resizable windows and adds no code from another project.
- Gate: `LMISXH_AKMOCL_FULLSCREEN`, default off, read once in `setup_options`
- Inactive: the screen-sized window stays at `NSStatusWindowLevel + 1`
- Checks: the patch applies alone and after the CN patches on both Wine branches. `cocoa_app.m` passes a syntax check. See the manual checks below.
- Removal: the client no longer needs a native Space, or WineCX offers an equivalent control

The ARM copy has extra includes and an earlier shader-cache helper, so its `macdrv_main.c` hunks apply at an offset.

### Candidate windows

- A window is a candidate only when the gate is on, it participates in the window cycle, it is not a utility window, and it has no parent.
- Its last content rect from Wine must cover a screen, or the screen below the camera housing.
- A window with `CanJoinAllSpaces` or `Stationary` set, or one that ignores the cycle, is never a candidate. The CN patch `0008` also sets these bits for the Bilibili platform process.
- A window that prevents app activation or has no foreground cannot enter a Space. A window already in a Space stays there while another process's modal dialog disables it.
- The feature is off for the whole process when the program is `PlatformProcess.exe` or `PlatformProcess.original.helper.exe`, because the notice helper inherits the gate. This check does not depend on `LMISXH_AKMOCL_CN`.

### Space behavior

- The patch enters the Space with a deferred `toggleFullScreen:` call. It never changes the window frame inside a Space and reposts the actual frame to Wine at most twice for one requested rect.
- It leaves the Space when the rect from Wine no longer covers the screen. A user exit blocks automatic re-entry until the rect changes or the window is ordered out.
- Content clicks stay in the Wine view and do not reach the Cocoa frame drag handler. Layered windows stay auxiliary to the fullscreen game. In a Space the close button is enabled and sends the normal Win32 close.
- AppKit animates a Space transition as a live resize. The patch sends neither the resize start query nor the resize end event for it, so Wine sends no `WM_ENTERSIZEMOVE` or `WM_EXITSIZEMOVE`. Otherwise a game that starts fullscreen gets these messages from a nested query during startup and can crash.
- When Wine accepts a quit while a window is in a Space, the patch does not reply to AppKit, and Wine ends the process alone. This avoids a crash from the AppKit close snapshot and the Metal teardown running at once.
- The patch logs its decisions in the `macdrv` debug channel. It logs a warning when the Space content rectangle differs from the Wine monitor.

### Camera housing

The housing height is zero on Macs and screens without a camera housing, which keep their geometry. This geometry follows the gate in every process of the prefix, including the notice helper.

- On the primary screen, the origin of Wine moves below the housing. The Cocoa-to-Win32 flip, the raw Quartz pointer positions, the monitor and work rectangles, the desktop rectangle, and the height of every display mode of the main display use the housing height.
- Another screen only trims its own top housing rows from its monitor, work rectangle, and display modes. Its origin does not move, and no pointer or window position needs a conversion.
- The main thread reads the housing height, rounds it to whole points once, and publishes it to all threads. It posts a display change again when the value moves.
- AppKit reports the housing height in whole points of the current mode, so the share of the screen height shifts between modes. The patch latches that share per display from the initial display mode of the prefix. A mode that Wine sets never changes the latch.
- The housing rows of every mode, the current mode, and the monitor are the latched share times the height, rounded up. A saved mode keeps its height and still matches after a mode switch, also in a Retina mode.
- A display that leaves the screen list loses its latch. A process that starts while the desktop is not in its initial mode uses the share of the current mode.
- A mode request with the trimmed or the full height selects the real mode. The mode that CoreGraphics selects does not change.

### Manual checks

- A borderless fullscreen game window enters its own Space.
- Leaving the Space by the user stays left.
- A Wine resize below screen size leaves the Space.
- The cursor clip still holds after each change.
- A game that starts fullscreen enters the Space without a crash.
- Command-Q from a Space quits without a crash report.

## Patches without a section

The release verifier checks that this page names every lock patch. These patches exist only on `native-arm64`, in [`wine-build-new/patches/`](../wine-build-new/patches/) and [`wine-build-new/fex/`](../wine-build-new/fex/). Drop each one only when upstream Wine or FEX integrates the behavior.

| Patch | Gate | Default | Behavior |
| --- | --- | --- | --- |
| `wine-ntdll-carry-eflags-af-df` (`0001`) | `LMISXH_AKMOCL_EFLAGS` | on | Keeps PF, AF, and DF across ARM64EC context switches. Wine converts the CPSR packet bits 26, 27, and 19 in saved contexts. |
| `fex-arm64ec-restore-carried-eflags` (FEX `0001`) | `LMISXH_AKMOCL_EFLAGS` | on | Accepts the restored flags when FEX resumes x64 execution. Deploy it only with Wine `0001`. |
| `wine-ntdll-hybrid-thread-entry` (`0002`) | `LMISXH_AKMOCL_HYBRID_THREAD` | on | Starts a hybrid-module thread on its x64 export. Drop it when upstream does so without faulting. |
| `wine-ntdll-name-the-macos-loader-link-after-the-application` (`0016`) | `LMISXH_AKMOCL_LOADER_LINK` | on | Names the loader link and sets `WINEPRELOADERAPPNAME` after the program. With the gate off, it starts no link and no extra re-exec. |
| `wine-winemac-name-the-application-menu-after-the-program` (`0017`) | `LMISXH_AKMOCL_LOADER_LINK` | on | Shows `WINEPRELOADERAPPNAME` in the Hide and Quit menu items. With the gate off, it keeps the upstream menu name. |
| `wine-ntdll-promote-cx-unix-environment-variables` (`0018`) | none | always on | Promotes `__CX_UNIX_<name>` to the Unix environment of the child. It does nothing unless the program sets such a variable. |
