# Runtime archive, manifest, and delta format

This document is the contract between this repository and the client (runtime contract 5).
Each release publishes one manifest, `runtime.json`. It tells the client what to download.

## Assets

The release tag carries the version, so asset names do not repeat it.
Each release `v<to>` publishes these assets. `<arch>` is `x86_64` or `arm64`.

| Asset | Content |
|---|---|
| `runtime.json` | Runtime manifest (contract 5). One file for both lanes. |
| `runtime-<arch>.tar.xz` | Full runtime archive (archive schema 3). |
| `runtime-<arch>-from-<from>.delta.tar.xz` | Delta from release `<from>` to `<to>` (delta schema 1). `<from>` is a bare version, for example `1.0.1`. |
| `source-<arch>.tar.xz` | Source archive. `x86_64`: the patched Wine and DXMT sources and the build scripts. `arm64`: the patches of this project, `runtime.lock.toml`, and `docs/arm/README.md`. |
| `inventory-<arch>.tsv` | Runtime component inventory. |

Each release also publishes `provenance.json`, `THIRD-PARTY-NOTICES.txt` and `SHA256SUMS`.
`SHA256SUMS` lists every other asset as `<64 lowercase hex>  <asset name>\n`, sorted by name, so `shasum -a 256 -c SHA256SUMS` verifies a download.

## Runtime manifest (contract 5)

The `combine` job writes `runtime.json` after the deltas exist, so it lists exactly the deltas that the release carries.
The client repository stores the asset byte for byte, and the app bundles that file. Do not edit it by hand.
The file is UTF-8 with two-space indentation, a trailing newline, and the keys in the order shown.

```json
{
  "schemaVersion": 5,
  "version": "1.1.0",
  "lanes": {
    "x86_64": {
      "minimumMacOS": "15.0",
      "archive": {
        "url": "https://github.com/LuMiSxh/Arknights-MacOS-Runtime/releases/download/v1.1.0/runtime-x86_64.tar.xz",
        "sha256": "<64 hex>",
        "sizeBytes": 58388328
      },
      "deltas": [
        {
          "from": "1.0.8",
          "url": "https://github.com/LuMiSxh/Arknights-MacOS-Runtime/releases/download/v1.1.0/runtime-x86_64-from-1.0.8.delta.tar.xz",
          "sha256": "<64 hex>",
          "sizeBytes": 145516
        }
      ],
      "components": {
        "wine": { "version": "11.17", "repository": "https://github.com/dappermint/winecx", "commit": "<40 hex>" },
        "dxmt": { "version": "0.80-438-g0060b56", "repository": "https://github.com/3Shain/dxmt", "commit": "<40 hex>" },
        "moltenvk": { "version": "1.4.2", "repository": "https://github.com/KhronosGroup/MoltenVK", "commit": "<40 hex>" }
      }
    },
    "arm64": { "…": "same fields; components are wine and dxmt" }
  }
}
```

| Field | Rule |
| --- | --- |
| `schemaVersion` | Integer 5. It covers this file, the archive layout, and the delta format. Increment it when an existing client cannot use the release. |
| `version` | Release version without `v`. Both lanes share it. |
| `lanes` | Exactly the keys `x86_64` and `arm64`. |
| `minimumMacOS` | `major.minor`. |
| `archive`, `deltas[]` | `url`, `sha256` (64 lowercase hex), `sizeBytes` (positive integer). Every URL is `https://github.com/LuMiSxh/Arknights-MacOS-Runtime/releases/download/v<version>/<asset>`. |
| `deltas[].from` | The installed version that the delta starts from. Unique per lane. The list can be empty. |
| `components` | `x86_64`: `wine`, `dxmt`, `moltenvk`. `arm64`: `wine`, `dxmt`. Each has `version`, `repository` (https, no `.git` suffix) and `commit` (40 lowercase hex). |

The release scripts and the client tooling reject unknown and missing keys.
The app rejects another `schemaVersion` and ignores unknown keys.
The manifest has no build provenance. The release asset `provenance.json` records it.

## Archive layout that the client relies on

| Path | Lanes | Use in the client |
| --- | --- | --- |
| `bin/Arknights` | both | Symlink to `wine64`. The client starts the game through it. |
| `bin/wine64`, `bin/wineserver` | both | Executables. |
| `lib/wine/aarch64-unix/Arknights.app` | `arm64` | Signed loader bundle. The client checks its signature. |
| `DXMT/x64/d3d10core.dll`, `d3d11.dll`, `dxgi.dll` | both | Copied into `system32` of the prefix. |
| `DXMT/x64/winemetal.dll` | `x86_64` | Copied into `system32` of the prefix. |
| `share/wine/wine.inf` | both | Wine builds the prefix from it. The client compares its time with the prefix stamp and then updates the prefix. |

The release gate proves these paths for each lane from the lane `interface` in `runtime.lock.toml`.
It does not verify the signature of the loader bundle.

The client also uses these directories when they are present:

| Path | Lanes | Use in the client |
| --- | --- | --- |
| `lib/wine/x86_64-windows` | `x86_64` | Replaces identical libraries in `system32` of the prefix with APFS clones. |
| `lib/wine/aarch64-windows` | `arm64` | Replaces identical libraries in `system32` of the prefix with APFS clones. |
| `lib/wine/i386-windows` | `arm64` | Replaces identical libraries in `syswow64` of the prefix with APFS clones. |

