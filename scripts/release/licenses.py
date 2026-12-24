# SPDX-License-Identifier: MPL-2.0

"""Validate the license index and assemble the license files of the runtime archive.

`LICENSES/index.json` lists every component of the runtime archive. The `generate`
command checks the index against `runtime.lock.json`, the build script, and the
realised component inventory. It then writes `Licenses/` and `NOTICE.md`.
"""

import json
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal

import typer

from scripts.lib.console import error, make_app, run_app, success, warning
from scripts.lock.model import Lock, LockError, Source
from scripts.lock.parse import load_lock

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LICENSES_DIRECTORY = "LICENSES"
INDEX_NAME = "index.json"
ARCHIVE_LICENSES_DIRECTORY = "Licenses"
ARCHIVE_NOTICE = "NOTICE.md"
SCHEMA_VERSION = 1
BUILD_SCRIPT = "scripts/build_common.py"
NIX_INVENTORY_ROLE = "Bundled Nix library"
BUILD_ONLY_NIX_PACKAGES = frozenset(("vulkan-headers",))
TARGET_COMPONENTS = {
    "rosetta-x86_64": frozenset(("Wine", "DXMT", "MoltenVK")),
    "native-arm64": frozenset(("Wine (upstream)", "DXMT", "FEX")),
}
TARGETS = tuple(TARGET_COMPONENTS)
DEFAULT_TARGET = "rosetta-x86_64"

STATUSES = frozenset(("verified", "unverified"))
BASES = frozenset(("upstream-declared",))
UNKNOWN_LICENSE = "NOASSERTION"

