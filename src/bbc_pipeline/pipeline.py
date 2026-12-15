from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .cleaner import clean_record
from .db import get_existing_urls, init_db, newest_articles, record_run, upsert_articles
from .fetcher import RobotsPolicy, safe_get_html
from .logger import get_logger
from .parser import extract_article_fields, parse_published_to_iso
from .quality import filter_valid_records
from .scraper import extract_bbc_links


def main(
    limit: int = 60,
    sleep_seconds: float = 1.0,
    db_file: str = "data/bbc_articles.db",
    base_url: str = "https://www.bbc.com/",
    log_file: str = "logs/pipeline.log",
    respect_robots: bool = True,
) -> dict:
    """Run one scrape. Every run, successful or not, is recorded in ``pipeline_runs``."""
    logger = get_logger(log_file)
    run_ts_utc = datetime.now(timezone.utc).isoformat()

    Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    init_db(db_file)
    record_run(db_file, {"run_ts_utc": run_ts_utc, "status": "running"})
    try:
        summary = _run(limit, sleep_seconds, db_file, base_url, log_file, respect_robots,
                       run_ts_utc, logger)
    except Exception as e:
        record_run(db_file, {
            "run_ts_utc": run_ts_utc,
            "finished_ts_utc": datetime.now(timezone.utc).isoformat(),
            "status": "failed",
            "error": f"{type(e).__name__}: {e}"[:500],
        })
        raise
    summary["finished_ts_utc"] = datetime.now(timezone.utc).isoformat()
    summary["status"] = "succeeded"
    record_run(db_file, summary)
    return summary


def _run(limit, sleep_seconds, db_file, base_url, log_file, respect_robots, run_ts_utc,
         logger) -> dict:
    robots = RobotsPolicy(enabled=respect_robots)
    if not robots.allowed(base_url):
        raise RuntimeError(f"robots.txt disallows {base_url} (or could not be read; see log)")

    logger.info("Fetching homepage: %s", base_url)
    home_html = safe_get_html(base_url)
    if not home_html:
        raise RuntimeError(f"Could not fetch homepage: {base_url}")

    links = extract_bbc_links(home_html, base_url, limit=limit)
    existing = get_existing_urls(db_file, links)
    candidates = [u for u in links if u not in existing]
    new_links = [u for u in candidates if robots.allowed(u)]
    skipped_robots = len(candidates) - len(new_links)
    logger.info(
        "Links found: %d | already stored: %d | disallowed by robots.txt: %d | to enrich: %d",
        len(links), len(existing), skipped_robots, len(new_links),
    )

    ok_count = 0
    fail_count = 0
    parsed_rows: list[dict] = []

    for i, url in enumerate(new_links, start=1):
        logger.info("(%d/%d) %s", i, len(new_links), url)

        html = safe_get_html(url)
        if not html:
            fail_count += 1
            logger.error("Failed to fetch: %s", url)
            time.sleep(sleep_seconds)
            continue

        try:
            rec = extract_article_fields(html, url)
            rec["run_ts_utc"] = run_ts_utc
            rec["published_iso"] = parse_published_to_iso(rec.get("published_raw", ""))
            rec = clean_record(rec)
        except Exception:
            fail_count += 1
            logger.exception("Parse/clean failed for %s", url)
        else:
            parsed_rows.append(rec)
            ok_count += 1
            logger.info("OK: %s", (rec.get("title") or "")[:85])

        time.sleep(sleep_seconds)

    valid_rows: list[dict] = []
    invalid_rows: list[dict] = []

    if parsed_rows:
        valid_rows, invalid_rows = filter_valid_records(parsed_rows, base_url)
        logger.info("Valid: %d | invalid: %d", len(valid_rows), len(invalid_rows))

        if invalid_rows:
            invalid_path = Path(log_file).parent / "invalid_records.jsonl"
            with invalid_path.open("a", encoding="utf-8") as f:
                for row in invalid_rows:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            logger.warning("Wrote %d invalid records to %s", len(invalid_rows), invalid_path)

    upserted = upsert_articles(db_file, valid_rows)

    logger.info(
        "SUMMARY run=%s scanned=%d attempted=%d ok=%d failed=%d upserted=%d db=%s",
        run_ts_utc, len(links), len(new_links), ok_count, fail_count, upserted, db_file,
    )
    for published_iso, title, url in newest_articles(db_file, 10):
        logger.info("- %s | %s", published_iso, title)

    return {
        "run_ts_utc": run_ts_utc,
        "scanned": len(links),
        "attempted": len(new_links),
        "skipped_robots": skipped_robots,
        "ok": ok_count,
        "failed": fail_count,
        "valid": len(valid_rows),
        "invalid": len(invalid_rows),
        "upserted": upserted,
    }
