import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

DEFAULT_TIMEOUT = 30.0
_MAX_SQL_VARS = 900


@contextmanager
def _connect(db_file: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_file, timeout=DEFAULT_TIMEOUT)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_file: str) -> None:
    with _connect(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                url TEXT PRIMARY KEY,
                title TEXT,
                published_raw TEXT,
                published_iso TEXT,
                first_paragraph TEXT,
                run_ts_utc TEXT,
                author TEXT,
                section TEXT,
                description TEXT,
                content_type TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_published_iso "
            "ON articles (published_iso DESC)"
        )


def get_existing_urls(db_file: str, urls: list[str]) -> set[str]:
    if not urls:
        return set()

    existing: set[str] = set()
    with _connect(db_file) as conn:
        for i in range(0, len(urls), _MAX_SQL_VARS):
            chunk = urls[i:i + _MAX_SQL_VARS]
            placeholders = ",".join(["?"] * len(chunk))
            rows = conn.execute(
                f"SELECT url FROM articles WHERE url IN ({placeholders})", chunk
            ).fetchall()
            existing.update(r[0] for r in rows)
    return existing


def upsert_articles(db_file: str, rows: list[dict]) -> int:
    if not rows:
        return 0

    with _connect(db_file) as conn:
        cur = conn.executemany(
            """
            INSERT INTO articles (
                url, title, published_raw, published_iso, first_paragraph, run_ts_utc,
                author, section, description, content_type
            )
            VALUES (
                :url, :title, :published_raw, :published_iso, :first_paragraph, :run_ts_utc,
                :author, :section, :description, :content_type
            )
            ON CONFLICT(url) DO UPDATE SET
                title=excluded.title,
                published_raw=excluded.published_raw,
                published_iso=excluded.published_iso,
                first_paragraph=excluded.first_paragraph,
                run_ts_utc=excluded.run_ts_utc,
                author=excluded.author,
                section=excluded.section,
                description=excluded.description,
                content_type=excluded.content_type
            """,
            rows,
        )
        return cur.rowcount


def newest_articles(db_file: str, n: int = 10) -> list[tuple]:
    with _connect(db_file) as conn:
        return conn.execute(
            """
            SELECT published_iso, title, url
            FROM articles
            WHERE published_iso != ''
            ORDER BY published_iso DESC
            LIMIT ?
            """,
            (n,),
        ).fetchall()
