# BBC News Data Pipeline

A Python data pipeline that scrapes, cleans, validates, and stores BBC News
articles in a SQLite database for downstream analytics.

Built as part of my MSc Data Science portfolio to demonstrate data engineering,
scraping, data quality, and pipeline design.

---

## Features

- Scrapes the BBC News homepage for article, live-blog, and video links
- Parses title, published date, first paragraph, author, description, section,
  and content type
- Cleans and standardises text (HTML entities, control characters, whitespace)
- Validates every record and quarantines failures instead of storing them
- Stores results in SQLite with an upsert, so re-runs never duplicate rows
- Logs the full run to file and console
- Checks `robots.txt` before every fetch and skips disallowed URLs
- Retries only transient failures (timeouts, 429, 5xx), honouring `Retry-After`;
  permanent errors such as 404 fail fast
- Records every run (success or failure, with counts) in a `pipeline_runs` table

---

## Project structure

```
bbc-news-pipeline/
├── data/
│   └── bbc_articles.db          # SQLite database (generated)
├── logs/
│   ├── pipeline.log             # execution log (generated)
│   └── invalid_records.jsonl    # records that failed validation (generated)
├── scripts/
│   └── run_pipeline.py          # thin wrapper around the CLI
├── src/bbc_pipeline/
│   ├── __main__.py              # CLI entry point
│   ├── pipeline.py              # orchestration
│   ├── scraper.py               # homepage link extraction
│   ├── fetcher.py               # HTTP with retries
│   ├── parser.py                # article field extraction
│   ├── cleaner.py               # text cleaning and standardisation
│   ├── quality.py               # record validation
│   ├── db.py                    # SQLite schema and upserts
│   └── logger.py                # logging setup
├── tests/
├── pyproject.toml
└── README.md
```

---

## Installation

```bash
git clone https://github.com/nakshatraaditya/bbc-news-etl-pipeline.git
cd bbc-news-pipeline
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

---

## Usage

Run with the defaults (60 links into `data/bbc_articles.db`):

```bash
bbc-pipeline
```

The module form is equivalent:

```bash
python -m bbc_pipeline
```

### Options

| Flag | Default | Description |
|---|---|---|
| `--base-url` | `https://www.bbc.com/` | Homepage to scan |
| `--limit` | `60` | Max links to take from the homepage |
| `--sleep` | `1.0` | Seconds between article fetches |
| `--db` | `data/bbc_articles.db` | SQLite database path |
| `--log` | `logs/pipeline.log` | Log file path |
| `--ignore-robots` | off | Skip the `robots.txt` check (only for sites you are allowed to crawl) |
| `--runs N` | | Print the last N recorded runs as JSON lines and exit |

A short run against a scratch database:

```bash
bbc-pipeline --limit 10 --sleep 0.5 --db data/dev.db
```

The pipeline exits non-zero if the homepage cannot be fetched or `robots.txt`
disallows it. Either way the attempt is recorded:

```bash
bbc-pipeline --runs 5
```

---

## Crawling behaviour

- **robots.txt.** Each host's `robots.txt` is fetched once per run and applied
  with the `NakshWebDataBot` agent token, following RFC 9309: a 4xx response
  means no restrictions, while a 5xx or network error means the crawler assumes
  everything is disallowed until the file can be read. Links skipped this way
  are counted in the run summary (`skipped_robots`).
- **Retries.** Timeouts, connection errors, 408/425/429 and 5xx responses are
  retried with exponential backoff, or after the server's `Retry-After` (capped
  at 60 seconds). Any other 4xx is logged and not retried.
- **Identification.** Requests carry a User-Agent naming the bot and linking to
  this repository.

---

## Data quality

Every parsed record is validated before it reaches the database. A record is
rejected if it is missing a URL, title, or publication timestamp, if the
timestamp is not valid ISO-8601, if the URL does not belong to the configured
host, or if it duplicates another URL in the same batch.

Rejected records are appended to `logs/invalid_records.jsonl` with an `_errors`
field, so failures are inspectable rather than silently dropped.

Publication timestamps that cannot be parsed are left empty, which fails
validation. The scrape time is deliberately never substituted for a missing
publication time.

---

## Querying the results

```bash
sqlite3 data/bbc_articles.db \
  "SELECT published_iso, title FROM articles ORDER BY published_iso DESC LIMIT 10;"
```

| Column | Description |
|---|---|
| `url` | Article URL (primary key) |
| `title` | Headline |
| `published_raw` | Timestamp as published on the page |
| `published_iso` | Publication time normalised to UTC ISO-8601 |
| `first_paragraph` | First substantial paragraph |
| `run_ts_utc` | When this row was last scraped |
| `author` | Byline, where available |
| `section` | `articles`, `videos`, `live`, or `other` |
| `description` | Meta description |
| `content_type` | `article`, `video`, `live`, or `other` |

Run history lives in `pipeline_runs` (`run_ts_utc`, `finished_ts_utc`,
`status` of `running`/`succeeded`/`failed`, the per-stage counts, and `error`).
A row stuck at `running` means the process was killed mid-run.

```bash
sqlite3 data/bbc_articles.db \
  "SELECT run_ts_utc, status, ok, failed, skipped_robots FROM pipeline_runs ORDER BY run_ts_utc DESC LIMIT 5;"
```

---

## Tests

```bash
pytest
```

```bash
ruff check .
```

---

## Notes

The scraper requests public pages at a configurable delay, identifies itself in
the User-Agent and respects `robots.txt`. Keep `--sleep` at a polite value when
increasing `--limit`. BBC content is copyrighted: this project stores headlines,
metadata and a first paragraph for personal analysis and does not republish it.
