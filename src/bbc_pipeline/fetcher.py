"""HTTP fetching with a retry policy that distinguishes transient from permanent failures."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib import robotparser
from urllib.parse import urlsplit

import requests

logger = logging.getLogger("bbc_pipeline")

USER_AGENT = "NakshWebDataBot/1.0 (+https://github.com/nakshatraaditya/bbc-news-etl-pipeline)"
HEADERS = {"User-Agent": f"Mozilla/5.0 (compatible; {USER_AGENT})"}
# Retrying these can succeed; any other 4xx (404, 403, 410...) will not, so it fails fast.
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
MAX_RETRY_AFTER = 60.0

_session = requests.Session()
_session.headers.update(HEADERS)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _retry_after_seconds(response: requests.Response | None) -> float | None:
    """Seconds to wait per ``Retry-After`` (delay-seconds or HTTP-date, RFC 9110
    section 10.2.3), clamped to ``[0, MAX_RETRY_AFTER]``. ``None`` if absent or
    unparseable, which means use exponential backoff."""
    if response is None:
        return None
    value = (getattr(response, "headers", None) or {}).get("Retry-After")
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:  # RFC 9110 dates are GMT
            when = when.replace(tzinfo=timezone.utc)
        seconds = (when - _now()).total_seconds()
    return min(max(seconds, 0.0), MAX_RETRY_AFTER)


def safe_get_html(url: str, timeout: int = 10, retries: int = 3, backoff: float = 2.0) -> str | None:
    """GET ``url`` and return its body, or ``None`` once retries are exhausted.

    Connection errors, timeouts, 429 and 5xx responses are retried with
    exponential backoff (or the server's ``Retry-After``, capped at 60 s).
    Other client errors such as 404 return ``None`` immediately.
    """
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = _session.get(url, timeout=timeout)
            r.raise_for_status()
            return r.text
        except requests.HTTPError as e:
            last_err = e
            status = getattr(e.response, "status_code", None)
            if status is not None and status not in RETRYABLE_STATUS:
                logger.warning("Not retrying %s: HTTP %s", url, status)
                return None
            wait = _retry_after_seconds(e.response)
        except requests.RequestException as e:
            last_err = e
            wait = None
        if attempt < retries:
            time.sleep(wait if wait is not None else backoff * (2 ** attempt))
    logger.error("All retries failed: %s -> %s", url, last_err)
    return None


def fetch_robots_txt(origin: str, timeout: int = 10) -> tuple[str, str]:
    """Fetch ``origin``/robots.txt and classify the outcome per RFC 9309.

    Returns ``(state, body)`` where state is ``"ok"`` (parse body),
    ``"allow_all"`` (4xx: no robots file, so no restrictions) or
    ``"disallow_all"`` (5xx or network error: the RFC says to assume
    complete disallow until the file can be read).
    """
    try:
        r = _session.get(f"{origin}/robots.txt", timeout=timeout)
    except requests.RequestException as e:
        logger.warning("robots.txt unreachable for %s (%s); assuming disallow", origin, e)
        return "disallow_all", ""
    status = getattr(r, "status_code", 200)
    if 200 <= status < 300:
        return "ok", r.text
    if 400 <= status < 500:
        return "allow_all", ""
    logger.warning("robots.txt for %s returned HTTP %s; assuming disallow", origin, status)
    return "disallow_all", ""


class RobotsPolicy:
    """Caches and applies each host's robots.txt (RFC 9309 semantics)."""

    def __init__(self, user_agent: str = "NakshWebDataBot", enabled: bool = True):
        self.user_agent = user_agent
        self.enabled = enabled
        self._rules: dict[str, tuple[str, robotparser.RobotFileParser | None]] = {}

    def _rules_for(self, url: str) -> tuple[str, robotparser.RobotFileParser | None]:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._rules:
            state, body = fetch_robots_txt(origin)
            parser = None
            if state == "ok":
                parser = robotparser.RobotFileParser()
                parser.parse(body.splitlines())
            self._rules[origin] = (state, parser)
        return self._rules[origin]

    def allowed(self, url: str) -> bool:
        if not self.enabled:
            return True
        state, parser = self._rules_for(url)
        if state == "allow_all":
            return True
        if state == "disallow_all" or parser is None:
            return False
        return parser.can_fetch(self.user_agent, url)
