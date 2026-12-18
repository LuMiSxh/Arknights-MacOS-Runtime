# Wine patches

These patches apply to the `rosetta-x86_64` lane in numeric order. The `native-arm64` export in [`wine-build-new/patches/`](../../wine-build-new/README.md) keeps the same numbers, names, and gate semantics, but its copies can differ in content. [Patch registry](../../docs/patch-registry.md) describes each patch. [Provenance](provenance.md) lists sources and authors. The [DXMT patches](../dxmt/README.md) have their own table.

## Gates

- Each patch has one gate variable, `LMISXH_AKMOCL_<NAME>`, or none. There is no master switch.
- A default-on gate is on when the variable is unset or exactly `1`. Any other value turns the patch off, including `0`, `false`, an empty string, and a typo.
- A default-off gate is on only for exactly `1`.
- Each patch parses only its own gate.

## Numbering

- A patch number names one patch in both lanes. A shared patch keeps its number and file name in `patches/wine/` and `wine-build-new/patches/`.
- A lane-only patch takes the next unused number in both lanes and leaves a gap in the other. Never reuse a number. `just validate` enforces this.
- `0012` to `0015` are x86-only. `0001`, `0002`, and `0016` to `0018` are ARM-only and live only in `wine-build-new/patches/`.

## Patch table

| Number | File | Purpose | Gate variable | Default | Targets |
| --- | --- | --- | --- | --- | --- |
| 0001 | `0001-ntdll-carry-eflags-af-df.patch` | Carry PF, AF, and DF across ARM64EC contexts | `LMISXH_AKMOCL_EFLAGS` | on | ARM only |
| 0002 | `0002-ntdll-hybrid-thread-entry.patch` | Start a hybrid-module thread on its x64 export | `LMISXH_AKMOCL_HYBRID_THREAD` | on | ARM only |
| 0003 | `0003-ntoskrnl-arknights-ace-imports.patch` | ACE kernel imports and process metadata | `LMISXH_AKMOCL_ACE_IMPORTS` | on | x86, ARM |
| 0004 | `0004-userenv-appcontainer-apis.patch` | AppContainer exports for the Chromium sandbox | `LMISXH_AKMOCL_APPCONTAINER` | on | x86, ARM |
| 0005 | `0005-ws2_32-address-list-sort.patch` | `SIO_ADDRESS_LIST_SORT` for Chromium asynchronous DNS | `LMISXH_AKMOCL_WINSOCK` | on | x86, ARM |
| 0006 | `0006-ntdll-bilibili-cef80-stack-base.patch` | Descriptor-driven CEF 80.1.15 loader patch | `LMISXH_AKMOCL_CEF` | on | x86, ARM |
| 0007 | `0007-win32u-winemac-bilibili-layered-child.patch` | Bilibili layered child window route | `LMISXH_AKMOCL_CN` | off | x86, ARM |
| 0008 | `0008-winemac-bilibili-join-all-spaces.patch` | Bilibili platform window joins all Spaces | `LMISXH_AKMOCL_CN` | off | x86, ARM |
| 0009 | `0009-winemac-native-fullscreen-space.patch` | Native fullscreen Space for the game window | `LMISXH_AKMOCL_FULLSCREEN` | off | x86, ARM |
| 0010 | `0010-ntdll-hide-software-cursor-asset.patch` | Hide the software cursor asset | `LMISXH_AKMOCL_CURSOR` | off | x86, ARM |
| 0011 | `0011-winemac-command-q-quit.patch` | Command-Q for the application menu Quit item | `LMISXH_AKMOCL_MENU` | on | x86, ARM |
| 0012 | `0012-winecoreaudio-default-output.patch` | CoreAudio default-output follow | `LMISXH_AKMOCL_AUDIO` | on | x86 only |
| 0013 | `0013-ntdll-ace-qpc-relative-wait.patch` | ACE QPC relative wait | `LMISXH_AKMOCL_ACE_TIMING` | on | x86 only |
| 0014 | `0014-kernel32-ace-dispatcher-spoof.patch` | x86 dispatcher lookup spoof | `LMISXH_AKMOCL_ACE_DISPATCHER` | on | x86 only |
| 0015 | `0015-macos-rosetta-ace-workarounds.patch` | Rosetta ACE privileged-instruction workarounds | `LMISXH_AKMOCL_ACE_ROSETTA` | on | x86 only |
| 0016 | `0016-ntdll-name-the-macos-loader-link-after-the-application.patch` | Name the loader link after the program | `LMISXH_AKMOCL_LOADER_LINK` | on | ARM only |
| 0017 | `0017-winemac-name-the-application-menu-after-the-program.patch` | Name the application menu after the program | `LMISXH_AKMOCL_LOADER_LINK` | on | ARM only |
| 0018 | `0018-ntdll-promote-cx-unix-environment-variables.patch` | Promote `__CX_UNIX_<name>` to the child Unix environment | none | always on | ARM only |
| 0019 | `0019-winemac-squircle-app-icon.patch` | Squircle Dock icon on the macOS icon grid | `LMISXH_AKMOCL_SQUIRCLE_ICON` | on | x86, ARM |

`0007` and `0008` share `LMISXH_AKMOCL_CN`, and `0016` and `0017` share `LMISXH_AKMOCL_LOADER_LINK`. `0001` shares `LMISXH_AKMOCL_EFLAGS` with the paired FEX patch. The ACE routes `0003` and `0013` to `0015` stay separate from the Bilibili renderer family. The Global client does not need `LMISXH_AKMOCL_CN`.