# Each SPDX identifier maps to the files (below LICENSES/) that hold its text.
LICENSE_TEXTS: dict[str, tuple[str, ...]] = {
    "Apache-2.0": ("runtime/Apache-2.0.txt",),
    "Bitstream-Vera": ("runtime/Bitstream-Vera.txt",),
    "BSD-2-Clause": ("runtime/BSD-2-Clause.txt",),
    "BSD-3-Clause": ("runtime/BSD-3-Clause.txt",),
    "bzip2-1.0.6": ("runtime/bzip2-1.0.6.txt",),
    "CC0-1.0": ("runtime/CC0-1.0.txt",),
    "FTL": ("runtime/FTL.txt",),
    "GCC-exception-3.1": ("runtime/GCC-exception-3.1.txt",),
    "GPL-2.0-only": ("runtime/GPL-2.0.txt",),
    "GPL-2.0-or-later": ("runtime/GPL-2.0.txt",),
    "GPL-3.0-only": ("runtime/GPL-3.0.txt",),
    "GPL-3.0-or-later": ("runtime/GPL-3.0.txt",),
    "IJG": ("runtime/IJG.txt",),
    "LGPL-2.1-only": ("runtime/LGPL-2.1.txt", "Wine-LGPL-2.1.txt", "DXMT-LGPL-2.1.txt"),
    "LGPL-2.1-or-later": (
        "runtime/LGPL-2.1.txt",
        "Wine-LGPL-2.1.txt",
        "DXMT-LGPL-2.1.txt",
    ),
    "LGPL-3.0-only": ("runtime/LGPL-3.0.txt",),
    "LGPL-3.0-or-later": ("runtime/LGPL-3.0.txt",),
    "libpng-2.0": ("runtime/libpng-2.0.txt",),
    "libtiff": ("runtime/libtiff.txt",),
    "LLVM-exception": ("runtime/LLVM-exception.txt",),
    "MIT": ("runtime/MIT.txt", "runtime/MIT-DXMT.txt", "runtime/winpthreads.txt"),
    "NCSA": ("runtime/NCSA.txt",),
    "OLDAP-2.8": ("runtime/OLDAP-2.8.txt",),
    "SGI-B-2.0": ("runtime/SGI-B-2.0.txt",),
    "Spencer-94": ("runtime/Spencer-94.txt",),
    "TU-Berlin-2.0": ("runtime/TU-Berlin-2.0.txt",),
    "Unicode-DFS-2016": ("runtime/Unicode-DFS-2016.txt",),
    "Zlib": ("runtime/Zlib.txt",),
    "ZPL-2.1": ("runtime/ZPL-2.1.txt", "runtime/MinGW-w64-runtime.txt"),
    # The identifiers below have no shared text. An upstream license file holds each one.
    "LGPL-2.0-or-later": (
        "upstream/pango-1.58.2/COPYING",
        "upstream/lame-4.0/COPYING",
        "upstream/zvbi-0.2.35/COPYING.LIB",
    ),
    "MPL-1.1": ("upstream/cairo-1.18.4/COPYING-MPL-1.1",),
    "MPL-2.0": ("runtime/MPL-2.0.txt",),
    "AFL-2.1": ("upstream/d-bus-1.16.2/AFL-2.1.txt",),
    "ISC": (
        "upstream/libass-0.17.5/COPYING",
        "upstream/mit-kerberos-1.22.2/NOTICE",
    ),
    "X11": (
        "upstream/libx11-1.8.12/COPYING",
        "upstream/libxau-1.0.12/COPYING",
        "upstream/libxdmcp-1.1.5/COPYING",
        "upstream/libxcb-1.17.0/COPYING",
    ),
    "Unicode-3.0": ("upstream/icu-78.3/LICENSE",),
    "0BSD": ("upstream/xz-utils-liblzma-5.8.4/COPYING.0BSD",),
    "WTFPL": ("upstream/zimg-3.0.6/COPYING",),
    "BSD-2-Clause-Patent": ("upstream/libvmaf-3.2.1/LICENSE",),
    "BSD-3-Clause-Clear": ("upstream/svt-av1-4.2.0/LICENSE.md",),
    "BSL-1.0": ("upstream/mesa-kosmickrisp-and-zink-26.3.0-devel/licenses-BSL-1.0",),
    "HPND-sell-variant": ("upstream/fontconfig-2.18.3/COPYING",),
    "PCRE2-exception": ("upstream/pcre2-10.48/LICENCE.md",),
    "Libtool-exception": ("upstream/gnu-libltdl-2.6.2/libltdl-COPYING.LIB",),
    "LicenseRef-Public-Domain": ("upstream/libmodplug-0.8.9.0/COPYING",),
    "LicenseRef-MIT-SIPB": ("upstream/e2fsprogs-libcom-err-1.47.4/LICENSE-MIT-SIPB",),
}
# The LGPL-3.0 text refers to the GPL-3.0 text.
COMPANION_LICENSES = {
    "LGPL-3.0-only": "GPL-3.0-only",
    "LGPL-3.0-or-later": "GPL-3.0-only",
}
SPDX_OPERATORS = frozenset(("AND", "OR", "WITH"))
SPDX_TOKEN = re.compile(r"[A-Za-z0-9.+-]+|[()]")
NIX_BUILD_PACKAGES = re.compile(r"\bNIX_PACKAGES\s*=\s*\((.*?)\)", re.DOTALL)
NIX_STORE_NAME = re.compile(
    r"^(?:[0-9a-z]{32}-)?(?P<pname>.+?)-(?P<version>\d.*?)"
    r"(?:-(?P<output>bin|dev|lib|man|doc|info|devdoc|static))?$"
)
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")


class LicenseError(ValueError):
    """The license index or the license files are incomplete or inconsistent."""


def spdx_identifiers(expression: str) -> set[str]:
    """Return the license and exception identifiers of an SPDX expression."""
    tokens = SPDX_TOKEN.findall(expression)
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", expression):
        raise LicenseError(f"invalid SPDX expression: {expression!r}")
    return {token for token in tokens if token not in SPDX_OPERATORS | {"(", ")"}}


def _known(identifier: str) -> bool:
    return identifier in LICENSE_TEXTS or identifier == UNKNOWN_LICENSE


