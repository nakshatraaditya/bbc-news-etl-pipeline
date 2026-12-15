import sqlite3

import pytest

from bbc_pipeline import pipeline
from bbc_pipeline.db import recent_runs

BASE = "https://www.bbc.com/"
HOME = """
<html><body>
<a href="/news/articles/one">one</a>
<a href="/news/articles/two">two</a>
<a href="/news/live/blocked">blocked</a>
<a href="/news/articles/missing">missing</a>
</body></html>
"""


def article_html(title):
    return f"""
    <html><head><meta name="description" content="About {title}"></head>
    <body><h1>{title}</h1><time datetime="2026-12-01T10:00:00Z">1 Dec</time>
    <p>{title} first paragraph with enough words to count as content.</p></body></html>
    """


PAGES = {
    BASE: HOME,
    BASE + "news/articles/one": article_html("One"),
    BASE + "news/articles/two": article_html("Two"),
}


class FakeRobots:
    def __init__(self, enabled=True):
        self.enabled = enabled

    def allowed(self, url):
        return not self.enabled or "/news/live/" not in url


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "safe_get_html", lambda url: PAGES.get(url))
    monkeypatch.setattr(pipeline, "RobotsPolicy", FakeRobots)
    monkeypatch.setattr(pipeline.time, "sleep", lambda _: None)
    return str(tmp_path / "db.sqlite"), str(tmp_path / "logs" / "run.log")


def test_run_skips_disallowed_links_and_records_history(paths):
    db, log = paths
    summary = pipeline.main(base_url=BASE, db_file=db, log_file=log, sleep_seconds=0)

    assert summary["scanned"] == 4
    assert summary["skipped_robots"] == 1
    assert summary["attempted"] == 3
    assert summary["ok"] == 2 and summary["failed"] == 1
    assert summary["status"] == "succeeded"

    (run,) = recent_runs(db)
    assert run["status"] == "succeeded"
    assert run["skipped_robots"] == 1 and run["upserted"] == summary["upserted"]
    with sqlite3.connect(db) as conn:
        urls = {r[0] for r in conn.execute("SELECT url FROM articles")}
    assert BASE + "news/live/blocked" not in urls


def test_ignore_robots_attempts_everything(paths):
    db, log = paths
    summary = pipeline.main(base_url=BASE, db_file=db, log_file=log, sleep_seconds=0,
                            respect_robots=False)
    assert summary["skipped_robots"] == 0
    assert summary["attempted"] == 4


def test_second_run_only_fetches_new_links(paths):
    db, log = paths
    pipeline.main(base_url=BASE, db_file=db, log_file=log, sleep_seconds=0)
    second = pipeline.main(base_url=BASE, db_file=db, log_file=log, sleep_seconds=0)
    assert second["attempted"] == 1  # only the link that failed last time
    assert len(recent_runs(db)) == 2


def test_failed_run_is_recorded(paths, monkeypatch):
    db, log = paths
    monkeypatch.setattr(pipeline, "safe_get_html", lambda url: None)
    with pytest.raises(RuntimeError, match="Could not fetch homepage"):
        pipeline.main(base_url=BASE, db_file=db, log_file=log, sleep_seconds=0)
    (run,) = recent_runs(db)
    assert run["status"] == "failed"
    assert "Could not fetch homepage" in run["error"]
