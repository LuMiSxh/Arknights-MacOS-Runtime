# SPDX-License-Identifier: MPL-2.0

"""Build the pinned Mesa KosmicKrisp Vulkan driver for native ARM64.

The build uses two stages so the shipped `libvulkan_kosmickrisp.dylib` links only
macOS system libraries and frameworks:

1. Host stage (cacheable): build and install `mesa_clc` and `vtn_bindgen2` against
   Homebrew LLVM, SPIRV-LLVM-Translator, and SPIRV-Tools. These host tools run only
   at build time and are never shipped.
2. Target stage: build `libvulkan_kosmickrisp.dylib` with `-Dmesa-clc=system`,
   `-Dllvm=disabled`, `-Dspirv-tools=disabled`, `-Dzstd=disabled`, and
   `-Dxmlconfig=disabled` at the lock deployment target.
"""

import json
import os
import shutil
from pathlib import Path

from scripts.build_common import (
    ROOT,
    Builder,
    BuildError,
    adhoc_sign,
    compiler_launcher,
)
from scripts.lanes.arm64_dxmt import (
    _brew_prefix,
    deployment_target,
    parse_version,
    reject_macho_above,
)
from scripts.lock.model import Lane, Lock
from scripts.lock.patches import lane_patches

MESA_SOURCE_DIRECTORY = "mesa-source"
MESA_CLC_BUILD_DIRECTORY = "mesa-clc-build"
MESA_CLC_INSTALL_DIRECTORY = "mesa-clc-install"
MESA_KK_BUILD_DIRECTORY = "mesa-kk-build"
MESA_KK_INSTALL_DIRECTORY = "mesa-kk-install"
MESA_CLC_STAMP_NAME = ".mesa-clc-stamp"

KOSMICKRISP_DYLIB = Path("lib") / "libvulkan_kosmickrisp.dylib"
KOSMICKRISP_ICD = (
    Path("share") / "vulkan" / "icd.d" / "kosmickrisp_mesa_icd.aarch64.json"
)
KOSMICKRISP_ICD_LIBRARY_PATH = "../../../lib/libvulkan_kosmickrisp.dylib"
KOSMICKRISP_INSTALL_NAME = "@rpath/libvulkan_kosmickrisp.dylib"

STAGE1_MESON_OPTIONS = (
    "-Dbuildtype=release",
    "-Dplatforms=macos",
    "-Dvulkan-drivers=",
    "-Dgallium-drivers=",
    "-Dglx=disabled",
    "-Degl=disabled",
    "-Dgles1=disabled",
    "-Dgles2=disabled",
    "-Dopengl=false",
    "-Dllvm=enabled",
    "-Dmesa-clc=enabled",
    "-Dinstall-mesa-clc=true",
    "-Dzstd=disabled",
    "-Dxmlconfig=disabled",
)

STAGE2_MESON_OPTIONS = (
    "-Dbuildtype=release",
    "-Dplatforms=macos",
    "-Dvulkan-drivers=kosmickrisp",
    "-Dgallium-drivers=",
    "-Dglx=disabled",
    "-Degl=disabled",
    "-Dgles1=disabled",
    "-Dgles2=disabled",
    "-Dopengl=false",
    "-Dllvm=disabled",
    "-Dspirv-tools=disabled",
    "-Dzstd=disabled",
    "-Dxmlconfig=disabled",
    "-Dmesa-clc=system",
)

STAGE1_BREW_FORMULAS = ("llvm", "spirv-llvm-translator", "spirv-tools")
SYSTEM_LINK_PREFIXES = ("/System/Library/", "/usr/lib/")


def _mesa_uv_prefix() -> tuple[str, ...]:
    return ("uv", "run", "--locked", "--no-dev", "--group", "mesa")


def _mesa_python(builder: Builder) -> str:
    python = builder.capture(
        *_mesa_uv_prefix(),
        "python",
        "-c",
        "import sys; print(sys.executable)",
        cwd=ROOT,
    ).strip()
    if not python:
        raise BuildError("cannot resolve the pinned Mesa Python interpreter")
    return python


