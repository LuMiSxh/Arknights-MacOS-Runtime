# SPDX-License-Identifier: MPL-2.0

"""Validate and prepare the runtime lock: `-m scripts lock COMMAND`."""

import subprocess
from pathlib import Path
from typing import Annotated

import typer

from scripts.lib.console import error, make_app, run_app, success
from scripts.lock.model import LOCK_NAME, LockError
from scripts.lock.parse import load_lock
from scripts.lock.sources import BUILD_ROOT, fetch_base, prepare

app = make_app(__doc__, no_args_is_help=True)


@app.command("validate")
def cmd_validate(
    target: Annotated[str | None, typer.Option("--target")] = None,
) -> None:
    """Validate the lock."""
    try:
        lane = load_lock().lane(target)
    except (LockError, OSError) as caught:
        error(str(caught))
        raise typer.Exit(1) from caught
    success(f"Validated {LOCK_NAME} for the {lane.name} target")


@app.command("llvm-mingw")
def cmd_llvm_mingw() -> None:
    """Print the llvm-mingw URL and SHA-256, empty if unpinned."""
    try:
        toolchain = load_lock().llvm_mingw
    except (LockError, OSError) as caught:
        error(str(caught))
        raise typer.Exit(1) from caught
    print(toolchain.url if toolchain else "")
    print(toolchain.sha256 if toolchain else "")


@app.command("prepare")
def cmd_prepare(
    destination_root: Annotated[Path | None, typer.Option("--destination-root")] = None,
    target: Annotated[str | None, typer.Option("--target")] = None,
    component: Annotated[
        list[str] | None,
        typer.Option(
            "--component",
            metavar="NAME",
            help="Prepare only the named source component (may repeat).",
        ),
    ] = None,
    all_sources: Annotated[
        bool,
        typer.Option(
            "--all-sources",
            help="Clone every source of the target, not only the ones the patches change.",
        ),
    ] = False,
    skip_patch: Annotated[
        list[str] | None,
        typer.Option(
            "--skip-patch",
            metavar="ID",
            help="Leave one patch out; report it in the build log (canary before a rebase).",
        ),
    ] = None,
) -> None:
    """Clone and patch the sources."""
    try:
        prepare(
            destination_root or BUILD_ROOT / "sources",
            target=target,
            all_sources=all_sources,
            skip_patches=tuple(skip_patch or ()),
            components_filter=tuple(component or ()),
        )
    except (LockError, OSError, subprocess.CalledProcessError) as caught:
        error(str(caught))
        raise typer.Exit(1) from caught


@app.command("fetch-base")
def cmd_fetch_base(
    target: Annotated[str | None, typer.Option("--target")] = None,
) -> None:
    """Download the base archive."""
    try:
        print(fetch_base(target=target))
    except (LockError, OSError, subprocess.CalledProcessError) as caught:
        error(str(caught))
        raise typer.Exit(1) from caught


def main(argv: list[str] | None = None) -> int:
    return run_app(app, argv, prog_name="-m scripts lock")
