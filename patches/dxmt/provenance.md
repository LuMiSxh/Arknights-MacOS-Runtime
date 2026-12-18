# DXMT patch provenance

## Source pin

- Upstream: [3Shain/dxmt](https://github.com/3Shain/dxmt)
- Commit: <!-- pin:dxmt.commit|code -->`0060b56d03e841f345dd6c261342b43a8cf8ad4a`<!-- /pin -->
- Version: <!-- pin:dxmt.describe|code -->`v0.80-438-g0060b56`<!-- /pin --> (unreleased post-<!-- pin:dxmt.tag -->0.80<!-- /pin --> canary)
- License: LGPL-2.1-or-later, matching the pinned revision and the modified source files

## Patches

- `0001` is an original runtime optimization by the runtime maintainers. It is not ported from another project.
- `0003` is an original runtime build fix under DXMT's license.
- `0004` is ported from FineWine (commit `59b13b0`), `patches/dxmt/0009-winemetal-refcount-metal-view-per-window.patch`, FineWine's own fix. Only the include placement differs. FineWine states no license of its own, and the modified file is DXMT source under LGPL-2.1-or-later.
- `0007` is an original runtime change under DXMT's license, derived from an Arknights `Time Profiler` capture.
