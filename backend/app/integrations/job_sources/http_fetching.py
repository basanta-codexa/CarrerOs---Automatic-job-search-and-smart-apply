import time
from collections.abc import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.integrations.job_sources.base import JobSourceFetchError

BOT_USER_AGENT = "CareerOSBot/0.1 (job board discovery)"


class RobotsDisallowedError(JobSourceFetchError):
    """Raised when robots.txt disallows fetching a URL."""


class PoliteFetcher:
    """Fetches public pages politely: robots.txt aware, rate limited."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client or httpx.Client(
            timeout=15.0, headers={"User-Agent": BOT_USER_AGENT}
        )
        self._min_interval = min_interval_seconds
        self._clock = clock
        self._sleep = sleep
        self._robots_cache: dict[str, RobotFileParser | None] = {}
        self._last_fetch_at: dict[str, float] = {}

    def fetch(self, url: str) -> httpx.Response:
        if not self.is_allowed(url):
            raise RobotsDisallowedError(f"robots.txt disallows fetching {url}")
        self._respect_rate_limit(url)
        try:
            response = self._client.get(
                url,
                headers={"User-Agent": BOT_USER_AGENT},
                follow_redirects=True,
            )
        except httpx.HTTPError as exc:
            raise JobSourceFetchError(f"failed to fetch {url}: {exc}") from exc
        if response.status_code >= 400:
            raise JobSourceFetchError(
                f"fetching {url} returned HTTP {response.status_code}"
            )
        return response

    def is_allowed(self, url: str) -> bool:
        parser = self._robots_for(url)
        if parser is None:
            return False
        return parser.can_fetch(BOT_USER_AGENT, url)

    def _robots_for(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin in self._robots_cache:
            return self._robots_cache[origin]

        parser: RobotFileParser | None = RobotFileParser()
        parser.set_url(f"{origin}/robots.txt")
        try:
            response = self._client.get(
                parser.url, headers={"User-Agent": BOT_USER_AGENT}
            )
        except httpx.HTTPError:
            self._robots_cache[origin] = None
            return None
        if response.status_code == 404:
            parser.allow_all = True
        elif response.status_code >= 400:
            self._robots_cache[origin] = None
            return None
        else:
            parser.parse(response.text.splitlines())
        self._robots_cache[origin] = parser
        return parser

    def _respect_rate_limit(self, url: str) -> None:
        domain = urlsplit(url).netloc.lower()
        now = self._clock()
        last = self._last_fetch_at.get(domain)
        if last is not None:
            wait = self._min_interval - (now - last)
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
        self._last_fetch_at[domain] = now
