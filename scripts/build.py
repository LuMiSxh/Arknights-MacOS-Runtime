# SPDX-License-Identifier: MPL-2.0

"""Build one runtime lane and write its release outputs.

`candidate` builds the lane for testing. `release` builds the gated artifact. Both write the
same files to the output directory. The toolchain stays the caller's job: Nix for
rosetta-x86_64, and llvm-mingw through `LLVM_MINGW_ROOT` for native-arm64.
"""

import subprocess
from pathlib import Path
from typing import Annotated, Literal

import typer

from scripts.build_common import ROOT, Builder, BuildError
from scripts.lanes import arm64, x86_64
from scripts.lanes.arm64_assemble import AssemblyError, BinaryPatchError
from scripts.lanes.arm64_external import FetchError
from scripts.lib.artifact import ArtifactError
from scripts.lib.console import error, make_app, run_app, success
from scripts.lock.model import LockError
from scripts.lock.sources import BUILD_ROOT
from scripts.release.licenses import LicenseError
from scripts.release.provenance import ProvenanceInputError
from scripts.release.verify import (
    ReleaseValidationError,
    normalize_version,
)

LANES = {lane.TARGET.name: lane for lane in (x86_64, arm64)}
FAILURES = (
    ArtifactError,
    AssemblyError,
    BinaryPatchError,
    BuildError,
    FetchError,
    LicenseError,
    LockError,
    ProvenanceInputError,
    ReleaseValidationError,
    OSError,
    subprocess.CalledProcessError,
)

app = make_app(__doc__)


@app.command()
def cmd_build(
    mode: Annotated[Literal["candidate", "release"], typer.Argument()],
    target: Annotated[
        Literal["native-arm64", "rosetta-x86_64"], typer.Option("--target")
    ],
    version: Annotated[
        str,
        typer.Option("--version", help="Plain SemVer version, such as 0.9.0."),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            help="Output directory; the default is .build/out/<target>.",
        ),
    ] = None,
) -> None:
    resolved_output = (output or BUILD_ROOT / "out" / target).resolve()
    builder = Builder()
    try:
        normalized = normalize_version(version)
        if normalized != version:
            raise ReleaseValidationError(
                f"version must be bare SemVer without a leading v, such as 0.9.0: "
                f"{version!r}"
            )
        source_commit = builder.capture(
            "git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD"
        ).strip()
        LANES[target].build_runtime(
            builder,
            release=mode == "release",
            version=normalized,
            output=resolved_output,
            source_commit=source_commit,
        )
    except FAILURES as failure:
        error(str(failure))
        raise typer.Exit(1) from failure
    success(f"wrote {resolved_output}")


def main(arguments: list[str] | None = None) -> int:
    return run_app(app, arguments, prog_name="-m scripts build")
