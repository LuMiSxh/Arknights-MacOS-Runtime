# Wine patch provenance

This page records the source and author of each Wine patch. [Patch registry](../../docs/patch-registry.md) describes behavior. Every Wine patch keeps the LGPL-2.1-or-later license of Wine. The ARM copies and the ARM-only patches are in [`wine-build-new/provenance.md`](../../wine-build-new/provenance.md).

## Source pins

- Wine base: `dappermint/winecx` at <!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin --> (Wine <!-- pin:wine.version -->11.17<!-- /pin -->)
- ACE reference: [`stoicswe/Endfield_FineWine`](https://github.com/stoicswe/Endfield_FineWine) at `e5d4ccad235eefe32d912733e57e4c0bb53a5b58`, patch sets `stage1-macos` and `stage2-dwproton`. It records the original dw-proton and Endfield work and authors.

## Patches

| Patch | Origin |
| --- | --- |
| `0003` ACE imports | Endfield FineWine port of the non-X11 kernel surface. |
| `0004` AppContainer | Original change, derived from the client's scoped `RuntimeSupport/Vuplex/UserenvCompat.c`. Reference: the Microsoft AppContainer `userenv.dll` contract and the client shim's Windows-compatible SID derivation. |
| `0005` Winsock | Original change. Reference: the Microsoft Winsock `SIO_ADDRESS_LIST_SORT` contract. |
| `0006` CEF | Original change. |
| `0007` Bilibili layered child | Original change for the verified client window contract. |
| `0008` Bilibili join all Spaces | Original change. |
| `0009` Native fullscreen Space | Original change to `dlls/winemac.drv`. It adds no code from another project. |
| `0010` Hardware cursor | Original change, prompted by a [user report](https://www.reddit.com/r/arknights/comments/1vorlzp/pc_client_fix_for_the_annoying_mouse_stuttering/). |
| `0011` Command-Q | Original change. |
| `0012` Audio default output | Port of Wine draft MR [!11370](https://gitlab.winehq.org/wine/wine/-/merge_requests/11370), `winecoreaudio: Expose virtual endpoints for default devices`. See below. |
| `0013` ACE timing | Endfield FineWine port. |
| `0014` ACE dispatcher | Endfield FineWine port. |
| `0015` ACE Rosetta | Endfield FineWine port. |
| `0019` Squircle icon | Original change. The yaagl pull request 771 (`native/DockIconBridge.m`) is prior art. |

The Endfield FineWine reference records the original authors of `0003`, `0013`, `0014`, and `0015`.

`0004` and `0005` derive from `dappermint/winecx`, branch `arm64-1117`, commit `c8ef4872c1d53120b80aa92185fc7e295d94d092`.

- `0004` changes `dlls/userenv/userenv_main.c`, `dlls/userenv/userenv.spec`, `dlls/kernelbase/kernelbase.spec`, and `dlls/kernelbase/security.c`.
- `0005` changes `include/winsock2.h`, `include/wine/afd.h`, `dlls/ws2_32/socket.c`, and `dlls/ntdll/unix/socket.c`.

## 0012 Audio default output

- Upstream project: [Wine](https://gitlab.winehq.org/wine/wine)
- Upstream patch commits: `4d143f4cdbba2302799c29d67bf404ba2a60004f` and `65140f3139855dcc3fb96091210e3bb95ac7327f`
- Original author: Rhodri Richards (`rhodri.development@gmail.com`)
- License: the modified Wine source file is LGPL-2.1-or-later, and this patch uses the same license. Preserve the Wine copyright and license header when you distribute a built runtime.

> [!WARNING]
> This patch carries an unmerged Wine draft. The draft can change its endpoint-notification semantics, so a successful compile does not prove upstream compatibility. The patch adds no third-party dependency.
