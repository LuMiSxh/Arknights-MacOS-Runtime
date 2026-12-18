# SPDX-License-Identifier: MPL-2.0

"""Bounded HTTPS requests shared by repository scripts that read remote data."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

MAX_REDIRECTS = 5
USER_AGENT = "arknights-macos-runtime-scripts"


class HttpError(OSError):
    """A request that failed, left HTTPS, or returned more than the allowed bytes."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.headers = dict(headers) if headers is not None else {}


@dataclass(frozen=True, slots=True)
class Response:
    body: bytes
    content_type: str


@contextmanager
def _open_https_stream(
    url: str,
    *,
    user_agent: str = USER_AGENT,
    timeout: float = 60.0,
    headers: Mapping[str, str] | None = None,
    data: bytes | None = None,
    method: str | None = None,
    transport: httpx.BaseTransport | None = None,
    redact_url: bool = False,
) -> Iterator[httpx.Response]:
    current_url = httpx.URL(url)
    label = "<redacted>" if redact_url else str(current_url)
    if current_url.scheme != "https":
        raise HttpError(f"remote URL must use HTTPS: {label}")

    request_method = method or ("POST" if data is not None else "GET")
    request_headers = {"User-Agent": user_agent, **(headers or {})}
    request_body = data

    try:
        with httpx.Client(
            timeout=timeout, follow_redirects=False, transport=transport
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                with client.stream(
                    request_method,
                    current_url,
                    headers=request_headers,
                    content=request_body,
                ) as response:
                    if response.is_redirect and "location" in response.headers:
                        next_url = current_url.join(response.headers["location"])
                        next_label = "<redacted>" if redact_url else str(next_url)
                        if next_url.scheme != "https":
                            raise HttpError(
                                f"request redirected to a non-HTTPS URL: {next_label}"
                            )
                        if next_url.host != current_url.host:
                            request_headers = {
                                name: value
                                for name, value in request_headers.items()
                                if name.lower() != "authorization"
                            }
                        current_url = next_url
                        label = next_label
                        if response.status_code in {301, 302, 303}:
                            request_method = "GET"
                            request_body = None
                        continue
                    if response.status_code >= 400:
                        raise HttpError(
                            f"request failed with status {response.status_code}: {label}",
                            status_code=response.status_code,
                            headers=response.headers,
                        )
                    yield response
                    return
            raise HttpError(f"too many redirects: {label}")
    except HttpError:
        raise
    except httpx.HTTPError as error:
        detail = type(error).__name__ if redact_url else str(error)
        raise HttpError(f"request failed: {label}: {detail}") from error


def fetch(
    url: str,
    *,
    user_agent: str = USER_AGENT,
    timeout: float = 60.0,
    max_bytes: int | None = None,
    headers: Mapping[str, str] | None = None,
    data: bytes | None = None,
    method: str | None = None,
    transport: httpx.BaseTransport | None = None,
    redact_url: bool = False,
) -> Response:
    """Return the body of an HTTPS request, following redirects only to HTTPS URLs."""
    with _open_https_stream(
        url,
        user_agent=user_agent,
        timeout=timeout,
        headers=headers,
        data=data,
        method=method,
        transport=transport,
        redact_url=redact_url,
    ) as response:
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        chunks = bytearray()
        for chunk in response.iter_bytes():
            chunks.extend(chunk)
            if max_bytes is not None and len(chunks) > max_bytes:
                label = "<redacted>" if redact_url else str(response.url)
                raise HttpError(f"remote response exceeds {max_bytes} bytes: {label}")
        return Response(bytes(chunks), content_type)


def download_file(
    url: str,
    partial: Path,
    *,
    user_agent: str = USER_AGENT,
    max_bytes: int | None = None,
    timeout: float = 60.0,
    on_progress: Callable[[int, int | None], None] | None = None,
    transport: httpx.BaseTransport | None = None,
    redact_url: bool = False,
) -> int:
    """Stream an HTTPS download into `partial` and return the number of bytes written."""
    with _open_https_stream(
        url,
        user_agent=user_agent,
        timeout=timeout,
        # Archives are hashed as served; a transparently decoded body would not match.
        headers={"Accept-Encoding": "identity"},
        transport=transport,
        redact_url=redact_url,
    ) as response:
        content_length = response.headers.get("Content-Length", "")
        total = int(content_length) if content_length.isdigit() else None
        written = 0
        with partial.open("wb") as output:
            for chunk in response.iter_bytes():
                written += len(chunk)
                if max_bytes is not None and written > max_bytes:
                    label = "<redacted>" if redact_url else str(response.url)
                    raise HttpError(
                        f"remote response exceeds {max_bytes} bytes: {label}"
                    )
                output.write(chunk)
                if on_progress is not None:
                    on_progress(written, total)
        return written
