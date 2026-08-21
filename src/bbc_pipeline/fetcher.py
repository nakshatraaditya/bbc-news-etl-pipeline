import logging
import time

import requests

logger = logging.getLogger("bbc_pipeline")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; NakshWebDataBot/1.0; +learning-project)"
}

_session = requests.Session()
_session.headers.update(HEADERS)


def safe_get_html(url: str, timeout: int = 10, retries: int = 3, backoff: float = 2.0) -> str | None:
    last_err = None
    for attempt in range(retries + 1):
        try:
            r = _session.get(url, timeout=timeout)
            r.raise_for_status()
            return r.text
        except requests.RequestException as e:
            last_err = e
            if attempt < retries:
                time.sleep(backoff * (2 ** attempt))
    logger.error("All retries failed: %s -> %s", url, last_err)
    return None
