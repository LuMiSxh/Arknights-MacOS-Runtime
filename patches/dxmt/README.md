# DXMT patches

Patches 0001 and 0007 apply to both `rosetta-x86_64` and `native-arm64`. Patches 0003 and 0004 apply to the `native-arm64` target.

| Number | File | Purpose | Gate variable | Default | Targets |
| ------ | ---- | ------- | ------------- | ------- | ------- |
| 0001 | `0001-dxmt-skip-release-present-statistics.patch` | Skip release present statistics work | `DXMT_DEBUG` (build gate) | not applicable | x86, arm64 |
| 0003 | `0003-build-compile-the-native-winemetal-target-as-Objecti.patch` | Build the native `winemetal.so` as Objective-C in a cross build | none | always applied | arm64 only |
| 0004 | `0004-winemetal-keep-a-window-s-Metal-view-alive-until-its.patch` | Keep a window's Metal view alive until its last swapchain is released | none | always applied | arm64 only |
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

## Static validation

1. Apply the patch with `git apply` from the DXMT source root.
2. Check that the patch gates only `UpdateStatistics` and `statistics.compute`.
3. Compile DXMT through the build workflow on Apple Silicon.

See [provenance.md](provenance.md) for the source, author, and license.
