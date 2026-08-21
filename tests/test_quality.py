from bbc_pipeline.quality import filter_valid_records, is_valid_iso_datetime, validate_record


def record(**overrides) -> dict:
    base = {
        "url": "https://www.bbc.com/news/articles/abc",
        "title": "A title",
        "published_iso": "2026-02-25T04:32:30+00:00",
        "content_type": "article",
    }
    base.update(overrides)
    return base


class TestIsoValidation:
    def test_accepts_offset_and_zulu(self):
        assert is_valid_iso_datetime("2026-02-25T04:32:30+00:00")
        assert is_valid_iso_datetime("2026-02-25T04:32:30Z")

    def test_rejects_empty_and_garbage(self):
        assert not is_valid_iso_datetime("")
        assert not is_valid_iso_datetime("2 hours ago")


class TestValidateRecord:
    def test_accepts_good_record(self):
        assert validate_record(record()) == (True, [])

    def test_flags_missing_fields(self):
        ok, errors = validate_record(record(url="", title="", published_iso=""))
        assert not ok
        assert "Missing url" in errors
        assert "Missing title" in errors
        assert "Missing published_iso" in errors

    def test_missing_published_reported_once(self):
        _, errors = validate_record(record(published_iso=""))
        assert errors == ["Missing published_iso"]

    def test_flags_foreign_url(self):
        ok, errors = validate_record(record(url="https://evil.example.com/news/articles/x"))
        assert not ok
        assert "Invalid BBC news URL" in errors

    def test_flags_bad_content_type(self):
        ok, errors = validate_record(record(content_type="podcast"))
        assert not ok
        assert any("podcast" in e for e in errors)

    def test_url_prefix_follows_configured_base(self):
        ok, _ = validate_record(
            record(url="https://www.bbc.co.uk/news/articles/abc"),
            base_url="https://www.bbc.co.uk/",
        )
        assert ok


class TestFilterValidRecords:
    def test_splits_valid_and_invalid(self):
        valid, invalid = filter_valid_records(
            [record(), record(url="https://www.bbc.com/news/articles/xyz", title="")]
        )
        assert len(valid) == 1
        assert len(invalid) == 1
        assert invalid[0]["_errors"] == ["Missing title"]

    def test_rejects_duplicate_urls_within_batch(self):
        valid, invalid = filter_valid_records([record(), record()])
        assert len(valid) == 1
        assert "Duplicate URL in batch" in invalid[0]["_errors"]

    def test_does_not_mutate_input(self):
        rows = [record(title="")]
        filter_valid_records(rows)
        assert "_errors" not in rows[0]
