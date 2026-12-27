import httpx
import pytest

from cardtracker.adapters.outbound.tcgdex import TcgdexSource
from cardtracker.domain.errors import ImageDownloadError


def test_tcgdex_retries_rate_limited_request(monkeypatch) -> None:
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json=[{"id": "base1", "name": "Base"}]),
        ]
    )
    sleeps: list[float] = []

    def handler(_: httpx.Request) -> httpx.Response:
        response = next(responses)
        response.request = httpx.Request("GET", "https://api.tcgdex.net/v2/en/sets")
        return response

    monkeypatch.setattr("cardtracker.adapters.outbound.tcgdex.time.sleep", sleeps.append)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    source = TcgdexSource(client, minimum_interval_seconds=0)

    assert source.list_sets("en")[0].id == "base1"
    assert sleeps == [0]


def test_tcgdex_list_cards_maps_metadata_and_optional_image() -> None:
    payload = {
        "cards": [
            {
                "id": "base1-4",
                "name": "Sunspire Stag",
                "localId": "4",
                "image": "https://assets.tcgdex.net/en/base1/4",
            },
            {
                "id": "base1-5",
                "name": "Placeholder",
                "localId": "5",
            },
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.tcgdex.net/v2/en/sets/base1"
        return httpx.Response(200, json=payload)

    source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(handler)),
        minimum_interval_seconds=0,
    )
    cards = list(source.list_cards("en", "base1"))

    assert [c.id for c in cards] == ["en:base1-4", "en:base1-5"]
    assert cards[0].number == "4"
    assert cards[0].image_hires_url == "https://assets.tcgdex.net/en/base1/4/high.webp"
    assert cards[1].image_hires_url is None


def test_tcgdex_download_returns_bytes_and_wraps_http_error() -> None:
    def ok_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"webp-bytes")

    ok_source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(ok_handler)),
        minimum_interval_seconds=0,
    )
    assert ok_source.download("https://assets.tcgdex.net/en/base1/4/high.webp") == b"webp-bytes"

    def fail_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    fail_source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(fail_handler)),
        max_retries=0,
        minimum_interval_seconds=0,
    )
    with pytest.raises(ImageDownloadError):
        fail_source.download("https://assets.tcgdex.net/en/base1/missing/high.webp")


def test_tcgdex_invalid_retry_after_falls_back_to_backoff(monkeypatch) -> None:
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "not-a-number"}),
            httpx.Response(200, json=[]),
        ]
    )
    sleeps: list[float] = []

    def handler(_: httpx.Request) -> httpx.Response:
        return next(responses)

    monkeypatch.setattr("cardtracker.adapters.outbound.tcgdex.time.sleep", sleeps.append)
    source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(handler)),
        minimum_interval_seconds=0,
    )
    assert source.list_sets("en") == []
    assert sleeps == [0.5]


def test_tcgdex_exhausts_retries_on_server_errors(monkeypatch) -> None:
    sleeps: list[float] = []
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    monkeypatch.setattr("cardtracker.adapters.outbound.tcgdex.time.sleep", sleeps.append)
    source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=2,
        minimum_interval_seconds=0,
    )
    with pytest.raises(httpx.HTTPStatusError):
        source.list_sets("en")
    assert calls == 3
    assert sleeps == [0.5, 1.0]


def test_tcgdex_retries_transport_error_then_raises(monkeypatch) -> None:
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    monkeypatch.setattr("cardtracker.adapters.outbound.tcgdex.time.sleep", sleeps.append)
    source = TcgdexSource(
        httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=1,
        minimum_interval_seconds=0,
    )
    with pytest.raises(httpx.ConnectError):
        source.list_sets("en")
    assert sleeps == [0.5]
