# DXMT patches

These patches apply to the DXMT pin of the lock. [Patch registry](../../docs/patch-registry.md#dxmt) describes each patch, and [provenance](provenance.md) lists sources and licenses. The [Wine patches](../wine/README.md) use runtime gates. DXMT patches have none. `DXMT_DEBUG` is a build-time switch.

| Number | File | Purpose | Targets |
| --- | --- | --- | --- |
| 0001 | `0001-dxmt-skip-release-present-statistics.patch` | Skip release present statistics work | x86, ARM |
| 0003 | `0003-build-compile-the-native-winemetal-target-as-Objecti.patch` | Build the native `winemetal.so` as Objective-C in a cross build | ARM only |
| 0004 | `0004-winemetal-keep-a-window-s-Metal-view-alive-until-its.patch` | Keep a window's Metal view alive until its last swapchain is released | ARM only |
| 0007 | `0007-winemetal-cache-display-description-per-display-ID.patch` | Cache `_WMTGetDisplayDescription` per `CGDirectDisplayID` for 2 s | x86, ARM |