def _write_native_file(
    path: Path,
    *,
    python: str,
    deployment: str | None,
    launcher: tuple[str, ...],
    compilers: tuple[str, str] | None = None,
) -> Path:
    """Write a Meson native file pinning Python, compilers, and macOS floor.

    `compilers` is a (C, C++) pair written even without a launcher; when it is None, the
    bare `clang`/`clang++` names resolve through PATH and are written only behind a launcher.
    """

    binaries: list[str] = [f"python = '{python}'"]
    c_compiler, cpp_compiler = compilers or ("clang", "clang++")
    if launcher or compilers:
        for key, compiler in (
            ("c", c_compiler),
            ("cpp", cpp_compiler),
            ("objc", c_compiler),
            ("objcpp", cpp_compiler),
        ):
            parts = ", ".join(f"'{part}'" for part in (*launcher, compiler))
            binaries.append(f"{key} = [{parts}]")
    lines = ["[binaries]", *binaries]
    if deployment is not None:
        flags = f"['-mmacosx-version-min={deployment}']"
        lines += [
            "",
            "[built-in options]",
            f"c_args = {flags}",
            f"cpp_args = {flags}",
            f"objc_args = {flags}",
            f"objcpp_args = {flags}",
            f"c_link_args = {flags}",
            f"cpp_link_args = {flags}",
            f"objc_link_args = {flags}",
            f"objcpp_link_args = {flags}",
        ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _prepare_mesa_source(
    builder: Builder,
    lock: Lock,
    lane: Lane,
    root: Path,
) -> Path:
    """Clone or reset Mesa at the pinned commit and apply the lane's Mesa patches."""

    mesa = lane.sources["mesa"]
    source = root / MESA_SOURCE_DIRECTORY
    if source.is_dir():
        head = builder.capture(
            "git", "-C", source, "rev-parse", "HEAD", allow_failure=True
        ).strip()
        if head != mesa.commit:
            builder.run(
                "git",
                "-C",
                source,
                "fetch",
                "--filter=blob:none",
                mesa.repository,
                mesa.commit,
            )
            builder.run(
                "git", "-C", source, "checkout", "--detach", "--force", mesa.commit
            )
        else:
            builder.run("git", "-C", source, "reset", "--hard", mesa.commit)
        builder.run("git", "-C", source, "clean", "-fdx")
    else:
        source.parent.mkdir(parents=True, exist_ok=True)
        builder.run(
            "git",
            "clone",
            "--filter=blob:none",
            "--no-checkout",
            mesa.repository,
            source,
        )
        builder.run("git", "checkout", "--detach", mesa.commit, cwd=source)

    mesa_patches = sorted(
        (patch for patch in lane_patches(lock, lane.name) if patch.component == "mesa"),
        key=lambda patch: patch.number,
    )
    for patch in mesa_patches:
        patch_path = ROOT / patch.files[lane.name].path
        builder.run("git", "apply", "--check", patch_path, cwd=source)
        builder.run("git", "apply", patch_path, cwd=source)
    return source


def _has_mesa_clc_tools(directory: Path) -> bool:
    return (directory / "bin" / "mesa_clc").is_file() and (
        directory / "bin" / "vtn_bindgen2"
    ).is_file()


def _build_or_reuse_mesa_clc(
    builder: Builder,
    source: Path,
    root: Path,
    *,
    commit: str,
    python: str,
    launcher: tuple[str, ...],
) -> Path:
    """Return a directory containing `bin/mesa_clc` and `bin/vtn_bindgen2`."""

    override = builder.environment.get("MESA_CLC_DIR", "").strip()
    if override:
        override_path = Path(override).resolve()
        if not _has_mesa_clc_tools(override_path):
            raise BuildError(
                f"MESA_CLC_DIR is missing bin/mesa_clc or bin/vtn_bindgen2: {override_path}"
            )
        return override_path

    install = root / MESA_CLC_INSTALL_DIRECTORY
    stamp = install / MESA_CLC_STAMP_NAME
    if (
        _has_mesa_clc_tools(install)
        and stamp.is_file()
        and stamp.read_text(encoding="utf-8").strip() == commit
    ):
        return install

    prefixes = {
        formula: Path(_brew_prefix(builder, formula))
        for formula in STAGE1_BREW_FORMULAS
    }
    llvm_bin = prefixes["llvm"] / "bin"
    pkg_config_dirs = [
        str(prefix / "lib" / "pkgconfig")
        for prefix in prefixes.values()
        if (prefix / "lib" / "pkgconfig").is_dir()
    ]
    cmake_prefixes = [str(prefix) for prefix in prefixes.values()]

    environment = dict(builder.environment)
    environment["PATH"] = f"{llvm_bin}:{environment.get('PATH', '')}"
    existing_pkg = environment.get("PKG_CONFIG_PATH", "")
    environment["PKG_CONFIG_PATH"] = ":".join(
        [*pkg_config_dirs, *([existing_pkg] if existing_pkg else [])]
    )
    existing_cmake = environment.get("CMAKE_PREFIX_PATH", "")
    environment["CMAKE_PREFIX_PATH"] = ":".join(
        [*cmake_prefixes, *([existing_cmake] if existing_cmake else [])]
    )
    # Use Homebrew LLVM's libc++ / tools for the host mesa_clc build, not host CC overrides.
    environment.pop("CC", None)
    environment.pop("CXX", None)
    environment.pop("MACOSX_DEPLOYMENT_TARGET", None)

    native_file = _write_native_file(
        root / "mesa-clc-native.ini",
        python=python,
        deployment=None,
        launcher=launcher,
    )
    build = root / MESA_CLC_BUILD_DIRECTORY
    if build.exists():
        shutil.rmtree(build)
    if install.exists():
        shutil.rmtree(install)

    builder.run(
        *_mesa_uv_prefix(),
        "meson",
        "setup",
        build,
        source,
        "--prefix",
        install,
        "--native-file",
        native_file,
        *STAGE1_MESON_OPTIONS,
        cwd=ROOT,
        environment=environment,
    )
    builder.run("ninja", "-C", build, "install", environment=environment)
    if not _has_mesa_clc_tools(install):
        raise BuildError(
            "mesa_clc host build did not install bin/mesa_clc and bin/vtn_bindgen2"
        )
    stamp.write_text(f"{commit}\n", encoding="utf-8")
    return install


def verify_kosmickrisp_install(
    builder: Builder, install: Path, deployment: str
) -> None:
    """Verify the built KosmicKrisp driver is portable and meets the macOS floor."""

    dylib = install / KOSMICKRISP_DYLIB
    icd = install / KOSMICKRISP_ICD
    if not dylib.is_file():
        raise BuildError(f"KosmicKrisp install is missing {KOSMICKRISP_DYLIB}")
    if not icd.is_file():
        raise BuildError(f"KosmicKrisp install is missing {KOSMICKRISP_ICD}")

    for line in builder.capture("otool", "-L", dylib).splitlines()[1:]:
        reference = line.strip().split(" (", 1)[0]
        if reference.startswith("/") and not reference.startswith(SYSTEM_LINK_PREFIXES):
            raise BuildError(
                f"{KOSMICKRISP_DYLIB} has non-system dependency: {reference}"
            )
    reject_macho_above(install, parse_version(deployment))


def rewrite_kosmickrisp_icd(icd_path: Path) -> None:
    """Rewrite the ICD JSON to use the relocatable runtime library path."""

    document = json.loads(icd_path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("ICD"), dict):
        raise BuildError(f"unexpected KosmicKrisp ICD JSON: {icd_path}")
    document["ICD"]["library_path"] = KOSMICKRISP_ICD_LIBRARY_PATH
    icd_path.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def build_kosmickrisp_arm64(
    builder: Builder,
    lock: Lock,
    lane: Lane,
    root: Path,
) -> Path:
    """Build the patched portable KosmicKrisp driver under `root` and return its install tree."""

    builder.require("git", "ninja", "uv", "otool", "install_name_tool", "codesign")
    deployment = deployment_target(lane, builder.environment)
    python = _mesa_python(builder)
    launcher = compiler_launcher(builder.environment)
    source = _prepare_mesa_source(builder, lock, lane, root)
    clc_install = _build_or_reuse_mesa_clc(
        builder,
        source,
        root,
        commit=lane.sources["mesa"].commit,
        python=python,
        launcher=launcher,
    )

    native_file = _write_native_file(
        root / "mesa-kk-native.ini",
        python=python,
        deployment=deployment,
        launcher=launcher,
        # Earlier lane steps put llvm-mingw first on PATH, and its clang has no macOS SDK.
        compilers=("/usr/bin/clang", "/usr/bin/clang++"),
    )
    build = root / MESA_KK_BUILD_DIRECTORY
    install = root / MESA_KK_INSTALL_DIRECTORY
    if build.exists():
        shutil.rmtree(build)
    if install.exists():
        shutil.rmtree(install)

    environment = dict(builder.environment)
    environment["PATH"] = f"{clc_install / 'bin'}:{environment.get('PATH', '')}"
    environment["MACOSX_DEPLOYMENT_TARGET"] = deployment
    # Keep Homebrew library search paths out of Stage 2 so the shipped driver
    # links only Apple system libraries and frameworks.
    for variable in ("CC", "CXX", "PKG_CONFIG_PATH", "CMAKE_PREFIX_PATH"):
        environment.pop(variable, None)
    environment["PKG_CONFIG_LIBDIR"] = os.devnull

    builder.run(
        *_mesa_uv_prefix(),
        "meson",
        "setup",
        build,
        source,
        "--prefix",
        install,
        "--native-file",
        native_file,
        *STAGE2_MESON_OPTIONS,
        cwd=ROOT,
        environment=environment,
    )
    builder.run("ninja", "-C", build, "install", environment=environment)

    dylib = install / KOSMICKRISP_DYLIB
    builder.run("install_name_tool", "-id", KOSMICKRISP_INSTALL_NAME, dylib)
    adhoc_sign(builder, dylib)
    rewrite_kosmickrisp_icd(install / KOSMICKRISP_ICD)
    verify_kosmickrisp_install(builder, install, deployment)
    return install
