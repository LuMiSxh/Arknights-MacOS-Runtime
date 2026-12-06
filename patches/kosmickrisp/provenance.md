# KosmicKrisp patch provenance

## Source pin

- Upstream: [Mesa](https://gitlab.freedesktop.org/mesa/mesa), driver `src/kosmickrisp`
- Mesa commit: `6faf5977d56fb4d7b859a6047590e30b2573f811` (`main`, "nvk: Fix alignment for
  GetDeviceBufferMemoryRequirements()")
- Series head: `cdc89dada2db277a9c77b02ae49bad18d98c4999` (`kk-endfield`, 12 patches)
- Series tree: `8e1e13985c6e7f150bd7ca48f976e43d0089a7cb` (`kk-endfield^{tree}`)
- License: MIT, matching the SPDX headers of the modified files and the new `kk_trace.c`
  and `kk_trace.h`, and the new `kk_hang.c`, `kk_hang.h`, `kk_hang_probe.c`, and
  `kk_hang_probe.h`

`runtime.lock.json` does not carry this pin. Its source components are fixed to `wine`,
`dxmt`, and `fex`.

The driver is built locally on one Mac. It links Homebrew `libSPIRV-Tools`, so the build
only runs there. The installed driver lives outside the runtime lanes.

## Authorship

Original runtime changes by the runtime maintainers. They are not ported from another
project. The patches come from the `kk-endfield` branch of a local Mesa clone through
`git format-patch`. Patches 0006 to 0009 come from commits `857a5316`, `15d71b98`,
`dc81237d`, and `d502897f` on top of `d14eb82c`. Patches 0010 and 0011 come from commits `8c5d5056`
and `931c1f70` on top of `d502897f`. Patch 0012 comes from commit `cdc89dad` on top of
`931c1f70`. The series applies cleanly to the pin and yields the same tree as `kk-endfield`.

## Missing integration

1. Add a `mesa` source component to the lock schema, with repository, full commit, and
   patch list.
2. Add a prepare step that clones the pinned commit and applies `patches/kosmickrisp/`.
3. Add a build step that runs Meson for the `kosmickrisp` driver and installs the ICD.
4. Add a lane output that stages the driver, its ICD manifest, and `VK_DRIVER_FILES` wiring.
5. Add the MIT license text to `LICENSES/` and the runtime inventory.
