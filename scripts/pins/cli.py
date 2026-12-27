# SPDX-License-Identifier: MPL-2.0

"""Commands of the pins package: `-m scripts pins update|check|export`.

`update` resolves the newest upstream state, rewrites `runtime.lock.toml`, and
rewrites each mention of a pin. `check` verifies offline that every mention agrees
with the lock. `export` regenerates `wine-build-new/lock.json` from the lock.
"""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import tomlkit
import typer
from tomlkit import TOMLDocument

from scripts.lib.console import (
    error,
    info,
    make_app,
    make_table,
    run_app,
    stdout,
    success,
    warning,
)
from scripts.lib.github import Fetch, GitHubError
from scripts.lib.github import fetch as github_fetch
from scripts.lock.model import LOCK_NAME, Lock, LockError
from scripts.lock.parse import load_lock, parse_lock
from scripts.lock.patches import export_wine_build_new
from scripts.pins import ROOT, SHORT_LENGTH, PinError, read_lock
from scripts.pins.mentions import (
    ALLOWLIST,
    pins_from_lock,
    plan_rewrites,
    run_check,
)
from scripts.pins.resolve import (
    ALL_COMPONENTS,
    COMPONENTS,
    RESOLVERS,
    Runner,
    apply_state,
    guard_patches,
    resolve_wine_arm64,
    run_process,
)

# --- Update and check -------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    component: str
    old: str
    new: str
    status: str
    reason: str = ""


@dataclass(frozen=True)
class UpdateResult:
    outcomes: list[Outcome]
    written: list[str]


def _describe(component: str, pins: dict[str, str]) -> str:
    return {
        "wine": f"{pins['wine.version']} ({pins['wine.short']})",
        "dxmt": pins["dxmt.version"],
        "base": f"{pins['base.tag']} ({pins['base.sha256'][:SHORT_LENGTH]})",
        "nixpkgs": pins["nixpkgs.short"],
        "wine-arm64": f"{pins['wine-arm64.release']} ({pins['wine-arm64.sha256'][:SHORT_LENGTH]})",
    }[component]


def _typed_lock(document: TOMLDocument, root: Path) -> Lock:
    """Validate an edited lock document. Patch files are not read."""
    try:
        return parse_lock(document.unwrap(), repository_root=root, verify_files=False)
    except LockError as failure:
        raise PinError(f"the updated {LOCK_NAME} is invalid: {failure}") from failure


def run_update(
    root: Path,
    only: tuple[str, ...],
    *,
    dry_run: bool,
    fetch: Fetch,
    fetch_catalog: Callable[[str], bytes] | None = None,
    fetch_archive: Callable[[str, Path], None] | None = None,
    release_id: str | None = None,
    run: Runner = run_process,
    allowlist: dict[str, tuple[str, ...]] = ALLOWLIST,
) -> UpdateResult:
    """Resolve, guard, and rewrite. Raise PinError before any write on a failure."""
    old_lock = read_lock(root)
    old_pins = pins_from_lock(old_lock)
    lock_path = root / LOCK_NAME
    lock_text = lock_path.read_text(encoding="utf-8")
    document = tomlkit.parse(lock_text)
    new_lock = old_lock
    outcomes: list[Outcome] = []
    for component in ALL_COMPONENTS:
        if component not in only:
            continue
        if component == "wine-arm64":
            state = resolve_wine_arm64(
                fetch_catalog, release_id=release_id, fetch_archive=fetch_archive
            )
        else:
            state = RESOLVERS[component](fetch)
        trial_document = tomlkit.parse(lock_text)
        apply_state(trial_document, component, state)
        trial = _typed_lock(trial_document, root)
        before = _describe(component, old_pins)
        after = _describe(component, pins_from_lock(trial))
        if before == after and trial == old_lock:
            outcomes.append(Outcome(component, before, after, "current"))
            continue
        if component in ("wine", "dxmt"):
            reason = guard_patches(root, old_lock, component, state.commit, run)
            if reason is not None:
                outcomes.append(Outcome(component, before, before, "kept", reason))
                continue
        apply_state(document, component, state)
        new_lock = _typed_lock(document, root)
        outcomes.append(Outcome(component, before, after, "updated"))

    new_pins = pins_from_lock(new_lock)
    changes, _ = plan_rewrites(root, old_pins, new_pins, allowlist)
    new_text = tomlkit.dumps(document)
    if new_text != lock_text:
        changes[lock_path] = new_text
    if not dry_run:
        for path, text in changes.items():
            path.write_text(text, encoding="utf-8")
    written = sorted(path.relative_to(root).as_posix() for path in changes)
    return UpdateResult(outcomes, written)


def _render_outcomes(outcomes: list[Outcome]) -> None:
    table = make_table(
        ("component", "left"),
        ("old", "left"),
        ("new", "left"),
        ("status", "left"),
        ("reason", "left"),
    )
    status_styles = {"updated": "ok", "current": "muted", "kept": "warn"}
    for outcome in outcomes:
        style = status_styles.get(outcome.status, "")
        status_cell = (
            f"[{style}]{outcome.status}[/{style}]" if style else outcome.status
        )
        table.add_row(
            outcome.component,
            outcome.old,
            outcome.new,
            status_cell,
            outcome.reason,
        )
    stdout.print(table)


