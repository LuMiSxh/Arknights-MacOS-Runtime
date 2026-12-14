# DXMT patch provenance

## Source pin

- Upstream: [3Shain/dxmt](https://github.com/3Shain/dxmt)
- DXMT commit: <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- DXMT version: <!-- pin:dxmt.describe|code -->`v0.80-438-g0060b56`<!-- /pin -->
  (unreleased post-<!-- pin:dxmt.tag -->0.80<!-- /pin --> canary)
- License: LGPL-2.1-or-later, matching the pinned DXMT revision and the modified
  source files

## 0001 Release present statistics

Original runtime optimization by the runtime maintainers. It is not ported from
another project.

The patch changes the DXMT present path only. It keeps the frame counters,
per-frame measurements, and debug HUD unchanged, and gates only the
release-dead aggregation and presentation update work.

## 0003 Objective-C for the native winemetal target

Original runtime build fix. The DXMT cross build adds `-arch` to native targets, where the clang
driver does not turn `-ObjC` into an Objective-C input. The target passes `-x objective-c` instead.
The change keeps DXMT's LGPL-2.1-or-later license.

## 0004 Metal view reference count

Ported from FineWine (commit `59b13b0`),
`patches/dxmt/0009-winemetal-refcount-metal-view-per-window.patch`, FineWine's own fix. Only the
include placement differs from the FineWine patch. FineWine states no license of its own; the
modified file is DXMT source under LGPL-2.1-or-later.

## 0007 Cache display description in winemetal

Original runtime change under DXMT's LGPL-2.1-or-later license, derived from an Arknights `Time Profiler`
capture showing repeated uncached `ColorSyncProfileCreateWithDisplayID` calls in `_WMTGetDisplayDescription`.
