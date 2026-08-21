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
