# SPDX-License-Identifier: MPL-2.0

"""Record the unpinned host toolchain that a release build used."""

import subprocess
from collections.abc import Callable
from typing import Any

BREW_FORMULAE = (
    "bison",
    "ccache",
    "flex",
    "just",
    "llvm@15",
    "meson",
    "mingw-w64",
    "ninja",
    "pkg-config",
)
UNAVAILABLE = "unavailable"

Runner = Callable[[list[str]], str | None]


def run_command(command: list[str]) -> str | None:
    """Return the stripped output of a command, or None if it fails."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
    except OSError, subprocess.CalledProcessError:
        return None
    return result.stdout.strip()


def collect_toolchain(run: Runner = run_command) -> dict[str, Any]:
    """Collect brew, Xcode, SDK, and macOS versions. Missing values read `unavailable`."""
    brew: dict[str, str] = {}
    for formula in BREW_FORMULAE:
        # One query per formula: a missing one fails the whole command. An alias
        # such as pkg-config prints under its real name.
        listing = run(["brew", "list", "--versions", formula])
        versions = (listing or "").partition(" ")[2].strip()
        brew[formula] = versions or UNAVAILABLE
    xcode = run(["xcodebuild", "-version"])
    return {
        "brew": brew,
        "xcode": " ".join(xcode.split("\n")) if xcode else UNAVAILABLE,
        "sdkVersion": run(["xcrun", "--show-sdk-version"]) or UNAVAILABLE,
        "sdkPath": run(["xcrun", "--show-sdk-path"]) or UNAVAILABLE,
        "macOS": run(["sw_vers", "-productVersion"]) or UNAVAILABLE,
    }