When a directory is missing, the client keeps the copies that Wine made. The prefix uses more disk space.
The `x86_64` archive has no `i386-windows`.

## Full archive (archive schema 3)

- Compression: one xz stream (LZMA2, preset 9 extreme, CRC64 check).
- Container: POSIX tar (PAX headers allowed).
- Root: exactly one top-level directory, `Runtime/`.
  Its contents are the installed runtime root, unchanged: `bin/`, `lib/`, `share/`, `DXMT/`, `Licenses/`, `NOTICE.md`.
- Entry types: directories, regular files and relative symlinks. No hardlinks, devices or FIFOs.
- Determinism: entries are sorted by path, mtime is 0, uid and gid are 0, user and group names are empty.
  Regular files have mode `0755` when executable and `0644` otherwise; directories have `0755`.
  The same input tree therefore produces the same archive bytes.

An archive or a delta never contains `RUNTIME.json`.
The client writes its own install record with that name into the installed root after extraction.

## Delta (delta schema 1)

A release or a prerelease ships deltas from the newest three published releases before it.
A draft or a prerelease is never the source of a delta.
Delta generation is best effort: a failed delta is skipped and the full archive still ships.

A delta is a tar.xz with the same compression and determinism rules and one top-level directory, `Delta/`:

```text
Delta/delta.json
Delta/data/0
Delta/data/1
...
```

### `delta.json`

```json
{
  "schemaVersion": 1,
  "arch": "arm64",
  "from": "1.0.1",
  "to": "1.0.2",
  "entries": [
    { "path": "bin", "type": "directory" },
    { "path": "bin/wine64", "type": "symlink", "target": "wine" },
    { "path": "lib/a.so", "type": "file", "executable": false, "size": 10, "sha256": "…",
      "op": "keep", "sourceSha256": "…" },
    { "path": "lib/b.so", "type": "file", "executable": false, "size": 20, "sha256": "…",
      "op": "patch", "sourceSha256": "…", "data": "data/0" },
    { "path": "lib/c.so", "type": "file", "executable": true, "size": 30, "sha256": "…",
      "op": "add", "data": "data/1" }
  ]
}
```

- `entries` lists the complete target tree, relative to the installed root, sorted by `path`, without the root itself.
- `path` and `target` follow the archive path rules: relative, `/`-separated, no empty, `.` or `..` components, no backslashes.
  A symlink `target` must resolve inside the root.
- `op` applies to files only:
  - `keep`: the installed file at `path` must hash to `sourceSha256`; it is reused unchanged.
  - `patch`: the installed file at `path` must hash to `sourceSha256`; the result is that file patched with `data`.
  - `add`: the content is `data` itself.
- For every file, the result must have exactly `size` bytes and hash to `sha256`.
- An installed path that `entries` does not list, other than the root `RUNTIME.json`, is removed.

### Patch data (`RTBSDF01`)

A patch is the bsdiff algorithm with uncompressed streams; the outer xz compresses it.
All integers are little-endian, signed values are two's complement.

```text
offset  size  field
0       8     magic "RTBSDF01"
8       8     u64  newSize
16      8     u64  controlCount
24      24*n  controlCount × (i64 add, i64 copy, i64 seek)
...           diff bytes   (sum of all add)
...           extra bytes  (sum of all copy)
```

Apply, starting with `newPos = 0` and `oldPos = 0`, for each control triple:

1. For `i` in `0..<add`: `new[newPos + i] = old[oldPos + i] &+ diff[next]` (byte addition modulo 256).
   Then `newPos += add`, `oldPos += add`.
2. Copy `copy` bytes from `extra` to `new[newPos...]`. Then `newPos += copy`.
3. `oldPos += seek`.

The patch is invalid when `add` or `copy` is negative, any read leaves `old`, `diff` or `extra`, any write leaves `newSize`,
the final `newPos` differs from `newSize`, or diff or extra bytes are left over.

## Client application

1. The client reads the deltas of its lane from the bundled `runtime.json`.
   The client uses a delta only when `from` equals the installed version.
2. It downloads and verifies the delta like a full archive, then extracts it with the archive path rules.
3. It clones the installed root into staging, checks every `keep` and `patch` source hash, applies the entries,
   removes unlisted paths, and checks every result hash.
4. It continues with the normal install steps: validation, signature check (arm64), `RUNTIME.json`, atomic move.
5. Any failure discards the staging copy and falls back to the full archive.

## Test vector

`scripts/tests/test_deltas.py` checks this vector, and the client should check it too. The old file is `ABCDEFGH`. The new file is `ABXDEFGH!`.

| File | Bytes (hex) |
| --- | --- |
| old | `4142434445464748` |
| new | `414258444546474821` |
| patch | see the code block |

The patch has one control triple, `(add 8, copy 1, seek 0)`. Its diff bytes are `0000150000000000` and its extra byte is `21`. The hex below is grouped for reading; the test uses the same bytes without spaces.

```text
5254425344463031 0900000000000000 0100000000000000
0800000000000000 0100000000000000 0000000000000000
0000150000000000 21
```
