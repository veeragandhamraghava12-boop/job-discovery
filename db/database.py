import os
import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

DB_PATH = Path(os.getenv("DATABASE_PATH") or Path(__file__).parent.parent / f"jobs-{os.getenv('JOB_PROFILE', 'general').strip().lower()}.db")


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
                id              TEXT PRIMARY KEY,
                url_hash        TEXT UNIQUE NOT NULL,
                canonical_id    TEXT,
                job_url         TEXT NOT NULL,
                job_title       TEXT,
                company         TEXT,
                agency          TEXT,
                source          TEXT,
                location        TEXT,
                employment_type TEXT,
                track           TEXT,
                relevance_score REAL DEFAULT 0.0,
                age_tier        TEXT DEFAULT 'recent',
                date_posted     TEXT,
                discovered_at   TEXT,
                run_id          TEXT,
                is_new          INTEGER DEFAULT 1,
                description     TEXT,
                rate_min        INTEGER,
                rate_max        INTEGER,
                rate_raw        TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_jobs_track      ON jobs(track);
            CREATE INDEX IF NOT EXISTS idx_jobs_source     ON jobs(source);
            CREATE INDEX IF NOT EXISTS idx_jobs_discovered ON jobs(discovered_at);
            CREATE INDEX IF NOT EXISTS idx_jobs_is_new     ON jobs(is_new);
            CREATE INDEX IF NOT EXISTS idx_jobs_score      ON jobs(relevance_score DESC);
            CREATE INDEX IF NOT EXISTS idx_jobs_age_tier   ON jobs(age_tier);

            CREATE TABLE IF NOT EXISTS keyword_cursor (
                pool         TEXT PRIMARY KEY,
                last_index   INTEGER DEFAULT -1,
                last_keyword TEXT,
                updated_at   TEXT
            );

            CREATE TABLE IF NOT EXISTS runs (
                id           TEXT PRIMARY KEY,
                started_at   TEXT,
                finished_at  TEXT,
                jobs_found   INTEGER DEFAULT 0,
                jobs_new     INTEGER DEFAULT 0,
                keyword_a    TEXT,
                keyword_b    TEXT,
                errors       TEXT,
                source_stats TEXT,
                source_yields TEXT
            );

            CREATE TABLE IF NOT EXISTS sources (
                name                TEXT PRIMARY KEY,
                enabled             INTEGER DEFAULT 1,
                consecutive_errors  INTEGER DEFAULT 0,
                last_success        TEXT,
                total_jobs          INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS keyword_expansions (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                original     TEXT,
                expanded     TEXT,
                triggered_at TEXT,
                jobs_found   INTEGER DEFAULT 0
            );

            INSERT OR IGNORE INTO keyword_cursor VALUES ('pool_a', -1, NULL, NULL);
            INSERT OR IGNORE INTO keyword_cursor VALUES ('pool_b', -1, NULL, NULL);

            INSERT OR IGNORE INTO sources (name) VALUES
                ('Dice'), ('LinkedIn'), ('Indeed'),
                ('Motion'), ('Judge'), ('Kforce'),
                ('Insight'), ('TEKsystems'), ('Apex');
        """)

        # Safe migrations for columns added after initial schema
        _add_column_if_missing(conn, "jobs", "canonical_id",  "TEXT")
        _add_column_if_missing(conn, "jobs", "age_tier",      "TEXT DEFAULT 'recent'")
        _add_column_if_missing(conn, "jobs", "rate_min",      "INTEGER")
        _add_column_if_missing(conn, "jobs", "rate_max",      "INTEGER")
        _add_column_if_missing(conn, "jobs", "rate_raw",      "TEXT")
        _add_column_if_missing(conn, "jobs", "description",   "TEXT")
        _add_column_if_missing(conn, "runs", "source_stats",  "TEXT")
        _add_column_if_missing(conn, "runs", "source_yields", "TEXT")


def _add_column_if_missing(conn, table: str, column: str, definition: str) -> None:
    existing = [
        row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    ]
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def canonical_hash(title: str, company: str, location: str) -> str:
    """Deduplication key for title+company+location combo."""
    key = f"{title.lower().strip()}|{company.lower().strip()}|{location.lower().strip()[:50]}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def purge_old_jobs(hours: int = 24) -> int:
    """Delete jobs discovered more than `hours` ago."""
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM jobs WHERE discovered_at < datetime('now', ? || ' hours')",
            (f"-{hours}",),
        )
        return conn.execute("SELECT changes()").fetchone()[0]


def update_age_tiers() -> None:
    """Refresh age_tier labels based on date_posted / discovered_at."""
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute("""
            UPDATE jobs SET age_tier = CASE
                WHEN date_posted != '' AND date_posted > datetime('now', '-2 hours')
                    THEN 'fresh'
                WHEN discovered_at > datetime('now', '-2 hours')
                    THEN 'fresh'
                WHEN discovered_at > datetime('now', '-24 hours')
                    THEN 'recent'
                ELSE 'old'
            END
        """)


def advance_cursor(pool: str, keywords: list) -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT last_index FROM keyword_cursor WHERE pool = ?", (pool,)
        ).fetchone()
        last_index = row["last_index"] if row else -1
        next_index = (last_index + 1) % len(keywords)
        keyword = keywords[next_index]
        conn.execute(
            """UPDATE keyword_cursor
               SET last_index = ?, last_keyword = ?, updated_at = ?
               WHERE pool = ?""",
            (next_index, keyword, datetime.now(timezone.utc).isoformat(), pool),
        )
    return keyword


def insert_jobs(jobs: list, run_id: str, cap: int = 100) -> int:
    """
    Insert jobs with dual deduplication:
      1. url_hash (exact URL match)
      2. canonical_id (title+company+location) — keeps highest score
    """
    inserted = 0
    now = datetime.now(timezone.utc).isoformat()

    with get_conn() as conn:
        for job in jobs:
            if inserted >= cap:
                break

            uh = url_hash(job["job_url"])
            cid = canonical_hash(
                job.get("job_title", ""),
                job.get("company", ""),
                job.get("location", ""),
            )

            # Skip exact URL duplicates
            if conn.execute("SELECT 1 FROM jobs WHERE url_hash = ?", (uh,)).fetchone():
                continue

            # For canonical duplicates, keep the higher-scored one
            existing = conn.execute(
                "SELECT id, relevance_score FROM jobs WHERE canonical_id = ?", (cid,)
            ).fetchone()
            new_score = job.get("relevance_score", 0.0) or 0.0
            if existing:
                if new_score > (existing["relevance_score"] or 0):
                    conn.execute("DELETE FROM jobs WHERE id = ?", (existing["id"],))
                else:
                    continue

            conn.execute(
                """INSERT INTO jobs (
                    id, url_hash, canonical_id, job_url, job_title, company, agency,
                    source, location, employment_type, track, relevance_score,
                    age_tier, date_posted, discovered_at, run_id, is_new,
                    description, rate_min, rate_max, rate_raw
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)""",
                (
                    str(uuid.uuid4()), uh, cid,
                    job["job_url"],
                    job.get("job_title", ""),
                    job.get("company", ""),
                    job.get("agency", ""),
                    job.get("source", ""),
                    job.get("location", ""),
                    job.get("employment_type", ""),
                    job.get("track", "A"),
                    new_score,
                    job.get("age_tier", "recent"),
                    job.get("date_posted", ""),
                    now,
                    run_id,
                    job.get("description") or "",
                    job.get("rate_min"),
                    job.get("rate_max"),
                    job.get("rate_raw"),
                ),
            )
            inserted += 1

    return inserted


def get_jobs(
    track: Optional[str] = None,
    source: Optional[str] = None,
    remote: Optional[bool] = None,
    search: Optional[str] = None,
    minutes: Optional[int] = None,
    min_score: float = 0.0,
    min_rate: Optional[int] = None,
    age: Optional[str] = None,         # fresh|recent|old|all
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
) -> list:
    conditions, params = [], []

    if track:
        conditions.append("track = ?")
        params.append(track)
    if source:
        conditions.append("source = ?")
        params.append(source)
    if remote is True:
        conditions.append("LOWER(location) LIKE '%remote%'")
    if search:
        conditions.append(
            "(job_title LIKE ? OR company LIKE ? OR agency LIKE ? OR location LIKE ?)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like])
    if minutes:
        conditions.append("discovered_at >= datetime('now', ? || ' minutes')")
        params.append(f"-{int(minutes)}")
    if min_score > 0:
        conditions.append("relevance_score >= ?")
        params.append(min_score)
    if min_rate:
        conditions.append("rate_min >= ?")
        params.append(min_rate)
    if age and age != "all":
        if age in ("fresh", "recent", "old"):
            conditions.append("age_tier = ?")
            params.append(age)
        elif age == "fresh+recent":
            conditions.append("age_tier IN ('fresh','recent')")

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    order = (
        "ORDER BY discovered_at DESC"
        if sort == "newest"
        else "ORDER BY relevance_score DESC, discovered_at DESC"
    )

    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM jobs {where} {order} LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    today = date.today().isoformat()
    with get_conn() as conn:
        total    = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        new_today= conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE date(discovered_at)=?", (today,)
        ).fetchone()[0]
        track_a  = conn.execute("SELECT COUNT(*) FROM jobs WHERE track='A'").fetchone()[0]
        track_b  = conn.execute("SELECT COUNT(*) FROM jobs WHERE track='B'").fetchone()[0]
        fresh    = conn.execute("SELECT COUNT(*) FROM jobs WHERE age_tier='fresh'").fetchone()[0]
        recent   = conn.execute("SELECT COUNT(*) FROM jobs WHERE age_tier='recent'").fetchone()[0]
        with_rate= conn.execute("SELECT COUNT(*) FROM jobs WHERE rate_min IS NOT NULL").fetchone()[0]
        avg_score_row = conn.execute("SELECT AVG(relevance_score) FROM jobs").fetchone()
        avg_score = round(avg_score_row[0] or 0, 2)

        by_source = [
            dict(r) for r in conn.execute(
                "SELECT source, COUNT(*) as count FROM jobs GROUP BY source ORDER BY count DESC"
            ).fetchall()
        ]
        top_companies = [
            dict(r) for r in conn.execute(
                """SELECT company, COUNT(*) as count FROM jobs
                   WHERE company != '' GROUP BY company
                   ORDER BY count DESC LIMIT 5"""
            ).fetchall()
        ]

        by_day = []
        for i in range(13, -1, -1):
            d = (date.today() - timedelta(days=i)).isoformat()
            count = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE date(discovered_at)=?", (d,)
            ).fetchone()[0]
            by_day.append({"date": d, "count": count})

        # Source health
        from agent.health_monitor import get_source_health
        source_health = get_source_health()

    return {
        "total":               total,
        "new_today":           new_today,
        "track_a":             track_a,
        "track_b":             track_b,
        "fresh":               fresh,
        "recent":              recent,
        "jobs_with_salary":    with_rate,
        "avg_relevance_score": avg_score,
        "by_source":           by_source,
        "top_companies":       top_companies,
        "by_day":              by_day,
        "source_health":       source_health,
    }


def get_latest_run() -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
    if not row:
        return None
    r = dict(row)
    if r.get("source_stats"):
        try:
            r["source_stats"] = json.loads(r["source_stats"])
        except Exception:
            pass
    return r


def save_run(run: dict) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO runs
               (id, started_at, finished_at, jobs_found, jobs_new,
                keyword_a, keyword_b, errors, source_stats, source_yields)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                run["id"],
                run.get("started_at", ""),
                run.get("finished_at", ""),
                run.get("jobs_found", 0),
                run.get("jobs_new", 0),
                run.get("keyword_a", ""),
                run.get("keyword_b", ""),
                run.get("errors", ""),
                json.dumps(run.get("source_stats", {})),
                json.dumps(run.get("source_yields", {})),
            ),
        )


def dismiss_job(job_id: str) -> bool:
    with get_conn() as conn:
        result = conn.execute("UPDATE jobs SET is_new=0 WHERE id=?", (job_id,))
    return result.rowcount > 0


def get_new_jobs_since_run(run_id: str, limit: int = 100) -> list:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE run_id=? ORDER BY discovered_at DESC LIMIT ?",
            (run_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def toggle_source(name: str, enabled: bool) -> bool:
    with get_conn() as conn:
        result = conn.execute(
            "UPDATE sources SET enabled=? WHERE name=?",
            (1 if enabled else 0, name),
        )
    return result.rowcount > 0
