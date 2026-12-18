# SPDX-License-Identifier: MPL-2.0

"""Fail when a release tag or release already exists. Releases are never replaced."""

import os
from typing import Annotated

import typer

from scripts.lib.console import error, make_app, run_app, success
from scripts.lib.github import GitHubError, release_absent

app = make_app(__doc__)


@app.command()
def cmd_assert_absent(
    tag: Annotated[str, typer.Option("--tag", help="Release tag, such as v1.0.2.")],
    repository: Annotated[
        str | None,
        typer.Option(
            "--repository",
            help="owner/name; the default is GITHUB_REPOSITORY.",
        ),
    ] = None,
) -> None:
    resolved_repository = repository or os.environ.get("GITHUB_REPOSITORY", "")
    if not resolved_repository:
        raise typer.BadParameter("--repository or GITHUB_REPOSITORY is required")
    try:
        absent = release_absent(resolved_repository, tag)
    except GitHubError as failure:
        error(f"cannot prove that {tag} is absent: {failure}")
        raise typer.Exit(1) from failure
    if not absent:
        error(f"tag or release {tag} already exists; corrections require a new version")
        raise typer.Exit(1)
    success(f"{tag} does not exist yet")


def main(argv: list[str] | None = None) -> int:
    return run_app(app, argv, prog_name="-m scripts release assert-absent")
