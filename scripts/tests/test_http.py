# SPDX-License-Identifier: MPL-2.0

from pathlib import Path

import httpx
import pytest

from scripts.lib.http import HttpError, download_file, fetch


def _transport(routes: dict[str, httpx.Response]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        response = routes.get(str(request.url))
        if response is None:
            return httpx.Response(404)
        return response

    return httpx.MockTransport(handler)


def test_fetch_follows_https_redirects_and_rejects_http() -> None:
    transport = _transport(
        {
            "https://example.test/start": httpx.Response(
                302, headers={"location": "https://example.test/final"}
            ),
            "https://example.test/final": httpx.Response(
                200,
                content=b"ok",
                headers={"content-type": "application/json; charset=utf-8"},
            ),
            "https://example.test/downgrade": httpx.Response(
                302, headers={"location": "http://example.test/plain"}
            ),
        }
    )

    response = fetch("https://example.test/start", transport=transport)
    assert response.body == b"ok"
    assert response.content_type == "application/json"

    with pytest.raises(HttpError, match="must use HTTPS"):
        fetch("http://example.test/plain", transport=transport)

    with pytest.raises(HttpError, match="non-HTTPS URL"):
        fetch("https://example.test/downgrade", transport=transport)


def test_fetch_enforces_max_bytes_and_redacts_urls() -> None:
    catalog_url = "https://private.example.test/catalog-endpoint"
    transport = _transport(
        {
            catalog_url: httpx.Response(500),
            "https://example.test/big": httpx.Response(200, content=b"0123456789"),
        }
    )

    with pytest.raises(HttpError) as failure:
        fetch(catalog_url, transport=transport, redact_url=True)
    assert failure.value.status_code == 500
    assert "private.example.test" not in str(failure.value)
    assert "<redacted>" in str(failure.value)

    with pytest.raises(HttpError, match="exceeds 4 bytes"):
        fetch("https://example.test/big", max_bytes=4, transport=transport)


def test_download_file_streams_bytes_and_reports_progress(tmp_path: Path) -> None:
    transport = _transport(
        {
            "https://example.test/archive.tar.xz": httpx.Response(
                200, content=b"archive-bytes", headers={"content-length": "13"}
            )
        }
    )
    progress: list[tuple[int, int | None]] = []
    destination = tmp_path / "archive.tar.xz.part"

    written = download_file(
        "https://example.test/archive.tar.xz",
        destination,
        on_progress=lambda current, total: progress.append((current, total)),
        transport=transport,
    )

    assert written == 13
    assert destination.read_bytes() == b"archive-bytes"
    assert progress[-1] == (13, 13)


def test_redirect_to_another_host_drops_authorization() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen[request.url.host] = request.headers.get("authorization")
        if request.url.host == "api.example.test":
            return httpx.Response(
                302, headers={"location": "https://assets.example.test/blob"}
            )
        return httpx.Response(200, content=b"blob")

    response = fetch(
        "https://api.example.test/start",
        headers={"Authorization": "Bearer secret"},
        transport=httpx.MockTransport(handler),
    )

    assert response.body == b"blob"
    assert seen == {"api.example.test": "Bearer secret", "assets.example.test": None}
