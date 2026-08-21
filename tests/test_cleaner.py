from bbc_pipeline.cleaner import clean_record


class TestCleanRecord:
    def test_collapses_whitespace_and_unescapes_entities(self):
        out = clean_record({"title": "  A &amp;  B \n C  "})
        assert out["title"] == "A & B C"

    def test_strips_control_characters_and_nbsp(self):
        out = clean_record({"title": "A\x00B C"})
        assert out["title"] == "A B C"

    def test_handles_missing_keys(self):
        out = clean_record({})
        for field in ("url", "title", "published_iso", "author", "description"):
            assert out[field] == ""

    def test_handles_none_values(self):
        assert clean_record({"title": None})["title"] == ""

    def test_infers_section_and_content_type_from_url(self):
        out = clean_record({"url": "https://www.bbc.com/news/videos/abc"})
        assert out["section"] == "videos"
        assert out["content_type"] == "video"

    def test_keeps_explicit_section_over_inference(self):
        out = clean_record(
            {"url": "https://www.bbc.com/news/videos/abc", "section": "articles"}
        )
        assert out["section"] == "articles"

    def test_unknown_url_shape_falls_back_to_other(self):
        out = clean_record({"url": "https://www.bbc.com/sport/x"})
        assert out["section"] == "other"
        assert out["content_type"] == "other"
