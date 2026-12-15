from __future__ import annotations

import argparse
import json
import sys

from .db import recent_runs
from .logger import get_logger
from .pipeline import main


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="bbc_pipeline", description="BBC News pipeline (fetch -> parse -> store)"
    )
    p.add_argument("--base-url", default="https://www.bbc.com/", help="Homepage URL to scan")
    p.add_argument("--limit", type=int, default=60, help="Max links to scan from homepage")
    p.add_argument("--sleep", type=float, default=1.0, help="Seconds between article fetches")
    p.add_argument("--db", default="data/bbc_articles.db", help="SQLite DB file path")
    p.add_argument("--log", default="logs/pipeline.log", help="Log file path")
    p.add_argument(
        "--ignore-robots", action="store_true",
        help="Do not check robots.txt (only for sites you have permission to crawl)",
    )
    p.add_argument(
        "--runs", type=int, metavar="N",
        help="Print the last N recorded runs from the database and exit",
    )
    return p.parse_args()


def main_entry() -> None:
    args = parse_args()
    if args.runs is not None:
        for run in recent_runs(args.db, args.runs):
            print(json.dumps(run))
        return
    try:
        main(
            limit=args.limit,
            sleep_seconds=args.sleep,
            db_file=args.db,
            base_url=args.base_url,
            log_file=args.log,
            respect_robots=not args.ignore_robots,
        )
    except Exception:  # noqa: BLE001 - top-level handler: log and exit non-zero
        get_logger(args.log).exception("Pipeline run failed")
        sys.exit(1)


if __name__ == "__main__":
    main_entry()
