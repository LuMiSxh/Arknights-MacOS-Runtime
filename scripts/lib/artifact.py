# SPDX-License-Identifier: MPL-2.0

"""Checksums, archives, and verified downloads that every runtime lane shares."""

import contextlib
import hashlib
import lzma
import os
import re
import shutil
import stat
import subprocess
import tarfile
from collections.abc import Callable, Collection, Iterator, Sequence
from pathlib import Path, PurePosixPath

from .console import make_download_progress
from .http import download_file

CHUNK_SIZE = 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 60
ARCHIVE_PRESET = 9 | lzma.PRESET_EXTREME
DIRECTORY_MODE = 0o755
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
CHECKSUMS_NAME = "SHA256SUMS"
EXCLUDED_NAMES = frozenset((".git", "__pycache__"))


class ArtifactError(RuntimeError):
    """A download, archive, or checksum does not match its declared size or SHA-256."""


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file, read in blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksums(directory: Path, *, exclude: Collection[str] = ()) -> Path:
    """Write `SHA256SUMS` for every file in `directory` except the excluded names.

    Each line is `<hex>  <name>`, sorted by name, so `shasum -a 256 -c` accepts it.
    """
    names = sorted(
        path.name
        for path in directory.iterdir()
        if path.is_file() and path.name != CHECKSUMS_NAME and path.name not in exclude
    )
    path = directory / CHECKSUMS_NAME
    path.write_text(
        "".join(f"{sha256(directory / name)}  {name}\n" for name in names),
        encoding="utf-8",
    )
    return path


def read_checksums(path: Path) -> dict[str, str]:
    """Return the name to SHA-256 map of a `SHA256SUMS` file."""
    sums: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, separator, name = line.partition("  ")
        if not separator or SHA256_PATTERN.fullmatch(digest) is None or not name:
            raise ArtifactError(f"{path.name} has invalid syntax: {line!r}")
        sums[name] = digest
    return sums


def verify_listed(artifact: Path, checksums: Path) -> str:
    """Return the SHA-256 of `artifact` after `SHA256SUMS` lists the same digest."""
    expected = read_checksums(checksums).get(artifact.name)
    if expected is None:
        raise ArtifactError(f"{checksums.name} does not list {artifact.name}")
    actual = sha256(artifact)
    if actual != expected:
        raise ArtifactError(
            f"{artifact.name} SHA-256 does not match {checksums.name}: "
            f"{actual} != {expected}"
        )
    return actual


def _walk(source: Path, name: str) -> Iterator[tuple[str, Path]]:
    if EXCLUDED_NAMES.intersection(PurePosixPath(name).parts):
        return
    yield name, source
    if stat.S_ISDIR(os.lstat(source).st_mode):
        for child in sorted(source.iterdir()):
            yield from _walk(child, f"{name}/{child.name}")


def _members(entries: Sequence[tuple[Path, str]]) -> dict[str, Path | None]:
    """Return every member by archive name. Parents that no entry names map to None."""
    members: dict[str, Path | None] = {}
    for source, arcname in entries:
        for name, path in _walk(source, arcname):
            if name in members:
                raise ArtifactError(f"duplicate archive member: {name}")
            members[name] = path
    for name in list(members):
        for parent in PurePosixPath(name).parents:
            if str(parent) != ".":
                members.setdefault(str(parent), None)
    return members


def _info(
    name: str, source: Path | None, hard_links: set[tuple[int, int]]
) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.mtime = 0
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    if source is None:
        info.type = tarfile.DIRTYPE
        info.mode = DIRECTORY_MODE
        return info
    status = os.lstat(source)
    if stat.S_ISLNK(status.st_mode):
        info.type = tarfile.SYMTYPE
        info.linkname = str(source.readlink())
        info.mode = 0o777
    elif stat.S_ISDIR(status.st_mode):
        info.type = tarfile.DIRTYPE
        info.mode = DIRECTORY_MODE
    elif stat.S_ISREG(status.st_mode):
        if status.st_nlink > 1:
            key = (status.st_dev, status.st_ino)
            if key in hard_links:
                raise ArtifactError(f"hard links are not allowed: {source}")
            hard_links.add(key)
        info.type = tarfile.REGTYPE
        info.size = status.st_size
        info.mode = 0o755 if status.st_mode & 0o111 else 0o644
    else:
        raise ArtifactError(f"unsupported file type: {source}")
    return info