FOLLOW_UPS = (
    "Review the patch registry gates in docs/patch-registry.md for the new commits.",
    "Review the DXMT and Wine license statements if the upstream license can change.",
    "Dispatch the release workflow, as docs/releasing.md describes.",
    "Pin the new release in the client repository with `just runtime update TAG`.",
)


def _post_checks(root: Path) -> bool:
    commands = (
        [sys.executable, "-m", "scripts", "lock", "validate"],
        [sys.executable, "-m", "scripts", "release", "licenses", "generate", "--check"],
    )
    clean = True
    for command in commands:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            clean = False
            error(f"{' '.join(command[1:])} failed:\n{result.stdout}{result.stderr}")
    return clean


EXPORT_PATH = ROOT / "wine-build-new" / "lock.json"


def run_export(*, check: bool) -> int:
    """Write `wine-build-new/lock.json`, or with `check` fail when it is stale."""
    try:
        text = export_wine_build_new(load_lock())
    except (LockError, OSError) as failure:
        error(str(failure))
        return 1
    if not check:
        EXPORT_PATH.write_text(text, encoding="utf-8")
        success("Wrote wine-build-new/lock.json")
    elif EXPORT_PATH.read_text(encoding="utf-8") != text:
        error("wine-build-new/lock.json is stale; run `just pins export`")
        return 1
    else:
        success("wine-build-new/lock.json matches runtime.lock.toml")
    return 0


def _build_app(fetch: Fetch = github_fetch) -> typer.Typer:
    app = make_app(__doc__.split("\n\n")[0], no_args_is_help=True)

    @app.command("update")
    def cmd_update(
        dry_run: Annotated[
            bool, typer.Option("--dry-run", help="Write nothing.")
        ] = False,
        only: Annotated[
            str,
            typer.Option(
                "--only",
                help=f"Comma-separated components of {', '.join(ALL_COMPONENTS)}.",
            ),
        ] = ",".join(COMPONENTS),
        release: Annotated[
            str | None,
            typer.Option(
                "--release",
                metavar="ID",
                help="ARM64 catalog release id to pin instead of the newest one.",
            ),
        ] = None,
    ) -> None:
        """Resolve the newest pins and rewrite mentions."""
        selected = tuple(name.strip() for name in only.split(",") if name.strip())
        unknown = sorted(set(selected) - set(ALL_COMPONENTS))
        if unknown or not selected:
            raise typer.BadParameter(
                f"--only takes {', '.join(ALL_COMPONENTS)}; got {unknown or 'nothing'}"
            )
        if release and "wine-arm64" not in selected:
            raise typer.BadParameter("--release needs --only wine-arm64")
        try:
            result = run_update(
                ROOT,
                selected,
                dry_run=dry_run,
                fetch=fetch,
                release_id=release,
            )
        except (PinError, GitHubError) as failure:
            error(str(failure))
            error("Nothing was written.")
            raise typer.Exit(1) from failure

        _render_outcomes(result.outcomes)
        for outcome in result.outcomes:
            if outcome.status == "kept":
                warning(f"{outcome.component} kept at {outcome.old}: {outcome.reason}")
        if "base" in selected and any(
            o.component == "base" and o.status == "updated" for o in result.outcomes
        ):
            warning(
                "baseProvenance (MoltenVK, Wine Gecko) is unchanged. The release does not expose it."
            )
        verb = "Would write" if dry_run else "Wrote"
        info(
            f"{verb} {len(result.written)} file(s): {', '.join(result.written) or 'none'}"
        )
        if dry_run or not result.written:
            return
        if not _post_checks(ROOT):
            raise typer.Exit(1)
        success("Lock validation and the license check pass.")
        for step in FOLLOW_UPS:
            info(f"Next: {step}")

    @app.command("check")
    def cmd_check() -> None:
        """Verify that all mentions agree with the lock."""
        try:
            problems = run_check(ROOT)
        except (PinError, GitHubError) as failure:
            error(str(failure))
            raise typer.Exit(1) from failure
        for problem in problems:
            error(problem)
        if problems:
            raise typer.Exit(1)
        success("All pin mentions agree with runtime.lock.toml.")

    @app.command("export")
    def cmd_export(
        check: Annotated[
            bool,
            typer.Option(
                "--check",
                help="Fail when the committed export differs from the lock.",
            ),
        ] = False,
    ) -> None:
        """Write wine-build-new/lock.json."""
        code = run_export(check=check)
        if code != 0:
            raise typer.Exit(code)

    return app


app = _build_app()


def main(argv: list[str] | None = None, fetch: Fetch = github_fetch) -> int:
    cli_app = app if fetch is github_fetch else _build_app(fetch)
    return run_app(cli_app, argv, prog_name="-m scripts pins")
