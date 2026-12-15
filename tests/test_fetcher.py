import pytest
import requests

from bbc_pipeline import fetcher


class DummyResponse:
    def __init__(self, text="<html></html>", error=None):
        self.text = text
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error


class TestSafeGetHtml:
    def test_returns_body_on_success(self, monkeypatch):
        monkeypatch.setattr(fetcher._session, "get", lambda *a, **k: DummyResponse("<h1>hi</h1>"))
        assert fetcher.safe_get_html("https://example.com") == "<h1>hi</h1>"

    def test_retries_then_succeeds(self, monkeypatch):
        calls = {"n": 0}

        def flaky(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] < 3:
                raise requests.ConnectionError("boom")
            return DummyResponse("ok")

        monkeypatch.setattr(fetcher._session, "get", flaky)
        monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
        assert fetcher.safe_get_html("https://example.com") == "ok"
        assert calls["n"] == 3

    def test_returns_none_after_exhausting_retries(self, monkeypatch):
        def always_fails(*args, **kwargs):
            raise requests.Timeout("nope")

        monkeypatch.setattr(fetcher._session, "get", always_fails)
        monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
        assert fetcher.safe_get_html("https://example.com", retries=2) is None

    def test_http_error_is_retried(self, monkeypatch):
        monkeypatch.setattr(
            fetcher._session,
            "get",
            lambda *a, **k: DummyResponse(error=requests.HTTPError("503")),
        )
        monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
        assert fetcher.safe_get_html("https://example.com", retries=1) is None


class StatusResponse:
    """Minimal stand-in for requests.Response with a status code and headers."""

    def __init__(self, status_code=200, text="", headers=None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


class TestRetryPolicy:
    def test_404_is_not_retried(self, monkeypatch):
        calls = {"n": 0}

        def not_found(*a, **k):
            calls["n"] += 1
            return StatusResponse(404)

        sleeps = []
        monkeypatch.setattr(fetcher._session, "get", not_found)
        monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
        assert fetcher.safe_get_html("https://example.com/gone", retries=3) is None
        assert calls["n"] == 1
        assert sleeps == []

    def test_429_honours_retry_after(self, monkeypatch):
        responses = iter([StatusResponse(429, headers={"Retry-After": "7"}), StatusResponse(200, "ok")])
        sleeps = []
        monkeypatch.setattr(fetcher._session, "get", lambda *a, **k: next(responses))
        monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
        assert fetcher.safe_get_html("https://example.com") == "ok"
        assert sleeps == [7.0]

    def test_retry_after_is_capped(self, monkeypatch):
        responses = iter([StatusResponse(503, headers={"Retry-After": "86400"}), StatusResponse(200, "ok")])
        sleeps = []
        monkeypatch.setattr(fetcher._session, "get", lambda *a, **k: next(responses))
        monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
        assert fetcher.safe_get_html("https://example.com") == "ok"
        assert sleeps == [fetcher.MAX_RETRY_AFTER]

    @pytest.mark.parametrize(("header", "expected"), [
        ("Wed, 21 Oct 2015 07:28:20 GMT", 20.0),    # HTTP-date 20 s ahead
        ("Wed, 21 Oct 2015 09:00:00 GMT", 60.0),    # far ahead: capped
        ("Wed, 21 Oct 2015 07:00:00 GMT", 0.0),     # already passed: retry now
        ("soon, please", 2.0),                      # unparseable: exponential backoff
    ])
    def test_http_date_retry_after(self, monkeypatch, header, expected):
        from datetime import datetime, timezone

        now = datetime(2015, 10, 21, 7, 28, 0, tzinfo=timezone.utc)
        monkeypatch.setattr(fetcher, "_now", lambda: now)
        responses = iter([StatusResponse(503, headers={"Retry-After": header}), StatusResponse(200, "ok")])
        sleeps = []
        monkeypatch.setattr(fetcher._session, "get", lambda *a, **k: next(responses))
        monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
        assert fetcher.safe_get_html("https://example.com", backoff=2.0) == "ok"
        assert sleeps == [expected]


ROBOTS = """
User-agent: *
Disallow: /private/

User-agent: NakshWebDataBot
Disallow: /news/live/
"""


class TestRobotsPolicy:
    def _serve(self, monkeypatch, response):
        calls = []

        def get(url, *a, **k):
            calls.append(url)
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(fetcher._session, "get", get)
        return calls

    def test_applies_agent_specific_rules_and_caches_per_origin(self, monkeypatch):
        calls = self._serve(monkeypatch, StatusResponse(200, ROBOTS))
        policy = fetcher.RobotsPolicy()
        assert policy.allowed("https://www.bbc.com/news/articles/abc")
        assert not policy.allowed("https://www.bbc.com/news/live/xyz")
        assert policy.allowed("https://www.bbc.com/private/x")  # agent group overrides *
        assert calls == ["https://www.bbc.com/robots.txt"]

    def test_missing_robots_allows_everything(self, monkeypatch):
        self._serve(monkeypatch, StatusResponse(404))
        assert fetcher.RobotsPolicy().allowed("https://example.com/anything")

    def test_server_error_disallows_everything(self, monkeypatch):
        self._serve(monkeypatch, StatusResponse(503))
        assert not fetcher.RobotsPolicy().allowed("https://example.com/anything")

    def test_unreachable_disallows_everything(self, monkeypatch):
        self._serve(monkeypatch, requests.ConnectionError("down"))
        assert not fetcher.RobotsPolicy().allowed("https://example.com/anything")

    def test_disabled_policy_never_fetches(self, monkeypatch):
        calls = self._serve(monkeypatch, StatusResponse(503))
        assert fetcher.RobotsPolicy(enabled=False).allowed("https://example.com/x")
        assert calls == []
