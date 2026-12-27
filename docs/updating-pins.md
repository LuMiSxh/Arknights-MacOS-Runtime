# Updating pins

[`runtime.lock.toml`](../runtime.lock.toml) pins four upstream inputs for `rosetta-x86_64`: Wine, DXMT, the base archive, and nixpkgs. `native-arm64` pins a catalog release plus its own Wine, FEX, and DXMT sources. `just pins update` moves the first four and rewrites every mention of a pin in the repository. `--only wine-arm64` moves the catalog release. [Releasing](releasing.md) covers the step after.

## Current pins

<!-- pin-block:table -->
| Pin | Value |
| --- | --- |
| `wine.commit` | `a54b8240683e92bf4c15cb1ba6bf92a9539bd768` |
| `wine.version` | `11.17` |
| `dxmt.commit` | `0060b56d03e841f345dd6c261342b43a8cf8ad4a` |
| `dxmt.version` | `0.80-438-g0060b56` |
| `base.tag` | `v4.7.3` |
| `base.url` | `https://github.com/dappermint/Whisky/releases/download/v4.7.3/Libraries.tar.gz` |
| `base.sha256` | `a4b5d63493f80698cce5cad8e7212d9a51c8292037b00c478f4652636fcfd331` |
| `base.recipe` | `0bf3eabc2f0d95154282eb86b11205cbbaae6c65` |
| `nixpkgs.commit` | `ac62194c3917d5f474c1a844b6fd6da2db95077d` |
<!-- /pin-block -->

## Pin rules

| Pin | Rule |
| --- | --- |
| Wine | Tip of the highest `wine11<N>` branch of `dappermint/winecx`. The version comes from the `VERSION` file at that commit. |
| DXMT | Head of the default branch of `3Shain/dxmt`. The version has the `git describe` form `<tag>-<commits>-g<sha>`. |
| Base archive | Newest `dappermint/Whisky` release with a `Libraries.tar.gz` asset. The hash comes from the asset digest. The recipe commit is the commit of the tag `runtime-<release tag>` in `dappermint/winecx-gptk`. |
| nixpkgs | Tip of the channel branch `NIXPKGS_CHANNEL` in `scripts/pins/resolve.py` (`nixos-25.05`). The DXMT build needs `llvmPackages_15`, which later channels removed. Moving the channel is a manual decision: change the constant, then review the library closure. |
| `wine-arm64` | Newest catalog release, or the one named by `--release ID`. The command pins the SHA-256 of the downloaded bytes, because the catalog digest is only a hint. It needs `ARM64_RUNTIME_CATALOG_URL`. |

## Update

1. Set `GITHUB_TOKEN` or `GH_TOKEN` to avoid the API rate limit.
2. Run `just pins update --dry-run`. It resolves the new state, writes nothing, and prints old pin, new pin, and status.
3. Run `just pins update`. Add `--only wine`, `dxmt`, `base`, `nixpkgs`, or `wine-arm64` to update one pin. The default run skips `wine-arm64`.

The command stops with no changes when it cannot resolve the base archive or its recipe commit, or when the API gives no digest for the asset.

## Patch guard

Before it moves the Wine or DXMT pin, the command fetches the new commit into a temporary directory. It runs `git apply --check` and then `git apply` for each patch of that component, in lock order. For DXMT it checks the patches of each lane, each time from a clean tree.

When a patch fails, the command keeps the old pin of that component and prints the failed patch and the reason. The other components still update, and the exit status stays 0. Port the failed patch to the new commit, then update again.

## After the update

1. Run `just check`. It runs the lock validation and the license check.
2. Review the gates in the [patch registry](patch-registry.md) for the new commits.
3. Review the Wine and DXMT license statements when the upstream license can change.
4. Update the MoltenVK and Wine Gecko entries in `lanes.rosetta-x86_64.base.provenance` by hand when the new base archive changes them. For MoltenVK, update `commit` and `version`, and the matching entry in `LICENSES/index.toml`.
5. Dispatch the release workflow, then update the client pin in the client repository.

## Pin mentions

`just pins check` works offline and fails when a marker or an allowlisted file disagrees with the lock. `just check` runs it.

### Markdown markers

1. Pick a key from `pins_from_lock` in [`scripts/pins/mentions.py`](../scripts/pins/mentions.py).
2. Write the marker around the value. Add `|code` for a code span, and keep the marker outside the backticks.
3. Run `just pins update --dry-run`, then `just check`.

```markdown
Wine <!-- pin:wine.version -->11.17<!-- /pin -->
<!-- pin:wine.commit|code -->`a54b8240683e92bf4c15cb1ba6bf92a9539bd768`<!-- /pin -->
```

Fenced code blocks are not scanned. An unknown key fails the check. Put `<!-- pin-block:table -->` and `<!-- /pin-block -->` on their own lines for the generated table.

### Other files

1. Add the path and its keys to `ALLOWLIST` in `scripts/pins/mentions.py`.
2. Run `just check`. It fails when the file lacks the value of a key.

The update replaces the old value of each key with the new one and leaves other prose unchanged.
