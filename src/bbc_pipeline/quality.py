from datetime import datetime
from urllib.parse import urlparse

VALID_CONTENT_TYPES = {"article", "video", "live"}
DEFAULT_BASE_URL = "https://www.bbc.com/"


def is_valid_iso_datetime(value: str) -> bool:
    if not value:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _expected_prefix(base_url: str) -> str:
    parsed = urlparse(base_url)
    return f"{parsed.scheme}://{parsed.netloc}/news/"


def validate_record(record: dict, base_url: str = DEFAULT_BASE_URL) -> tuple[bool, list[str]]:
    errors = []

    if not record.get("url"):
        errors.append("Missing url")

    if not record.get("title"):
        errors.append("Missing title")

    published_iso = record.get("published_iso")
    if not published_iso:
        errors.append("Missing published_iso")
    elif not is_valid_iso_datetime(published_iso):
        errors.append("Invalid published_iso datetime")

    url = record.get("url", "")
    if url and not url.startswith(_expected_prefix(base_url)):
        errors.append("Invalid BBC news URL")

    content_type = record.get("content_type")
    if content_type and content_type not in VALID_CONTENT_TYPES:
        errors.append(f"Invalid content_type: {content_type}")

    return (len(errors) == 0, errors)


def filter_valid_records(
    records: list[dict], base_url: str = DEFAULT_BASE_URL
) -> tuple[list[dict], list[dict]]:
    valid = []
    invalid = []
    seen_urls = set()

    for record in records:
        ok, errors = validate_record(record, base_url)

        if record.get("url") in seen_urls:
            errors.append("Duplicate URL in batch")
            ok = False

        if ok:
            valid.append(record)
            seen_urls.add(record["url"])
        else:
            invalid.append({**record, "_errors": errors})

    return valid, invalid