def _safe_relative(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts and "." not in path.parts


def load_index(licenses_root: Path) -> dict[str, Any]:
    path = licenses_root / INDEX_NAME
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as problem:
        raise LicenseError(f"cannot read license index: {path}") from problem
    if not isinstance(index, dict):
        raise LicenseError("license index must be a JSON object")
    return index


def _regular(licenses_root: Path, relative: str) -> bool:
    path = licenses_root / relative
    return path.is_file() and not path.is_symlink() and path.stat().st_size > 0


def _lock_source(lock: Lock, dotted: str) -> Source | None:
    parts = dotted.split(".")
    if len(parts) == 4 and parts[0] == "lanes" and parts[2] == "sources":
        lane = lock.lanes.get(parts[1])
        return lane.sources.get(parts[3]) if lane is not None else None
    if (
        len(parts) == 5
        and parts[0] == "lanes"
        and parts[2] == "base"
        and parts[3] == "provenance"
    ):
        lane = lock.lanes.get(parts[1])
        if lane is not None and lane.base is not None:
            return lane.base.provenance.get(parts[4])
    return None


def _component_problems(
    component: object, licenses_root: Path, lock: Lock
) -> list[str]:
    if not isinstance(component, dict):
        return ["a component entry is not an object"]
    name = component.get("name")
    label = name if isinstance(name, str) and name else "<unnamed component>"
    problems: list[str] = []

    def problem(message: str) -> None:
        problems.append(f"{label}: {message}")

    for key in ("name", "version", "spdx", "source", "status"):
        if not isinstance(component.get(key), str) or not component[key].strip():
            problem(f"missing {key}")
    if not str(component.get("source", "")).startswith("https://") and not str(
        component.get("source", "")
    ).startswith("http://"):
        problem("source must be an URL")
    status = component.get("status")
    if "note" in component and not (
        isinstance(component["note"], str) and component["note"].strip()
    ):
        problem("note must be a non-empty string")
    if isinstance(status, str) and status not in STATUSES:
        problem(f"unknown status {status!r}")
    basis = component.get("basis")
    if basis is not None and basis not in BASES:
        problem(f"unknown basis {basis!r}")

    files = component.get("files")
    if not isinstance(files, list) or not files:
        problem("files must be a non-empty list")
        files = []
    for relative in files:
        if not _safe_relative(relative):
            problem(f"unsafe file path {relative!r}")
        elif not _regular(licenses_root, relative):
            problem(f"missing or empty license file {relative}")
    notice = component.get("notice")
    if notice is not None:
        if not _safe_relative(notice):
            problem(f"unsafe notice path {notice!r}")
        elif not _regular(licenses_root, notice):
            problem(f"missing or empty notice file {notice}")

    identifiers: set[str] = set()
    expression = component.get("spdx")
    if isinstance(expression, str) and expression.strip():
        try:
            identifiers = spdx_identifiers(expression)
        except LicenseError as invalid:
            problem(str(invalid))
        if expression == UNKNOWN_LICENSE:
            if status != "unverified":
                problem(f"{UNKNOWN_LICENSE} requires the status unverified")
            if notice is None:
                problem(f"{UNKNOWN_LICENSE} requires a notice that explains the gap")
            candidates = component.get("candidates", [])
            if not isinstance(candidates, list):
                problem("candidates must be a list")
                candidates = []
            identifiers = {item for item in candidates if isinstance(item, str)}
        elif "candidates" in component:
            problem("candidates are only allowed with NOASSERTION")
    for identifier in sorted(identifiers):
        if not _known(identifier):
            problem(f"unknown SPDX identifier {identifier}")
            continue
        for needed in (identifier, COMPANION_LICENSES.get(identifier)):
            if needed and not set(LICENSE_TEXTS[needed]) & set(files):
                problem(f"no license text for {needed} in files")

    nix_packages = component.get("nixPackages")
    if nix_packages is not None and (
        not isinstance(nix_packages, list)
        or not nix_packages
        or not all(isinstance(item, str) and item for item in nix_packages)
    ):
        problem("nixPackages must be a non-empty list of names")

    targets = component.get("targets")
    if targets is not None and (
        not isinstance(targets, list)
        or not targets
        or not all(isinstance(item, str) and item in TARGETS for item in targets)
        or len(targets) != len(set(targets))
    ):
        problem("targets must be a non-empty list of known target names")

    lock_key = component.get("lock")
    if isinstance(lock_key, str):
        pin = _lock_source(lock, lock_key)
        if pin is None:
            problem(f"lock entry {lock_key} does not exist")
        else:
            if pin.commit not in str(component.get("source", "")):
                problem(f"source does not name the locked commit of {lock_key}")
            if pin.version is not None and pin.version != component.get("version"):
                problem(f"version does not match {lock_key}.version")
    return problems


def direct_nix_packages(build_script: Path) -> set[str]:
    """Return the Nix packages that the build script builds and links against."""
    try:
        script = build_script.read_text(encoding="utf-8")
    except OSError as problem:
        raise LicenseError(f"cannot read build script: {build_script}") from problem
    match = NIX_BUILD_PACKAGES.search(script)
    if match is None:
        raise LicenseError("build script has no Nix package list")
    return set(re.findall(r'"([a-z0-9-]+)"', match.group(1)))


def validate_index(
    index: dict[str, Any],
    *,
    licenses_root: Path,
    lock: Lock,
    nix_packages: set[str],
    target: str = DEFAULT_TARGET,
) -> None:
    """Raise `LicenseError` with every problem found in the index."""
    if target not in TARGETS:
        raise LicenseError(f"unknown target: {target}")
    problems: list[str] = []
    if index.get("schemaVersion") != SCHEMA_VERSION:
        problems.append(f"schemaVersion must be {SCHEMA_VERSION}")
    nixpkgs_commit = (index.get("nixpkgs") or {}).get("commit")
    if nixpkgs_commit != lock.nixpkgs.commit:
        problems.append("nixpkgs commit does not match runtime.lock.json")
    components = index.get("components")
    if not isinstance(components, list) or not components:
        raise LicenseError(
            "; ".join([*problems, "components must be a non-empty list"])
        )

    seen: set[str] = set()
    covered: set[str] = set()
    referenced: set[str] = set()
    for component in components:
        problems.extend(_component_problems(component, licenses_root, lock))
        if not isinstance(component, dict):
            continue
        name = component.get("name")
        if name in seen:
            problems.append(f"duplicate component {name}")
        seen.add(str(name))
        covered.update(component.get("nixPackages") or [])
        for key in ("files", "notice"):
            value = component.get(key)
            referenced.update(value if isinstance(value, list) else [value])
    excluded = {
        item.get("name", "").lower()
        for item in index.get("excluded", [])
        if isinstance(item, dict)
    }
    for required in sorted(TARGET_COMPONENTS[target] - seen):
        problems.append(f"shipped component has no entry: {required}")
    for package in sorted(nix_packages - covered):
        if package not in BUILD_ONLY_NIX_PACKAGES:
            problems.append(f"shipped Nix package has no entry: {package}")
        elif package not in excluded:
            problems.append(
                f"build-only Nix package is not listed as excluded: {package}"
            )

    for path in sorted(licenses_root.rglob("*")):
        relative = path.relative_to(licenses_root).as_posix()
        if path.is_file() and relative != INDEX_NAME and relative not in referenced:
            problems.append(f"license file is not listed in the index: {relative}")
    for relative in index.get("textOrigins", {}):
        if relative not in referenced:
            problems.append(f"textOrigins names an unlisted file: {relative}")
    if problems:
        raise LicenseError("\n".join(problems))


def parse_inventory(text: str) -> list[dict[str, str]]:
    """Return the Nix library rows of the runtime component inventory."""
    rows = [line.split("\t") for line in text.splitlines()]
    if not rows or rows[0] != ["component", "role", "source"]:
        raise LicenseError("runtime component inventory has invalid syntax")
    libraries = []
    for row in rows[1:]:
        if len(row) == 3 and row[1] == NIX_INVENTORY_ROLE:
            match = NIX_STORE_NAME.match(row[0])
            if match is None:
                raise LicenseError(f"cannot read Nix store name: {row[0]}")
            libraries.append(
                {"store": row[0], "pname": match["pname"], "version": match["version"]}
            )
    return libraries


def target_index(index: dict[str, Any], target: str) -> dict[str, Any]:
    """Return the index that the archive of `target` ships, before Nix resolution."""
    shipped = {
        **index,
        "components": [
            component
            for component in index.get("components", [])
            if target in component.get("targets", [target])
        ],
    }
    if "textOrigins" in index:
        needed = set(needed_files(shipped))
        shipped["textOrigins"] = {
            key: value for key, value in index["textOrigins"].items() if key in needed
        }
    return shipped


def resolve_shipped(
    index: dict[str, Any],
    libraries: list[dict[str, str]],
    target: str = DEFAULT_TARGET,
) -> dict[str, Any]:
    """Return the index of the shipped components with the realised Nix versions."""
    if target not in TARGETS:
        raise LicenseError(f"unknown target: {target}")
    shipping = target_index(index, target)["components"]
    by_package = {
        package: component
        for component in shipping
        for package in component.get("nixPackages", [])
    }
    realised: dict[str, list[dict[str, str]]] = {}
    unknown = []
    for library in libraries:
        component = by_package.get(library["pname"])
        if component is None:
            unknown.append(library["store"])
        else:
            realised.setdefault(component["name"], []).append(library)
    if unknown:
        raise LicenseError(
            "shipped Nix library has no license entry: " + ", ".join(sorted(unknown))
        )
    shipped = []
    for component in shipping:
        if "nixPackages" not in component:
            shipped.append(component)
        elif component["name"] in realised:
            found = realised[component["name"]]
            shipped.append(
                {
                    **component,
                    "version": ", ".join(sorted({item["version"] for item in found})),
                    "realised": sorted({item["store"] for item in found}),
                }
            )
    return {**index, "components": shipped}


def render_notice(index: dict[str, Any], licenses_root: Path) -> str:
    components = index["components"]
    lines = [
        "# Third-party notices",
        "",
        "This runtime archive contains the components in the table below.",
        f"The `{ARCHIVE_LICENSES_DIRECTORY}/` directory holds their license texts.",
        f"The file `{ARCHIVE_LICENSES_DIRECTORY}/{INDEX_NAME}` lists the same data for tools.",
        "",
        "| Component | Version | License (SPDX) | Status | License files |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in components:
        files = ", ".join(
            f"[{Path(name).name}]({ARCHIVE_LICENSES_DIRECTORY}/{name})"
            for name in item["files"]
        )
        lines.append(
            f"| {item['name']} | {item['version']} | {item['spdx']} | {item['status']} | {files} |"
        )
    lines += [
        "",
        "Status `verified` means that the license text is the canonical text of the stated license.",
        "Basis `upstream-declared` means that the license comes from the published terms of the upstream project.",
        "This project has not compared the license file of the exact shipped version.",
        "Status `unverified` means that the license is unknown or in conflict. The notice of the component explains the gap.",
    ]
    notices = sorted({item["notice"] for item in components if "notice" in item})
    if notices:
        lines += ["", "## Notices"]
    for relative in notices:
        owners = ", ".join(i["name"] for i in components if i.get("notice") == relative)
        text = (licenses_root / relative).read_text(encoding="utf-8").rstrip()
        lines += [
            "",
            f"### {owners}",
            "",
            *(f"    {line}".rstrip() for line in text.splitlines()),
        ]
    names = {item["name"] for item in components}
    sources: list[str] = []
    if "Wine" in names:
        sources.append(
            "- Wine and DXMT: The corresponding-source archive of the same release "
            "contains the modified source and the build scripts."
        )
    if "Wine (upstream)" in names:
        sources.append(
            "- Wine, FEX, and DXMT: The source archive of the same release contains the "
            "patches of this project, `runtime.lock.json`, and `docs/arm/README.md`. "
            "It does not contain the upstream sources, the build scripts, or the further "
            "patches that the external build applies. "
            f"The `source` fields in `{ARCHIVE_LICENSES_DIRECTORY}/{INDEX_NAME}` name "
            "the upstream commits."
        )
        sources.append(
            "- All other components of the external build, such as FFmpeg, GStreamer, "
            "x264, and x265: The release does not contain their complete corresponding "
            "source. The source URLs in the index name the upstream versions, not the "
            "patches and build recipes of the external build."
        )
        sources.append(
            f"- The `{ARCHIVE_LICENSES_DIRECTORY}/external/` directory of the runtime "
            "archive keeps the license files of the external build."
        )
    if "MoltenVK" in names:
        sources.append(
            "- MoltenVK: This project does not build MoltenVK. "
            "The upstream commit in the table identifies the source."
        )
    if any("nixPackages" in item for item in components):
        sources.append(
            f"- Nix libraries: The release does not contain their source. "
            f"The nixpkgs revision `{index['nixpkgs']['commit']}` identifies the exact packages."
        )
    lines += ["", "## Source code", "", *sources]
    lines += [
        "",
        "## Written offer",
        "",
        (
            "Some components in this archive use the GNU GPL or the GNU LGPL. "
            "Anyone can ask for the complete corresponding source of these components. "
            "This offer is valid for three years after you download the archive. "
            "To ask, open a [Source code request]"
            "(https://github.com/LuMiSxh/Arknights-MacOS-Client/issues/new?template=source-request.yml). "
            "Name the release, the archive, and the component."
        ),
        "",
    ]
    return "\n".join(lines)


def needed_files(shipped: dict[str, Any]) -> list[str]:
    """Return the license and notice files that the shipped components name."""
    return sorted(
        {
            relative
            for item in shipped["components"]
            for relative in (
                *item.get("files", []),
                *([item["notice"]] if "notice" in item else []),
            )
        }
    )


def third_party_notices(repository_root: Path, inventory: Path, target: str) -> str:
    """Return one lane's notices: the notice table, then every license text it names."""
    licenses_root = repository_root / LICENSES_DIRECTORY
    shipped = generate(repository_root, None, inventory=inventory, target=target)
    sections = [render_notice(shipped, licenses_root)]
    for relative in needed_files(shipped):
        text = (licenses_root / relative).read_text(encoding="utf-8").rstrip()
        sections.append(f"===== LICENSES/{relative} =====\n\n{text}\n")
    return "\n".join(sections)


def generate(
    repository_root: Path,
    output: Path | None,
    *,
    inventory: Path | None = None,
    target: str = DEFAULT_TARGET,
) -> dict[str, Any]:
    """Validate the index. If `output` is set, write `Licenses/` and `NOTICE.md` there."""
    licenses_root = repository_root / LICENSES_DIRECTORY
    try:
        lock = load_lock(
            repository_root / "runtime.lock.json",
            repository_root=repository_root,
        )
    except LockError as problem:
        raise LicenseError("cannot read runtime.lock.json") from problem
    index = load_index(licenses_root)
    validate_index(
        index,
        licenses_root=licenses_root,
        lock=lock,
        nix_packages=direct_nix_packages(repository_root / BUILD_SCRIPT),
        target=target,
    )
    shipped = index
    if inventory is not None:
        try:
            text = inventory.read_text(encoding="utf-8")
        except OSError as problem:
            raise LicenseError(f"cannot read inventory: {inventory}") from problem
        shipped = resolve_shipped(index, parse_inventory(text), target=target)
    shipped = target_index(shipped, target)
    if output is None:
        return shipped

    destination = output / ARCHIVE_LICENSES_DIRECTORY
    if destination.exists() or (output / ARCHIVE_NOTICE).exists():
        raise LicenseError(f"output already exists below {output}")
    for relative in needed_files(shipped):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(licenses_root / relative, target)
    (destination / INDEX_NAME).write_text(
        json.dumps(shipped, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / ARCHIVE_NOTICE).write_text(
        render_notice(shipped, licenses_root), encoding="utf-8"
    )
    return shipped


app = make_app(__doc__, no_args_is_help=True)


@app.callback()
def _callback() -> None:
    """Validate the license index and assemble the license files."""


@app.command("generate")
def cmd_generate(
    check: Annotated[
        bool, typer.Option("--check", help="Validate only; write nothing.")
    ] = False,
    inventory: Annotated[
        Path | None,
        typer.Option("--inventory", help="runtime-component-inventory.tsv"),
    ] = None,
    target: Annotated[
        Literal["rosetta-x86_64", "native-arm64"],
        typer.Option("--target", help="Runtime target whose licenses to assemble."),
    ] = DEFAULT_TARGET,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Directory for Licenses/ and NOTICE.md."),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option("--strict", help="Fail on components with status unverified."),
    ] = False,
) -> None:
    """Validate and assemble the license files."""
    if not check and output is None:
        raise typer.BadParameter("generate needs --output unless --check is set")
    try:
        shipped = generate(
            REPOSITORY_ROOT,
            None if check else output,
            inventory=inventory,
            target=target,
        )
    except (LicenseError, OSError) as problem:
        for line in str(problem).splitlines():
            error(line)
        raise typer.Exit(1) from problem
    unverified = [
        c["name"] for c in shipped["components"] if c["status"] == "unverified"
    ]
    if unverified:
        warning("unverified licenses: " + ", ".join(unverified))
        if strict:
            error("--strict: unverified licenses remain")
            raise typer.Exit(1)
    success(f"{len(shipped['components'])} components checked")


def main(argv: list[str] | None = None) -> int:
    return run_app(app, argv, prog_name="-m scripts release licenses")
