from bbc_pipeline.scraper import extract_bbc_links, is_valid_bbc_news_path

BASE = "https://www.bbc.com/"


def page(*hrefs: str) -> str:
    links = "".join(f'<a href="{h}">x</a>' for h in hrefs)
    return f"<html><body>{links}</body></html>"


class TestPathMatching:
    def test_accepts_known_sections(self):
        assert is_valid_bbc_news_path("/news/articles/abc")
        assert is_valid_bbc_news_path("/news/videos/abc")
        assert is_valid_bbc_news_path("/news/live/abc")

    def test_rejects_other_paths(self):
        assert not is_valid_bbc_news_path("/sport/football")
        assert not is_valid_bbc_news_path("/news")
        assert not is_valid_bbc_news_path("/weather")


class TestLinkExtraction:
    def test_resolves_relative_urls(self):
        assert extract_bbc_links(page("/news/articles/abc"), BASE) == [
            "https://www.bbc.com/news/articles/abc"
        ]

    def test_deduplicates_and_strips_query_and_fragment(self):
        html = page(
            "/news/articles/abc",
            "/news/articles/abc?at_medium=RSS",
            "/news/articles/abc#comments",
        )
        assert extract_bbc_links(html, BASE) == ["https://www.bbc.com/news/articles/abc"]

    def test_excludes_other_hosts(self):
        html = page("https://evil.example.com/news/articles/abc", "/news/articles/ok")
        assert extract_bbc_links(html, BASE) == ["https://www.bbc.com/news/articles/ok"]

    def test_excludes_non_http_schemes(self):
        assert extract_bbc_links(page("javascript:void(0)", "mailto:a@b.c"), BASE) == []

    def test_respects_limit(self):
        html = page(*[f"/news/articles/{i}" for i in range(20)])
        assert len(extract_bbc_links(html, BASE, limit=5)) == 5

    def test_empty_page(self):
        assert extract_bbc_links("<html></html>", BASE) == []
