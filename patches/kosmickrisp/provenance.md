# KosmicKrisp patch provenance

## Source pin

- Upstream: [Mesa](https://gitlab.freedesktop.org/mesa/mesa), driver `src/kosmickrisp`
- Mesa commit: `aef7195d4f0eb45087c1d3c2baa596595efe6d96` (`main`, "nv50/ci: update nv96 results")
- Series head: `a0edf18acea5796ade7ea22c455db468c6badc98` (`kk-endfield`, 8 patches)
- Series tree: `7f17a3a69e86ad9bfc5a9193c9bf2a93a7473f53` (`kk-endfield^{tree}`)
- License: MIT, matching the SPDX headers of the modified files

`runtime.lock.json` does not carry this pin. Its source components are fixed to `wine`,
`dxmt`, and `fex`.

The driver is built locally on one Mac. It links Homebrew `libSPIRV-Tools`, so the build
only runs there. The installed driver lives outside the runtime lanes.

## Authorship

Original runtime changes by the runtime maintainers. They are not ported from another
project. The patches come from the `kk-endfield` branch of a local Mesa clone through
`git format-patch`. Commits `91916fe1`, `a93b6252`, `562f7e2c`, `9db693fa`, `072376f1`,
`1e3785c3`, `8c71652c`, and `a0edf18a` sit directly on `aef7195d4f0eb45087c1d3c2baa596595efe6d96`.
The pruned series drops the superseded queue-residency commit patch, the diagnostic event
tracer, the layer residency refcount fallback, the frame-latency throttle, and the GPU hang
debugger. The series applies cleanly to the pin and yields the same tree as `kk-endfield`.

## Missing integration

1. Add a `mesa` source component to the lock schema, with repository, full commit, and
   patch list.
2. Add a prepare step that clones the pinned commit and applies `patches/kosmickrisp/`.
3. Add a build step that runs Meson for the `kosmickrisp` driver and installs the ICD.
4. Add a lane output that stages the driver, its ICD manifest, and `VK_DRIVER_FILES` wiring.
5. Add the MIT license text to `LICENSES/` and the runtime inventory.
