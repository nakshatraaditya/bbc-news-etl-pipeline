from bs4 import BeautifulSoup

from bbc_pipeline.parser import (
    detect_content_type,
    extract_article_fields,
    extract_author,
    parse_published_to_iso,
)

HTML = """
<html>
  <body>
    <h1>Test Title</h1>
    <time datetime="2026-02-25T04:32:30Z"></time>
    <meta name="description" content="A short summary.">
    <p>Short.</p>
    <p>This is a long paragraph that should be picked as the first paragraph because it is definitely longer than sixty characters.</p>
  </body>
</html>
"""


class TestExtraction:
    def test_extracts_core_fields(self):
        out = extract_article_fields(HTML, "https://www.bbc.com/news/articles/abc")
        assert out["title"] == "Test Title"
        assert out["published_raw"] == "2026-02-25T04:32:30Z"
        assert "long paragraph" in out["first_paragraph"].lower()
        assert out["description"] == "A short summary."

    def test_skips_short_paragraphs(self):
        out = extract_article_fields(HTML, "https://www.bbc.com/news/articles/abc")
        assert not out["first_paragraph"].startswith("Short.")

    def test_missing_elements_yield_empty_strings(self):
        out = extract_article_fields("<html><body></body></html>", "https://www.bbc.com/news/articles/x")
        assert out["title"] == ""
        assert out["published_raw"] == ""
        assert out["first_paragraph"] == ""

    def test_author_from_meta_byline(self):
        soup = BeautifulSoup('<meta name="byl" content="By Jane Doe">', "lxml")
        assert extract_author(soup) == "Jane Doe"

    def test_author_absent(self):
        assert extract_author(BeautifulSoup("<html></html>", "lxml")) == ""


class TestContentType:
    def test_video(self):
        assert detect_content_type("https://www.bbc.com/news/videos/x") == ("videos", "video")

    def test_live(self):
        assert detect_content_type("https://www.bbc.com/news/live/x") == ("live", "live")

    def test_article(self):
        assert detect_content_type("https://www.bbc.com/news/articles/x") == ("articles", "article")


class TestPublishedParsing:
    def test_parses_zulu(self):
        assert parse_published_to_iso("2026-02-25T04:32:30Z") == "2026-02-25T04:32:30+00:00"

    def test_parses_offset_and_normalises_to_utc(self):
        assert parse_published_to_iso("2026-02-25T06:32:30+02:00") == "2026-02-25T04:32:30+00:00"

    def test_naive_treated_as_utc(self):
        assert parse_published_to_iso("2026-02-25T04:32:30") == "2026-02-25T04:32:30+00:00"

    def test_empty_returns_empty(self):
        assert parse_published_to_iso("") == ""

    def test_unparseable_returns_empty_not_a_fabricated_time(self):
        assert parse_published_to_iso("2 hours ago") == ""
        assert parse_published_to_iso("garbage") == ""