def _write_tar_entries(tar: tarfile.TarFile, members: dict[str, Path | None]) -> None:
    hard_links: set[tuple[int, int]] = set()
    for name in sorted(members):
        source = members[name]
        info = _info(name, source, hard_links)
        if source is not None and info.isreg():
            with source.open("rb") as content:
                tar.addfile(info, content)
        else:
            tar.addfile(info)


def _xz_preset_flag() -> str:
    level = ARCHIVE_PRESET & ~lzma.PRESET_EXTREME
    extreme = "e" if ARCHIVE_PRESET & lzma.PRESET_EXTREME else ""
    return f"-{level}{extreme}"


def write_archive(
    directory: Path, tar_name: str, entries: Sequence[tuple[Path, str]]
) -> Path:
    """Write `directory/tar_name` from (source, archive name) pairs and return its path.

    Each source is added with everything below it. The output is deterministic: members
    are sorted by name, with mtime 0, uid and gid 0, and empty owner names. Modes are 0755
    for directories and executable files, and 0644 for other files. Hard links, devices,
    and FIFOs are rejected. The xz stream has a CRC64 check.
    """
    members = _members(entries)
    path = directory / tar_name
    xz = shutil.which("xz")
    if xz is None:
        with tarfile.open(path, "w:xz", preset=ARCHIVE_PRESET) as tar:
            _write_tar_entries(tar, members)
        return path
    with path.open("wb") as destination:
        compressor = subprocess.Popen(
            [
                xz,
                "-T0",
                _xz_preset_flag(),
                "--check=crc64",
                "--memlimit-compress=70%",
                "-c",
            ],
            stdin=subprocess.PIPE,
            stdout=destination,
            stderr=subprocess.PIPE,
        )
        assert compressor.stdin is not None
        try:
            with tarfile.open(fileobj=compressor.stdin, mode="w|") as tar:
                _write_tar_entries(tar, members)
            compressor.stdin.close()
            stderr = (
                compressor.stderr.read().decode("utf-8", errors="replace")
                if compressor.stderr
                else ""
            )
            if compressor.wait() != 0:
                raise ArtifactError(
                    f"xz compression failed for {tar_name}: {stderr.strip()}"
                )
        except BaseException:
            path.unlink(missing_ok=True)
            compressor.kill()
            # Closing flushes buffered bytes into a pipe that may have no reader.
            with contextlib.suppress(BrokenPipeError):
                compressor.stdin.close()
            compressor.wait()
            raise
    return path


def fetch_verified(
    url: str,
    expected_sha256: str,
    destination: Path,
    *,
    label: str,
    size: int | None = None,
    fetch: Callable[[str], bytes] | None = None,
) -> Path:
    """Return `destination` holding the bytes that `url` serves.

    A file that already matches the digest is reused. Otherwise the download goes to a
    `.part` file. It replaces `destination` only after its size and digest match. `fetch`
    replaces the network read in tests.
    """
    if destination.is_file() and sha256(destination) == expected_sha256:
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    if fetch is not None:
        partial.write_bytes(fetch(url))
    else:
        _download(url, partial, label)
    if size is not None and partial.stat().st_size != size:
        raise ArtifactError("archive size does not match the expected size")
    actual = sha256(partial)
    if actual != expected_sha256:
        raise ArtifactError(f"archive SHA-256 does not match: {actual}")
    partial.replace(destination)
    return destination


def download_unverified(url: str, destination: Path, *, label: str) -> Path:
    """Stream `url` into `destination` for a caller that verifies the bytes itself."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    _download(url, destination, label)
    return destination


def _download(url: str, partial: Path, label: str) -> None:
    with make_download_progress() as progress:
        task_id = progress.add_task(label, total=None)

        def on_progress(written: int, total: int | None) -> None:
            progress.update(task_id, completed=written, total=total)

        download_file(
            url,
            partial,
            timeout=float(DOWNLOAD_TIMEOUT_SECONDS),
            on_progress=on_progress,
            redact_url=True,
        )
