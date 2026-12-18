import httpx
import pytest

from app.integrations.job_sources.base import JobSourceFetchError
from app.integrations.job_sources.http_fetching import (
    BOT_USER_AGENT,
    PoliteFetcher,
    RobotsDisallowedError,
)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _allow_all_client():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text=f"path={request.url.path}")

    return _client(handler)


def test_fetch_returns_response_and_sends_bot_user_agent() -> None:
    seen_agents: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_agents.append(request.headers["user-agent"])
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text="ok")

    fetcher = PoliteFetcher(client=_client(handler), min_interval_seconds=0)

    response = fetcher.fetch("https://example.com/careers")

    assert response.status_code == 200
    assert seen_agents
    assert all(agent == BOT_USER_AGENT for agent in seen_agents)


def test_robots_disallow_blocks_fetch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /careers/\n")
        return httpx.Response(200, text="ok")

    fetcher = PoliteFetcher(client=_client(handler), min_interval_seconds=0)

    with pytest.raises(RobotsDisallowedError):
        fetcher.fetch("https://example.com/careers/1")
    assert fetcher.is_allowed("https://example.com/about") is True


def test_missing_robots_txt_allows_fetch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="ok")

    fetcher = PoliteFetcher(client=_client(handler), min_interval_seconds=0)

    assert fetcher.fetch("https://example.com/jobs").status_code == 200


def test_robots_network_error_blocks_fetch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    fetcher = PoliteFetcher(client=_client(handler), min_interval_seconds=0)

    with pytest.raises(RobotsDisallowedError):
        fetcher.fetch("https://example.com/careers")

    # Cached failure: no second network attempt.
    assert fetcher.is_allowed("https://example.com/careers") is False


def test_http_error_status_raises_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(503, text="down")

    fetcher = PoliteFetcher(client=_client(handler), min_interval_seconds=0)

    with pytest.raises(JobSourceFetchError):
        fetcher.fetch("https://example.com/careers")


def test_rate_limit_sleeps_between_requests_to_same_domain() -> None:
    clock = {"now": 100.0}
    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    fetcher = PoliteFetcher(
        client=_allow_all_client(),
        min_interval_seconds=2.0,
        clock=lambda: clock["now"],
        sleep=fake_sleep,
    )

    fetcher.fetch("https://example.com/a")
    fetcher.fetch("https://example.com/b")
    fetcher.fetch("https://other.example/c")

    assert sleeps == [2.0]
