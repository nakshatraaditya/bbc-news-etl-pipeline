import pytest

from bbc_pipeline.db import get_existing_urls, init_db, newest_articles, upsert_articles


def article(url: str, **overrides) -> dict:
    base = {
        "url": url,
        "title": f"Title for {url}",
        "published_raw": "2026-02-25T04:32:30Z",
        "published_iso": "2026-02-25T04:32:30+00:00",
        "first_paragraph": "Body text.",
        "run_ts_utc": "2026-02-25T05:00:00+00:00",
        "author": "Jane Doe",
        "section": "articles",
        "description": "Summary.",
        "content_type": "article",
    }
    base.update(overrides)
    return base


@pytest.fixture
def db(tmp_path) -> str:
    path = str(tmp_path / "test.db")
    init_db(path)
    return path


class TestSchema:
    def test_init_is_idempotent(self, tmp_path):
        path = str(tmp_path / "x.db")
        init_db(path)
        init_db(path)
        assert get_existing_urls(path, ["https://a"]) == set()


class TestUpsert:
    def test_inserts_rows(self, db):
        assert upsert_articles(db, [article("https://a"), article("https://b")]) == 2

    def test_empty_input_is_a_noop(self, db):
        assert upsert_articles(db, []) == 0

    def test_rerun_does_not_duplicate(self, db):
        rows = [article("https://a")]
        upsert_articles(db, rows)
        upsert_articles(db, rows)
        assert len(newest_articles(db, 10)) == 1

    def test_upsert_updates_existing_title(self, db):
        upsert_articles(db, [article("https://a", title="Old")])
        upsert_articles(db, [article("https://a", title="New")])
        assert newest_articles(db, 10)[0][1] == "New"


class TestExistingUrls:
    def test_finds_stored_urls(self, db):
        upsert_articles(db, [article("https://a")])
        assert get_existing_urls(db, ["https://a", "https://b"]) == {"https://a"}

    def test_empty_list_short_circuits(self, db):
        assert get_existing_urls(db, []) == set()

    def test_chunks_beyond_sqlite_variable_limit(self, db):
        urls = [f"https://a/{i}" for i in range(2500)]
        upsert_articles(db, [article(u) for u in urls])
        assert get_existing_urls(db, urls) == set(urls)


class TestNewest:
    def test_orders_by_published_desc(self, db):
        upsert_articles(db, [
            article("https://old", published_iso="2026-01-01T00:00:00+00:00"),
            article("https://new", published_iso="2026-03-01T00:00:00+00:00"),
        ])
        assert [r[2] for r in newest_articles(db, 10)] == ["https://new", "https://old"]

    def test_excludes_rows_without_published_iso(self, db):
        upsert_articles(db, [article("https://a", published_iso="")])
        assert newest_articles(db, 10) == []

    def test_respects_limit(self, db):
        upsert_articles(db, [
            article(f"https://a/{i}", published_iso=f"2026-01-{i + 1:02d}T00:00:00+00:00")
            for i in range(5)
        ])
        assert len(newest_articles(db, 2)) == 2
