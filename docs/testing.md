# Testing

This page lists the checks that run before a release and the manual canary. [Releasing](releasing.md) describes the workflow that runs them.

> [!IMPORTANT]
> Automated checks can fetch and compile verified inputs. They never execute Wine or a game. Only the manual canary tests runtime behavior.

## Automated checks

1. Run `just check` for unit tests, lint, lock validation, pin and license checks, and workflow syntax.
2. Run `just monitor` to verify every pinned upstream commit and report newer heads. It never changes the lock. A changed head is informational. An unreachable or missing pin fails the monitor.
3. Run `just prepare`. It applies every patch in lock order without fuzz. Use `--skip-patch ID` to leave one patch out before a rebase.
4. Run `just build`, then `just verify`. The verifier checks archive paths, file types, DXMT native-loader markers, dependency references, and deployment targets.
5. To test one lane in CI, dispatch **Runtime Build** with `channel` set to `candidate` and one `target`. The lane smoke job runs after the build.

The source monitor also runs weekly (Saturday, 04:00 UTC) and on manual dispatch.

Locally rebuilt D3D10, D3D11, and DXGI DLLs need the DOS stub of `scripts/build_common.py`. Otherwise Wine's builtin marker overrides native-first loading. Keep the builtin marker on `winemetal.dll`.

## Hardware canary

Run the canary in an isolated prefix against the current-runtime control. Record the runtime commit, lock, Mac, macOS version, prefix history, display, and audio devices. Test the absent, `0`, invalid, and `1` values of each gate. Test every gate absent, each gate alone, and all enabled, in fresh and existing prefixes, with clean shutdown.

| Area | Check |
| --- | --- |
| Audio | Switch built-in, wired, Bluetooth, and HDMI defaults during playback. Test disconnect, reconnect, mute, volume, sleep and wake, browser audio, and a long session. |
| Hardware Cursor | Confirm that only `a9d41799f1af1868f2db495671227cd4.bin` (Yostar, Taiwan) or `f7bcd64480c4566f25d65d642f5fba95.bin` (China) is hidden. Confirm that the game still shows and moves the macOS pointer. |
| Performance | Build with the DXMT patch and restart the game. Run a startup and rendering smoke test. Record crashes, missing effects, and frame times against the preceding control. |
| ACE | Record launcher startup, ACE initialization, gameplay, and clean shutdown. |
| CEF | Confirm that turning the gate off keeps Wine's normal loader. Exercise the Bilibili descriptor only with its matching module and bytes. |
| CN | On Bilibili, complete a captcha. Verify the layered renderer and a translucent error toast, including nested dialogs with a `CMyWebViewDlg` parent chain where available. |

The CN payment window is a `Chrome_WidgetWin_0` `WS_CHILD` non-popup parented by `CefBrowserWindow`, with a non-child `CPayDlg_P_<suffix>` root and one Windows PID across renderer, parent, and root. The driver must still observe `Chrome.WindowTranslucent` and a layered surface. Offline tests cover the captured tree and the wrong-parent, root, style, PID, owner-only, and missing-property cases. Manual payment rendering is still required.

## Frametime capture

1. On macOS 27, start the client, navigate to the fixed scene, and warm it up.
2. Run `just frametime-record CASE SECONDS` and begin the scene when instructed.
3. Restart the game before every comparison.
4. Capture same-binary A/A runs first to measure variation. Then capture A/B runs with the same scene, settings, warm-up, and duration.

The harness never launches Wine, the client, or the game. It stores raw `.atrc` traces, timeline overviews, and the manifest under `.build/frametimes/`.
